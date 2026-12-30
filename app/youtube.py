"""
youtube.py — Unduh audio dari YouTube memakai yt-dlp.

Alur: validasi URL -> cek durasi DULU (tolak kalau > batas, tanpa mengunduh
seluruh file) -> baru unduh audio -> kembalikan path file audio sementara.

Semua kegagalan dikembalikan sebagai (None, pesan_error) supaya UI bisa
menampilkan pesan ramah, bukan traceback.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from . import config as cfg

_YT_RE = re.compile(
    r"(https?://)?(www\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)[\w\-]+",
    re.IGNORECASE,
)


def is_youtube_url(url: str) -> bool:
    return bool(url and _YT_RE.search(url.strip()))


def probe_info(url: str) -> Tuple[Optional[dict], Optional[str]]:
    """Ambil metadata (durasi, judul) TANPA mengunduh media."""
    try:
        import yt_dlp
    except ImportError:
        return None, ("yt-dlp belum terpasang. Jalankan: pip install yt-dlp")

    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        return {
            "title": info.get("title", "youtube_audio"),
            "duration": info.get("duration"),  # detik
            "id": info.get("id", ""),
        }, None
    except Exception as e:
        return None, f"Gagal membaca info video: {e}"


def _safe_name(title: str) -> str:
    name = re.sub(r"[^\w\s-]", "", title).strip().replace(" ", "_")
    return (name[:60] or "youtube_audio")


def download_audio(url: str, out_dir: Optional[str] = None
                   ) -> Tuple[Optional[str], Optional[str], Optional[dict]]:
    """Unduh audio. Return (path_audio, error, info).

    Menolak lebih awal kalau durasi melebihi MAX_DURATION_SEC — supaya tidak
    membuang bandwidth mengunduh video 2 jam yang pasti ditolak.
    """
    if not is_youtube_url(url):
        return None, "URL tidak dikenali sebagai tautan YouTube yang valid.", None

    info, err = probe_info(url)
    if err:
        return None, err, None

    dur = info.get("duration")
    if dur and dur > cfg.MAX_DURATION_SEC:
        menit = int(dur // 60)
        batas = cfg.MAX_DURATION_SEC // 60
        return None, (f"Durasi video {menit} menit melebihi batas {batas} menit. "
                      f"Potong video terlebih dulu."), None

    try:
        import yt_dlp
    except ImportError:
        return None, "yt-dlp belum terpasang. Jalankan: pip install yt-dlp", None

    out_dir = out_dir or tempfile.mkdtemp(prefix="yt_")
    base = _safe_name(info.get("title", "youtube_audio"))
    outtmpl = str(Path(out_dir) / f"{base}.%(ext)s")

    opts = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        # ekstrak jadi mp3 supaya konsisten & didukung whisper/ffmpeg
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        return None, f"Gagal mengunduh audio: {e}", None

    # cari file mp3 hasil ekstraksi
    candidates = list(Path(out_dir).glob(f"{base}.mp3")) or list(Path(out_dir).glob("*.mp3"))
    if not candidates:
        return None, "Audio berhasil diproses tapi berkas tidak ditemukan.", None
    return str(candidates[0]), None, info
