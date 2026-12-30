"""
runlog.py — Catatan waktu proses nyata di perangkat ini.

Setiap berkas yang selesai diproses dicatat ke data_lokal/riwayat_proses.csv
(satu baris per berkas). Catatan ini dipakai untuk dua hal:
  1. Estimasi waktu proses: median RTF dari 5 proses terakhir per model,
     sehingga estimasi menyesuaikan dengan kecepatan perangkat sendiri.
  2. Dokumentasi pengujian: tabel waktu proses bisa diunduh dari halaman
     Riwayat sesi untuk laporan.

Yang dicatat hanya ID berkas, nama berkas acuan, dan angka (durasi, waktu
proses, jumlah segmen, serta WER/CER bila ada transkrip acuan), tanpa isi
transkrip. Kegagalan menulis catatan tidak boleh mengganggu
transkripsi, jadi semua operasi berkas dibungkus try/except.
"""

from __future__ import annotations

import csv
import statistics
import time
from typing import Dict, List, Optional, Tuple

from . import config as cfg

FIELDS = ["waktu", "berkas", "durasi_audio_detik", "model", "kosakata_dialek",
          "reduksi_noise", "waktu_proses_detik", "rtf", "jumlah_segmen",
          "perlu_ditinjau", "status",
          # kolom evaluasi (terisi hanya bila ada transkrip acuan)
          "acuan", "wer", "cer", "substitusi", "terhapus", "tersisip",
          "kata_acuan", "kata_hasil", "kata_dialek_acuan", "kata_dialek_tertangkap",
          "dialect_recall", "peringatan_acuan"]


def _migrate(path) -> None:
    """Catatan lama (tanpa kolom WER) ditulis ulang dengan header baru."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            r = csv.DictReader(f)
            if r.fieldnames == FIELDS:
                return
            rows = list(r)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            w.writeheader()
            for row in rows:
                w.writerow({k: row.get(k, "") for k in FIELDS})
    except Exception:
        pass


def append(res) -> None:
    """Catat satu hasil TranscriptResult."""
    try:
        path = cfg.PROCESS_LOG_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        if not new:
            _migrate(path)
        dur = res.duration_sec or 0
        proc = res.process_sec or 0
        row = {
            "waktu": time.strftime("%Y-%m-%d %H:%M"),
            "berkas": res.file_id,
            "durasi_audio_detik": round(dur, 1) if dur else "",
            "model": res.model,
            "kosakata_dialek": "ya" if res.used_prompt else "tidak",
            "reduksi_noise": "ya" if res.used_denoise else "tidak",
            "waktu_proses_detik": round(proc, 1) if proc else "",
            "rtf": round(proc / dur, 2) if (dur and proc and not res.error) else "",
            "jumlah_segmen": res.n_segments,
            "perlu_ditinjau": res.n_low_conf,
            "status": "gagal: " + str(res.error) if res.error else "selesai",
        }
        m = getattr(res, "wer", None) or {}
        row.update({
            "acuan": getattr(res, "ref_name", None) or "",
            "wer": m.get("wer", ""), "cer": m.get("cer", ""),
            "substitusi": m.get("substitutions", ""), "terhapus": m.get("deletions", ""),
            "tersisip": m.get("insertions", ""), "kata_acuan": m.get("ref_word_count", ""),
            "kata_hasil": m.get("hyp_word_count", ""),
            "kata_dialek_acuan": m.get("dialect_total", ""),
            "kata_dialek_tertangkap": m.get("dialect_recalled", ""),
            "dialect_recall": "" if m.get("dialect_recall") is None else m.get("dialect_recall"),
            "peringatan_acuan": "ya" if getattr(res, "ref_warning", None) else ("tidak" if m else ""),
        })
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
    except Exception:
        pass


def read_all() -> List[Dict[str, str]]:
    try:
        with open(cfg.PROCESS_LOG_PATH, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def measured_rtf(model: str) -> Tuple[Optional[float], int]:
    """(median RTF dari N proses terakhir yang berhasil untuk model ini, N)."""
    vals = []
    for r in read_all():
        if r.get("model") == model and r.get("status") == "selesai":
            try:
                vals.append(float(r["rtf"]))
            except (KeyError, TypeError, ValueError):
                continue
    vals = vals[-cfg.RTF_SAMPLE_SIZE:]
    return (statistics.median(vals), len(vals)) if vals else (None, 0)


def estimate(model: str, durations: List[Optional[float]]) -> Tuple[float, str]:
    """Total estimasi (detik) untuk beberapa berkas + keterangan sumbernya."""
    rtf, n = measured_rtf(model)
    total = sum(cfg.estimate_seconds(model, d, rtf) or 0 for d in durations)
    if rtf:
        note = f"berdasarkan {n} proses {model} sebelumnya di perangkat ini"
    else:
        note = "perkiraan awal; makin tepat setelah beberapa kali proses"
    return total, note


def csv_bytes() -> bytes:
    try:
        return cfg.PROCESS_LOG_PATH.read_bytes()
    except Exception:
        return b""
