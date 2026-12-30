"""
config.py — Konfigurasi terpusat aplikasi ASR Studio.

Semua batasan dan angka ajaib dikumpulkan di sini supaya:
  - user tahu batas yang jelas (bukan coba-coba sampai app macet)
  - mudah disesuaikan tanpa mengubah logika di file lain

Model default dan default "Kosakata dialek" per model ditetapkan dari hasil
benchmark final (32 berkas, 24 Jul 2026) dan kondisi perangkat pengguna
(laptop tanpa GPU). Estimasi waktu proses dikalibrasi otomatis dari catatan
proses nyata di perangkat ini (lihat app/runlog.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

# ---------------------------------------------------------------------------
# Identitas
# ---------------------------------------------------------------------------
APP_NAME = "ASR Studio"
APP_TAGLINE = "Transkripsi audio otomatis"

# ---------------------------------------------------------------------------
# Batasan input (ditampilkan ke user, ditegakkan di pipeline)
# ---------------------------------------------------------------------------
MAX_FILES_PER_BATCH = 3
MAX_DURATION_SEC = 60 * 60          # 60 menit per file
MAX_UPLOAD_MB = 200                 # batas ukuran unggahan per file

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
# Urutan tampil di dropdown. Diurut dari paling ringan ke paling berat supaya
# user paham trade-off kecepatan vs akurasi.
AVAILABLE_MODELS: List[str] = ["small", "medium", "large-v3"]

# Model default saat aplikasi dibuka. medium dipilih karena laptop pengguna tidak
# punya GPU: large-v3 paling akurat (WER mikro 35,42%) tetapi di CPU butuh
# ±16x durasi audio, sedangkan medium tanpa kosakata dialek hanya selisih
# 2,37 poin (37,79%). large-v3 tetap bisa dipilih.
DEFAULT_MODEL = "medium"

# Default toggle "Kosakata dialek" (initial prompt) per model, dari benchmark:
#   large-v3 : prompt sedikit membantu (WER 35,76 -> 35,42; dialect recall +3,6 poin)
#   medium   : prompt merugikan secara signifikan (37,79 -> 43,21; p < 0,001)
#   small    : prompt merugikan (45,83 -> 48,00; p = 0,06)
PROMPT_DEFAULT_BY_MODEL = {"small": False, "medium": False, "large-v3": True}

# WER mikro benchmark final (%), kunci (model, kosakata_dialek_aktif).
# Ditampilkan di bawah pilihan model sebagai informasi, bukan klaim akurasi
# untuk audio pengguna.
BENCHMARK_WER_MIKRO = {
    ("small", True): 48.00, ("small", False): 45.83,
    ("medium", True): 43.21, ("medium", False): 37.79,
    ("large-v3", True): 35.42, ("large-v3", False): 35.76,
}

# Backend aplikasi. faster-whisper dipilih karena lebih cepat di CPU dan
# mengeluarkan segmen secara streaming (untuk progress bar real-time).
APP_BACKEND = "faster-whisper"

# ---------------------------------------------------------------------------
# Estimasi waktu (RTF = detik proses per detik audio, di CPU).
# Nilai di bawah hanya PERKIRAAN AWAL yang dipakai sebelum ada catatan proses
# di perangkat ini. Setelah aplikasi dipakai, estimasi memakai median RTF nyata
# dari 5 proses terakhir per model (app/runlog.py).
#   large-v3 16,0 : terukur di laptop pengembang (audio 1:03 -> 1.019 detik)
#   medium 8,0 / small 3,0 : perkiraan, diskalakan dari jumlah parameter model
# ---------------------------------------------------------------------------
RTF_ESTIMATE_CPU = {
    "small": 3.0,
    "medium": 8.0,
    "large-v3": 16.0,
}
RTF_FALLBACK = 2.0

# ---------------------------------------------------------------------------
# Ambang penanda "segmen kurang yakin" (diteruskan ke
# asr_core.segment_confidence_flag). Diselaraskan dengan DecodeConfig.
# ---------------------------------------------------------------------------
LOW_CONFIDENCE_LOGPROB = -1.0
LOW_CONFIDENCE_NO_SPEECH = 0.6

# ---------------------------------------------------------------------------
# Wordcloud
# ---------------------------------------------------------------------------
WORDCLOUD_MAX_WORDS = 60
WORDCLOUD_MIN_WORD_LEN = 3          # buang kata sangat pendek (di, ke, yg)

# ---------------------------------------------------------------------------
# Deskripsi model (tampil di bawah pilihan model)
# ---------------------------------------------------------------------------
MODEL_DESCRIPTIONS = {
    "small": "Cepat, tetapi akurasi lebih rendah.",
    "medium": "Seimbang antara kecepatan dan akurasi.",
    "large-v3": "Paling akurat, proses lebih lambat.",
}

# ---------------------------------------------------------------------------
# Tema terang: putih kebiruan + biru kobalt
# ---------------------------------------------------------------------------
COLOR_BG = "#F7F9FF"
COLOR_INK = "#0A1633"
COLOR_TEXT = "#0A1633"
COLOR_TEXT_SOFT = "#3D4B66"
COLOR_TEXT_MUTED = "#5A6781"
COLOR_PRIMARY = "#1E4FD8"
COLOR_PRIMARY_2 = "#3B6BFF"
COLOR_TINT = "#EEF3FF"
COLOR_REVIEW_BG = "#FEF3C7"      # label "perlu ditinjau" (kuning)
COLOR_REVIEW_TEXT = "#92400E"
COLOR_REVIEW_MARK = "#F59E0B"

# Ambang jeda panjang untuk tab Wawasan (detik)
LONG_PAUSE_SEC = 3.0

# Batas ukuran audio yang disematkan ke pemutar tersinkron (MB).
# Lebih besar dari ini -> pemutar standar supaya browser tidak berat.
PLAYER_MAX_MB = 60

WORDCLOUD_PALETTE = ["#0A1633", "#163BA8", "#1E4FD8", "#3B6BFF", "#5A7FE0", "#6E8FDA"]


# Catatan proses lokal (waktu proses nyata per berkas). Hanya berisi ID berkas
# dan angka, tanpa isi transkrip. Tidak ikut terunggah ke mana pun.
PROCESS_LOG_PATH = Path(__file__).resolve().parent.parent / "data_lokal" / "riwayat_proses.csv"
RTF_SAMPLE_SIZE = 5


def resolve_default_model() -> str:
    """Model default aplikasi (lihat DEFAULT_MODEL)."""
    return DEFAULT_MODEL if DEFAULT_MODEL in AVAILABLE_MODELS else AVAILABLE_MODELS[0]


def default_model_index(models: List[str], default: str) -> int:
    """Index aman untuk st.selectbox — 0 kalau default tak ada di list."""
    try:
        return models.index(default)
    except ValueError:
        return 0


def estimate_seconds(model: str, audio_duration_sec: Optional[float],
                     rtf: Optional[float] = None) -> Optional[float]:
    """Perkiraan durasi proses (detik). None kalau durasi audio tak diketahui.
    rtf: RTF terukur dari perangkat ini (bila ada); jika None dipakai perkiraan awal."""
    if not audio_duration_sec:
        return None
    return audio_duration_sec * (rtf or RTF_ESTIMATE_CPU.get(model, RTF_FALLBACK))
