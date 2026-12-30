"""
store.py — Ruang kerja di memori server + proses transkripsi di latar belakang.

Masalah yang diselesaikan (temuan QA T-01):
  Di Streamlit, setiap klik menu atau muat ulang halaman menjalankan ulang skrip.
  Kalau berkas unggahan dan proses transkripsi hanya hidup di st.session_state
  dan di dalam satu kali jalannya skrip, keduanya hilang atau berhenti.

Solusi:
  - Semua data kerja (berkas yang siap diproses, transkrip acuan, hasil,
    koreksi, terjemahan, audio) disimpan di SATU objek Workspace di memori
    proses server (st.cache_resource). Objek ini tetap ada selama aplikasi
    (jendela run.bat) menyala, tidak terikat pada tab atau sesi browser.
  - Transkripsi berjalan di thread latar belakang. Halaman hanya membaca
    status thread secara berkala, jadi pindah halaman atau muat ulang tidak
    menghentikan proses.
  - Data tidak pernah ditulis ke disk selain berkas sementara di folder temp
    sistem; semuanya hilang saat aplikasi ditutup. Ini sengaja, karena
    rekaman wawancara bersifat sensitif.

Aplikasi ini dirancang untuk satu pengguna di satu komputer, jadi semua tab
browser yang terbuka ke aplikasi yang sama melihat ruang kerja yang sama.

Modul ini tidak memanggil fungsi tampilan Streamlit di dalam thread latar
belakang; thread hanya mengubah data di Workspace.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import streamlit as st

import asr_core as core

from . import config as cfg
from . import pipeline as pl
from . import runlog

MIME = {"wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "flac": "audio/flac",
        "ogg": "audio/ogg", "opus": "audio/ogg", "mp4": "audio/mp4", "webm": "audio/webm"}

# Ambang peringatan acuan yang mungkin tidak sesuai (temuan QA T-02).
# Pada benchmark 32 berkas, WER di atas 80% hanya muncul pada audio yang sangat
# sulit (K4, S1, P3); audio K1 dengan acuan K2 menghasilkan 95,3%.
REF_WARN_WER = 80.0
REF_WARN_RATIO = (0.5, 2.0)   # rasio jumlah kata hasil ÷ acuan yang dianggap wajar


class JobCancelled(BaseException):
    """Dilempar dari callback progres untuk menghentikan proses.

    Turunan BaseException (bukan Exception) supaya tidak tertangkap oleh
    blok `except Exception` di pipeline yang berfungsi sebagai fallback."""


class Workspace:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.tmp = Path(tempfile.mkdtemp(prefix="asr_studio_"))
        self.staged: List[Dict[str, Any]] = []   # audio yang siap diproses
        self.refs: List[Dict[str, Any]] = []     # transkrip acuan
        self.results: list = []                  # TranscriptResult, terbaru di depan
        self.meta: Dict[str, dict] = {}
        self.audio: Dict[str, tuple] = {}
        self.audio_clean: Dict[str, bytes] = {}
        self.edits: Dict[str, dict] = {}
        self.trans: Dict[str, dict] = {}
        self.selected: Optional[str] = None
        self.job: Optional[Dict[str, Any]] = None
        self.version = 0                         # naik setiap ada hasil baru / proses selesai

    # ------------------------------------------------------------------ status
    @property
    def busy(self) -> bool:
        return bool(self.job and self.job["state"] in ("menyiapkan", "memproses"))

    def bump(self) -> None:
        with self.lock:
            self.version += 1

    # ------------------------------------------------------------- berkas audio
    def add_audio(self, name: str, data: bytes) -> Optional[str]:
        """Simpan audio ke folder sementara dan masukkan ke daftar siap proses.
        Return pesan bila ditolak, None bila berhasil."""
        sha = hashlib.sha1(data).hexdigest()
        with self.lock:
            if any(s["sha"] == sha for s in self.staged):
                return f"{name} sudah ada di daftar."
            if len(self.staged) >= cfg.MAX_FILES_PER_BATCH:
                return (f"{name} tidak ditambahkan: maksimal {cfg.MAX_FILES_PER_BATCH} "
                        "berkas per proses.")
            sid = uuid.uuid4().hex[:8]
            d = self.tmp / sid
            d.mkdir(parents=True, exist_ok=True)
            path = d / name
            path.write_bytes(data)
            item = {"sid": sid, "path": str(path), "name": name, "sha": sha,
                    "size": len(data), "dur": core.probe_duration(str(path)),
                    "ref": None, "ref_manual": False}
            self.staged.append(item)
            self._auto_match()
            return None

    def remove_audio(self, sid: str) -> None:
        with self.lock:
            self.staged = [s for s in self.staged if s["sid"] != sid]

    # ---------------------------------------------------------- transkrip acuan
    def add_ref(self, name: str, data: bytes) -> Optional[str]:
        with self.lock:
            if any(r["name"] == name for r in self.refs):
                return f"Acuan {name} sudah ada di daftar."
            sid = uuid.uuid4().hex[:8]
            d = self.tmp / ("ref_" + sid)
            d.mkdir(parents=True, exist_ok=True)
            path = d / name
            path.write_bytes(data)
            try:
                text = core.load_ground_truth(str(path))
            except Exception as e:
                return f"Transkrip acuan {name} tidak dapat dibaca: {e}"
            if not text.strip():
                return f"Transkrip acuan {name} kosong."
            self.refs.append({"sid": sid, "name": name, "text": text,
                              "words": len(text.split()), "key": core.match_key(name)})
            self._auto_match()
            return None

    def remove_ref(self, sid: str) -> None:
        with self.lock:
            self.refs = [r for r in self.refs if r["sid"] != sid]
            for s in self.staged:
                if s["ref"] == sid:
                    s["ref"], s["ref_manual"] = None, False
            self._auto_match()

    def ref_by_sid(self, sid: Optional[str]) -> Optional[Dict[str, Any]]:
        return next((r for r in self.refs if r["sid"] == sid), None)

    def match_candidates(self, audio_name: str) -> List[Dict[str, Any]]:
        key = core.match_key(audio_name)
        return [r for r in self.refs if r["key"] == key]

    def _auto_match(self) -> None:
        """Pasangkan acuan berdasarkan ID nama berkas (K1.m4a <-> K1_ground_truth.json).
        Hanya untuk pasangan yang belum dipilih manual, dan hanya bila tepat
        satu acuan yang cocok."""
        for s in self.staged:
            if s["ref_manual"]:
                continue
            c = self.match_candidates(s["name"])
            s["ref"] = c[0]["sid"] if len(c) == 1 else None

    def set_ref(self, audio_sid: str, ref_sid: Optional[str]) -> None:
        with self.lock:
            for s in self.staged:
                if s["sid"] == audio_sid and s["ref"] != ref_sid:
                    s["ref"], s["ref_manual"] = ref_sid, True

    # -------------------------------------------------------------------- hasil
    def processed_shas(self) -> set:
        return {m.get("sha") for m in self.meta.values()}

    def clear_results(self) -> None:
        with self.lock:
            self.results, self.meta, self.audio, self.audio_clean = [], {}, {}, {}
            self.edits, self.trans, self.selected = {}, {}, None
            self.version += 1

    # ------------------------------------------------------------------ proses
    def start(self, items: List[Dict[str, Any]], model_name: str, use_prompt: bool,
              use_denoise: bool, yt_url: Optional[str] = None) -> Optional[str]:
        """Mulai proses di latar belakang. items = salinan entri staged."""
        with self.lock:
            if self.busy:
                return "Masih ada proses yang berjalan."
            rows = [{"name": it["name"], "state": "menunggu", "frac": 0.0, "msg": ""} for it in items]
            if yt_url:
                rows.append({"name": "Audio YouTube", "state": "menunggu", "frac": 0.0, "msg": ""})
            if not rows:
                return "Belum ada berkas audio yang dipilih."
            self.job = {"id": uuid.uuid4().hex[:6], "model": model_name, "use_prompt": use_prompt,
                        "use_denoise": use_denoise, "rows": rows, "state": "menyiapkan",
                        "msg": f"Memuat model {model_name}…", "cancel": False,
                        "started": time.time(), "finished": None}
            done = {it["sid"] for it in items}
            self.staged = [s for s in self.staged if s["sid"] not in done]
            job_items = [dict(it, ref_obj=self.ref_by_sid(it.get("ref"))) for it in items]
            t = threading.Thread(target=self._worker,
                                 args=(self.job, job_items, model_name, use_prompt, use_denoise, yt_url),
                                 name="asr-worker", daemon=True)
            t.start()
            return None

    def cancel(self) -> None:
        with self.lock:
            if self.busy:
                self.job["cancel"] = True
                self.job["msg"] = "Menghentikan proses…"

    def dismiss_job(self) -> None:
        with self.lock:
            if not self.busy:
                self.job = None

    def _worker(self, job, items, model_name, use_prompt, use_denoise, yt_url) -> None:
        model = None
        try:
            if yt_url:
                from . import youtube as yt
                row = job["rows"][-1]
                row.update(state="memproses", msg="Mengunduh audio dari YouTube…")
                path, err, info = yt.download_audio(yt_url)
                if err:
                    row.update(state="gagal", msg=err)
                else:
                    data = Path(path).read_bytes()
                    title = (info or {}).get("title", "youtube_audio")
                    row.update(name=title, state="menunggu", msg="")
                    items.append({"path": path, "name": title + ".mp3",
                                  "sha": hashlib.sha1(data).hexdigest(), "ref_obj": None,
                                  "row": len(job["rows"]) - 1})
            if job["cancel"]:
                raise JobCancelled()
            model = pl.load_model(model_name)
            job["state"], job["msg"] = "memproses", ""
            for i, it in enumerate(items):
                row = job["rows"][it.get("row", i)]
                if job["cancel"]:
                    raise JobCancelled()
                row.update(state="memproses", msg="Mulai…")

                def cb(frac, msg, _row=row):
                    if job["cancel"]:
                        raise JobCancelled()
                    _row["frac"] = min(1.0, max(0.0, frac))
                    _row["msg"] = msg

                ref = it.get("ref_obj")
                res = pl.transcribe_file(model, it["path"], it["name"], model_name,
                                         use_prompt=use_prompt, use_denoise=use_denoise,
                                         reference_text=ref["text"] if ref else None,
                                         progress_cb=cb)
                res.ref_name = ref["name"] if ref else None
                res.ref_warning = ref_warning(res)
                runlog.append(res)
                self._store_result(res, it)
                row.update(state="gagal" if res.error else "selesai", frac=1.0,
                           msg=res.error or f"Selesai · {res.n_segments} segmen")
            job["state"], job["msg"] = "selesai", ""
        except JobCancelled:
            job["state"], job["msg"] = "dibatalkan", "Proses dihentikan."
            for r in job["rows"]:
                if r["state"] in ("menunggu", "memproses"):
                    r["state"], r["msg"] = "dibatalkan", ""
        except Exception as e:   # model gagal dimuat, dll.
            job["state"], job["msg"] = "gagal", f"Proses gagal: {e}"
            for r in job["rows"]:
                if r["state"] in ("menunggu", "memproses"):
                    r["state"] = "gagal"
        finally:
            job["finished"] = time.time()
            if model is not None:
                pl.unload_model(model)
            self.bump()

    def _store_result(self, res, it) -> None:
        rid = uuid.uuid4().hex[:10]
        res.rid = rid
        with self.lock:
            self.meta[rid] = {"name": it["name"], "time": time.strftime("%H.%M"), "sha": it["sha"]}
            if not res.error:
                ext = Path(it["name"]).suffix.lstrip(".").lower()
                self.audio[rid] = (Path(it["path"]).read_bytes(), MIME.get(ext, "audio/mpeg"))
                if res.denoised_path and Path(res.denoised_path).exists():
                    self.audio_clean[rid] = Path(res.denoised_path).read_bytes()
            self.results.insert(0, res)
            self.selected = rid
            self.version += 1
        # audio sudah disalin ke memori; berkas sementara tidak dibutuhkan lagi
        try:
            if str(self.tmp) in it["path"]:
                shutil.rmtree(Path(it["path"]).parent, ignore_errors=True)
        except Exception:
            pass


def ref_warning(res) -> Optional[str]:
    """Peringatan bila transkrip acuan kemungkinan tidak sesuai dengan audionya."""
    w = getattr(res, "wer", None)
    if not w:
        return None
    ratio = (w["hyp_word_count"] / w["ref_word_count"]) if w.get("ref_word_count") else 1.0
    if w["wer"] >= REF_WARN_WER or not (REF_WARN_RATIO[0] <= ratio <= REF_WARN_RATIO[1]):
        return (f"WER {w['wer']:.1f}% dan jumlah kata hasil {w['hyp_word_count']} berbanding "
                f"{w['ref_word_count']} kata acuan. Pastikan transkrip acuan memang untuk audio ini; "
                "bila sudah benar, audio kemungkinan sangat sulit dikenali.").replace(".", ",", 1)
    return None


@st.cache_resource(show_spinner=False)
def get() -> Workspace:
    """Satu Workspace untuk seluruh proses server."""
    return Workspace()
