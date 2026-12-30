"""
pipeline.py — Orkestrasi pemrosesan satu file audio.

Menghubungkan potongan-potongan tanpa menulis ulang logika inti:
  validasi -> (opsional) reduksi noise -> transcribe() [asr_core]
           -> tandai segmen kurang yakin [asr_core.segment_confidence_flag]
           -> (opsional) hitung WER [asr_core.compute_metrics]

Manajemen model:
  - load_model() dipanggil SEKALI oleh app, lalu dipakai untuk semua file
    dalam batch (tidak load ulang per file -> hemat waktu & memori).
  - progress bisa dipantau lewat callback (dipakai untuk progress bar).

Semua fungsi di sini tidak menyentuh Streamlit — murni logika, supaya bisa
diuji terpisah.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import asr_core as core

from . import config as cfg

ProgressCb = Optional[Callable[[float, str], None]]


# ---------------------------------------------------------------------------
# Hasil
# ---------------------------------------------------------------------------
@dataclass
class TranscriptResult:
    file_id: str
    display_name: str
    segments: List[Dict[str, Any]] = field(default_factory=list)
    text: str = ""
    language: str = "id"
    duration_sec: Optional[float] = None
    process_sec: Optional[float] = None
    model: str = ""
    used_prompt: bool = True
    used_denoise: bool = False
    low_conf_ids: set = field(default_factory=set)
    wer: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    denoised_path: Optional[str] = None   # WAV hasil reduksi noise (untuk diunduh)
    denoise_note: Optional[str] = None    # catatan bila reduksi noise dilewati
    ref_name: Optional[str] = None        # nama berkas transkrip acuan yang dipakai
    ref_warning: Optional[str] = None     # peringatan bila acuan tampak tidak sesuai
    rid: Optional[str] = None             # ID hasil di ruang kerja aplikasi

    @property
    def n_segments(self) -> int:
        return len(self.segments)

    @property
    def n_low_conf(self) -> int:
        return len(self.low_conf_ids)


# ---------------------------------------------------------------------------
# Validasi
# ---------------------------------------------------------------------------
def validate_audio(path: str | Path,
                   max_duration: int = cfg.MAX_DURATION_SEC
                   ) -> tuple[Optional[float], Optional[str]]:
    """Return (durasi_detik, error). Error = pesan siap tampil kalau ditolak."""
    p = Path(path)
    if not p.exists():
        return None, "Berkas audio tidak ditemukan."
    dur = core.probe_duration(str(p))
    if dur is None:
        # tidak fatal: sebagian format sulit dibaca durasinya, biarkan lanjut
        return None, None
    if dur > max_duration:
        menit = int(dur // 60)
        batas = max_duration // 60
        return dur, (f"Durasi {menit} menit melebihi batas {batas} menit per file.")
    return dur, None


# ---------------------------------------------------------------------------
# Reduksi noise (opsional)
# ---------------------------------------------------------------------------
def _to_wav(in_path: str, out_dir: str) -> Optional[str]:
    """Konversi format apa pun (mp3/m4a/…) ke WAV mono 16 kHz lewat ffmpeg.
    soundfile tidak bisa membaca mp3/m4a, jadi langkah ini wajib sebelum denoise."""
    import subprocess
    out = str(Path(out_dir) / (Path(in_path).stem + "_16k.wav"))
    try:
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", in_path,
                            "-ac", "1", "-ar", "16000", out],
                           capture_output=True, timeout=600)
        return out if r.returncode == 0 and Path(out).exists() else None
    except Exception:
        return None


def reduce_noise(in_path: str, out_dir: Optional[str] = None) -> tuple[str, Optional[str]]:
    """Reduksi noise konservatif (menjaga ucapan). Return (path, catatan).

    Kalau library tidak ada atau gagal, kembalikan path ASLI dengan catatan —
    reduksi noise tidak boleh menggagalkan transkripsi.
    """
    try:
        import soundfile as sf
        import noisereduce as nr
    except ImportError:
        return in_path, "Reduksi noise dilewati karena library noisereduce belum terpasang."

    out_dir = out_dir or tempfile.mkdtemp(prefix="dn_")
    try:
        src = in_path
        try:
            data, sr = sf.read(src)
        except Exception:
            src = _to_wav(in_path, out_dir)
            if not src:
                return in_path, "Reduksi noise dilewati: format audio tidak dapat dikonversi (pastikan ffmpeg terpasang)."
            data, sr = sf.read(src)
        if getattr(data, "ndim", 1) > 1:  # stereo -> mono
            data = data.mean(axis=1)
        reduced = nr.reduce_noise(y=data, sr=sr, stationary=False, prop_decrease=0.75)
        out_path = str(Path(out_dir) / (Path(in_path).stem + "_bersih.wav"))
        sf.write(out_path, reduced, sr)
        return out_path, None
    except Exception as e:
        return in_path, f"Reduksi noise gagal ({e}); memakai audio asli."


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
def load_model(model_name: str, backend: str = cfg.APP_BACKEND):
    """Load model ASR sekali untuk dipakai seluruh batch."""
    return core.load_asr_model(model_name, backend=backend)


def unload_model(model) -> None:
    core.unload_model(model)


# ---------------------------------------------------------------------------
# Transkripsi satu file
# ---------------------------------------------------------------------------
def transcribe_file(model,
                    audio_path: str,
                    display_name: str,
                    model_name: str,
                    use_prompt: bool = True,
                    use_denoise: bool = False,
                    backend: str = cfg.APP_BACKEND,
                    reference_text: Optional[str] = None,
                    progress_cb: ProgressCb = None) -> TranscriptResult:
    """Proses satu file end-to-end. Selalu mengembalikan TranscriptResult
    (kalau gagal, field .error terisi) — tidak pernah melempar ke pemanggil."""
    import time

    file_id = core.extract_file_id(display_name)
    res = TranscriptResult(file_id=file_id, display_name=display_name,
                           model=model_name, used_prompt=use_prompt,
                           used_denoise=use_denoise)

    dur, err = validate_audio(audio_path)
    res.duration_sec = dur
    if err:
        res.error = err
        return res

    work_path = audio_path
    if use_denoise:
        if progress_cb:
            progress_cb(0.05, "Mengurangi noise…")
        work_path, note = reduce_noise(audio_path)
        res.used_denoise = (work_path != audio_path)
        res.denoised_path = work_path if res.used_denoise else None
        res.denoise_note = note

    if progress_cb:
        progress_cb(0.1, "Memuat audio & mulai transkripsi…")

    decode_cfg = core.DecodeConfig(use_prompt=use_prompt)

    start = time.time()
    try:
        out = _transcribe_with_progress(model, work_path, decode_cfg, backend,
                                        dur, progress_cb)
    except Exception as e:
        res.error = f"Transkripsi gagal: {e}"
        return res
    res.process_sec = round(time.time() - start, 1)

    res.segments = out.get("segments", [])
    res.text = out.get("text", "")
    res.language = out.get("language", "id")

    # tandai segmen kurang yakin
    low = set()
    for seg in res.segments:
        conf = seg.get("confidence", {}) or {}
        if core.segment_confidence_flag(
            seg.get("text", ""),
            avg_logprob=conf.get("avg_logprob"),
            no_speech_prob=conf.get("no_speech_prob"),
            logprob_threshold=cfg.LOW_CONFIDENCE_LOGPROB,
            no_speech_threshold=cfg.LOW_CONFIDENCE_NO_SPEECH,
        ):
            low.add(seg.get("segment_id"))
    res.low_conf_ids = low

    # WER opsional
    if reference_text and reference_text.strip():
        metrics = core.compute_metrics(reference_text, res.text)
        res.wer = metrics  # bisa None kalau referensi kosong setelah normalisasi

    if progress_cb:
        progress_cb(1.0, "Selesai")
    return res


def _transcribe_with_progress(model, audio_path, decode_cfg, backend,
                              duration, progress_cb) -> Dict[str, Any]:
    """Bungkus transcribe() supaya bisa lapor progress per segmen.

    faster-whisper mengeluarkan segmen sebagai iterator (streaming), jadi kita
    bisa update progress berdasar 'sudah sampai detik ke berapa'. Untuk backend
    lain / kalau streaming tak tersedia, jatuh ke transcribe() biasa dengan
    progress dua tahap.
    """
    # Jalur cepat: kalau bukan faster-whisper atau tak ada callback, pakai apa adanya.
    if backend != "faster-whisper" or progress_cb is None or duration is None:
        return core.transcribe(model, audio_path, decode_cfg, backend=backend)

    # Jalur streaming khusus faster-whisper untuk progress akurat.
    try:
        temperature = tuple(decode_cfg.temperature)
        seg_iter, info = model.transcribe(
            audio_path,
            language=decode_cfg.language,
            task=decode_cfg.task,
            initial_prompt=decode_cfg.prompt_or_none(),
            temperature=list(temperature),
            compression_ratio_threshold=decode_cfg.compression_ratio_threshold,
            log_prob_threshold=decode_cfg.logprob_threshold,
            no_speech_threshold=decode_cfg.no_speech_threshold,
            condition_on_previous_text=decode_cfg.condition_on_previous_text,
            beam_size=decode_cfg.beam_size or 5,
            word_timestamps=decode_cfg.word_timestamps,
            vad_filter=decode_cfg.vad_filter,
        )
        segments = []
        for i, s in enumerate(seg_iter, 1):
            seg = core._std_segment(
                i, s.start, s.end, (s.text or "").strip(),
                confidence={
                    "avg_logprob": getattr(s, "avg_logprob", None),
                    "no_speech_prob": getattr(s, "no_speech_prob", None),
                    "compression_ratio": getattr(s, "compression_ratio", None),
                },
            )
            if seg["text"]:
                segments.append(seg)
            # progress berdasar posisi waktu segmen terakhir
            frac = min(0.98, max(0.1, (s.end or 0) / duration)) if duration else 0.5
            progress_cb(frac, f"Menyalin… {core.format_hhmmss(s.end)} / {core.format_hhmmss(duration)}")
        language = getattr(info, "language", decode_cfg.language)
        text = " ".join(s["text"] for s in segments).strip()
        return {"text": text, "segments": segments, "language": language,
                "backend": backend}
    except Exception:
        # fallback aman kalau streaming bermasalah
        return core.transcribe(model, audio_path, decode_cfg, backend=backend)


def check_batch_limits(n_files: int) -> Optional[str]:
    """Validasi jumlah file dalam batch. None kalau lolos."""
    if n_files == 0:
        return "Belum ada berkas audio yang diunggah."
    if n_files > cfg.MAX_FILES_PER_BATCH:
        return (f"Maksimal {cfg.MAX_FILES_PER_BATCH} berkas per batch. "
                f"Anda mengunggah {n_files}.")
    return None
