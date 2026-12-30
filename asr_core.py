"""
asr_core.py — Inti logika ASR yang dipakai bersama.

Modul ini SENGAJA dipisah supaya benchmark CLI (benchmark/run_benchmark.py) dan
aplikasi Streamlit memakai logika yang PERSIS SAMA. Kalau logika transkripsi /
normalisasi / perhitungan WER ditulis dua kali, angka di laporan bisa beda
dengan angka di aplikasi — itu masalah metodologis, bukan cuma masalah rapi.

Isi modul:
  1. Konfigurasi (prompt, kosakata dialek, parameter decoding)
  2. Normalisasi teks (dipakai sebelum hitung WER)
  3. Loader ground truth (toleran banyak format)
  4. Metrik (WER, CER, hits/sub/del/ins, dialect recall, confusion pairs)
  5. Deteksi halusinasi
  6. Backend ASR (openai-whisper & faster-whisper) + manajemen memori
  7. Utilitas (device, durasi audio, file id, seeding)

Tidak ada satupun import berat (whisper/torch) di level modul — semuanya lazy,
supaya modul ini bisa di-import & di-test tanpa GPU / tanpa whisper terpasang.

Versi: 5.1
Perubahan 5.0 -> 5.1 (untuk fitur 'segmen kurang yakin' di aplikasi Streamlit,
tanpa mengubah perilaku benchmark):
  - transcribe() sekarang ikut membawa skor kepercayaan per-segmen
    (avg_logprob, no_speech_prob, compression_ratio) dari kedua backend.
  - _std_segment() bisa melampirkan field 'confidence' opsional; skema
    'metadata' (ground truth) TIDAK berubah.
  - Fungsi baru segment_confidence_flag(): patokan tunggal penanda segmen
    'kurang yakin', dipakai bersama app supaya tidak ditulis ulang.
"""

from __future__ import annotations

import gc
import json
import os
import re
import subprocess
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

__version__ = "5.1"

# ============================================================================
# 1. KONFIGURASI
# ============================================================================

DEFAULT_INITIAL_PROMPT = """Wawancara dalam Bahasa Indonesia dengan aksen Jawa dan Sunda,
dilakukan di lingkungan sekolah atau pesantren (pondok).

Kata-kata khas yang sering muncul:
- Bahasa Jawa: nggih, mboten, kenopo, kulo, niki, niku, teng mriki, kemriki,
  iki tah, wes, ora, gantrima, nggembol, buyon, disinggeram, mbuli, ngurundung
- Bahasa informal/campuran: ndak, nda, jamkos, nraktir, dicak, ngolok-ngolok,
  gata-gata, ngurundung, mondok, dipondok, pondok
- Kata slang: gak mempan, udah, nge-blank, nge-gym, solid, bandel, kubris
- Kata asing yang ditulis apa adanya: chat, badmood, overthinking, friendly
- Sebutan: ustadzah, ustadz (jangan diterjemahkan jadi saudaraku)
- Konteks: bullying, perundungan, pesantren, pondok, teman sebaya

Transkripsi apa adanya, jangan koreksi ke bahasa baku."""


# Kosakata dialek untuk metrik "dialect recall": berapa persen kata khas
# Jawa/Sunda/slang yang ada di ground truth berhasil ditangkap model.
DEFAULT_DIALECT_VOCAB = {
    # Jawa
    "nggih", "mboten", "kenopo", "kenapo", "kulo", "niki", "niku", "teng",
    "mriki", "kemriki", "iki", "tah", "wes", "wis", "ora", "gantrima",
    "nggembol", "buyon", "disinggeram", "mbuli", "ngurundung", "medhok",
    "lha", "lho", "to", "tho", "yo", "opo", "piye", "ndak", "nda", "mbak",
    "mas", "cah", "kowe", "aku", "arep", "iso", "durung", "uwis", "ngono",
    # Sunda
    "atuh", "teh", "mah", "euy", "aya", "kumaha", "hayang", "abdi", "punten",
    "sok", "geus", "keur", "bade", "hatur", "nuhun",
    # Informal / slang / konteks
    "jamkos", "nraktir", "dicak", "ngolok", "gata", "mondok", "dipondok",
    "pondok", "mempan", "bandel", "kubris", "pesantren", "perundungan",
    "bullying", "ustadzah", "ustadz", "santri", "santriwati",
}


@dataclass
class NormalizationConfig:
    """Aturan normalisasi teks sebelum WER dihitung.

    PENTING untuk laporan: apapun pilihannya, aturan ini harus sama untuk
    ground truth dan hipotesis, dan harus ditulis eksplisit di Bab Metodologi.
    """
    lowercase: bool = True
    split_hyphen: bool = True          # ngolok-ngolok -> ngolok ngolok
    strip_punctuation: bool = True
    collapse_whitespace: bool = True
    numbers_to_words: bool = False     # "3" -> "tiga" (opsional)
    remove_fillers: bool = False       # buang eh/hmm/emm (opsional)
    variant_map: Dict[str, str] = field(default_factory=dict)  # {"gak": "nggak"}

    def describe(self) -> str:
        aktif = [k for k, v in (
            ("lowercase", self.lowercase),
            ("split-hyphen", self.split_hyphen),
            ("strip-punctuation", self.strip_punctuation),
            ("numbers-to-words", self.numbers_to_words),
            ("remove-fillers", self.remove_fillers),
        ) if v]
        if self.variant_map:
            aktif.append(f"variant-map({len(self.variant_map)} entri)")
        return ", ".join(aktif) if aktif else "(tanpa normalisasi)"


@dataclass
class DecodeConfig:
    """Parameter decoding Whisper. Default = konfigurasi anti-halusinasi."""
    language: str = "id"
    task: str = "transcribe"
    use_prompt: bool = True
    initial_prompt: str = DEFAULT_INITIAL_PROMPT
    # Daftar temperature = safeguard AKTIF. Kalau satu segmen kena
    # compression_ratio/logprob threshold, Whisper mengulang decode dengan
    # temperature lebih tinggi, bukan mempertahankan halusinasi.
    temperature: Tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
    compression_ratio_threshold: float = 2.4
    logprob_threshold: float = -1.0
    no_speech_threshold: float = 0.6
    # False = halusinasi tidak menular antar segmen. Wajib untuk audio yang
    # terpotong-potong hasil editing.
    condition_on_previous_text: bool = False
    beam_size: Optional[int] = None    # None = greedy (default whisper)
    word_timestamps: bool = False
    fp16: Optional[bool] = None        # None = auto (True kalau cuda)
    vad_filter: bool = False           # khusus faster-whisper

    def prompt_or_none(self) -> Optional[str]:
        return self.initial_prompt if self.use_prompt else None


FILLER_WORDS = {
    "eh", "ehh", "eee", "ehm", "hm", "hmm", "hmmm", "mm", "mmm", "emm",
    "um", "uh", "ah", "aa", "e", "anu",
}

NUMBER_WORDS = {
    "0": "nol", "1": "satu", "2": "dua", "3": "tiga", "4": "empat",
    "5": "lima", "6": "enam", "7": "tujuh", "8": "delapan", "9": "sembilan",
    "10": "sepuluh", "11": "sebelas", "12": "dua belas", "13": "tiga belas",
    "14": "empat belas", "15": "lima belas", "16": "enam belas",
    "17": "tujuh belas", "18": "delapan belas", "19": "sembilan belas",
    "20": "dua puluh", "30": "tiga puluh", "40": "empat puluh",
    "50": "lima puluh", "60": "enam puluh", "70": "tujuh puluh",
    "80": "delapan puluh", "90": "sembilan puluh", "100": "seratus",
    "1000": "seribu",
}


# ============================================================================
# 2. NORMALISASI TEKS
# ============================================================================

_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize_text(text: Optional[str],
                   cfg: Optional[NormalizationConfig] = None) -> str:
    """Normalisasi teks. Aman untuk None / string kosong."""
    if not text:
        return ""
    cfg = cfg or NormalizationConfig()
    t = str(text)

    if cfg.lowercase:
        t = t.lower()
    if cfg.split_hyphen:
        # tanda hubung & underscore jadi spasi supaya "ngolok-ngolok"
        # dihitung 2 token, konsisten dengan output Whisper yang kadang
        # menulisnya terpisah.
        t = t.replace("-", " ").replace("_", " ")
    if cfg.strip_punctuation:
        t = _PUNCT_RE.sub(" ", t)

    tokens = t.split()

    if cfg.variant_map:
        tokens = [cfg.variant_map.get(w, w) for w in tokens]
    if cfg.numbers_to_words:
        tokens = [NUMBER_WORDS.get(w, w) for w in tokens]
        # hasil map bisa mengandung spasi ("dua belas") -> pecah lagi
        tokens = " ".join(tokens).split()
    if cfg.remove_fillers:
        tokens = [w for w in tokens if w not in FILLER_WORDS]

    out = " ".join(tokens)
    if cfg.collapse_whitespace:
        out = _WS_RE.sub(" ", out).strip()
    return out


# ============================================================================
# 3. LOADER GROUND TRUTH
# ============================================================================

_SRT_TIME_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->")


def _from_srt_or_vtt(raw: str) -> str:
    lines = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.upper().startswith("WEBVTT"):
            continue
        if s.isdigit():
            continue
        if _SRT_TIME_RE.match(s) or "-->" in s:
            continue
        lines.append(s)
    return " ".join(lines)


def load_ground_truth(path: str | Path) -> str:
    """Baca ground truth jadi SATU string teks.

    Format yang didukung:
      - .json : [ {"text": ...}, ... ]
                {"segments": [ {"text": ...} ]}
                {"text": "..."}
                ["kalimat", "kalimat"]
      - .txt  : teks polos
      - .srt / .vtt : subtitle (timestamp dibuang)

    Raise ValueError dengan pesan jelas kalau file tidak bisa dibaca —
    lebih baik gagal keras di awal daripada diam-diam menghasilkan WER palsu.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Ground truth tidak ditemukan: {p}")

    suffix = p.suffix.lower()
    raw = p.read_text(encoding="utf-8-sig", errors="replace")

    if suffix in {".txt"}:
        return _WS_RE.sub(" ", raw).strip()
    if suffix in {".srt", ".vtt"}:
        return _WS_RE.sub(" ", _from_srt_or_vtt(raw)).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON ground truth rusak ({p.name}): {e}") from e

    if isinstance(data, dict):
        if "segments" in data:
            data = data["segments"]
        elif "text" in data:
            return _WS_RE.sub(" ", str(data["text"])).strip()
        else:
            raise ValueError(
                f"Struktur JSON tidak dikenali di {p.name}: dict tanpa "
                f"key 'segments'/'text' (key yang ada: {list(data)[:8]})"
            )

    if not isinstance(data, list):
        raise ValueError(f"Struktur JSON tidak dikenali di {p.name}: {type(data)}")

    texts: List[str] = []
    for seg in data:
        if isinstance(seg, dict):
            t = str(seg.get("text", "") or "").strip()
        else:
            t = str(seg).strip()
        if t:
            texts.append(t)
    return _WS_RE.sub(" ", " ".join(texts)).strip()


def load_ground_truth_segments(path: str | Path) -> List[Dict[str, Any]]:
    """Versi segmen (untuk tampilan side-by-side di app). Bisa list kosong."""
    p = Path(path)
    if p.suffix.lower() != ".json":
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("segments", [])
    if not isinstance(data, list):
        return []
    return [s for s in data if isinstance(s, dict)]


# ============================================================================
# 4. METRIK
# ============================================================================

def _require_jiwer():
    try:
        import jiwer  # noqa: F401
    except ImportError as e:  # pragma: no cover
        raise ImportError(
            "Library 'jiwer' belum terpasang. Jalankan: pip install jiwer"
        ) from e
    return sys.modules["jiwer"]


def _process_words(ref: str, hyp: str):
    """Shim jiwer: process_words (>=3.x) atau compute_measures (2.x)."""
    jiwer = _require_jiwer()
    if hasattr(jiwer, "process_words"):
        return jiwer.process_words(ref, hyp)
    m = jiwer.compute_measures(ref, hyp)  # type: ignore[attr-defined]

    class _Compat:
        hits = m.get("hits", 0)
        substitutions = m.get("substitutions", 0)
        deletions = m.get("deletions", 0)
        insertions = m.get("insertions", 0)
        wer = m.get("wer", 0.0)
        alignments = []
        references = [ref.split()]
        hypotheses = [hyp.split()]

    return _Compat()


def dialect_stats(ref_norm: str, hyp_norm: str,
                  vocab: Optional[set] = None) -> Tuple[int, int, Optional[float]]:
    """(jumlah kata dialek di GT, yang tertangkap, recall %). None kalau GT
    tidak mengandung kata dialek sama sekali."""
    vocab = vocab or DEFAULT_DIALECT_VOCAB
    ref_tokens = ref_norm.split()
    hyp_counts: Dict[str, int] = {}
    for w in hyp_norm.split():
        hyp_counts[w] = hyp_counts.get(w, 0) + 1

    ref_dialect = [t for t in ref_tokens if t in vocab]
    total = len(ref_dialect)
    recalled = 0
    # hitung berbasis multiset supaya 3x "nggih" di GT tidak dianggap
    # tertangkap semua hanya karena model menulis "nggih" sekali.
    for t in ref_dialect:
        if hyp_counts.get(t, 0) > 0:
            hyp_counts[t] -= 1
            recalled += 1
    recall = round(100.0 * recalled / total, 2) if total else None
    return total, recalled, recall


def collect_substitution_pairs(out) -> List[Tuple[str, str]]:
    """Ambil pasangan (kata_GT, kata_hasil) dari alignment jiwer.

    Berguna untuk analisis kualitatif Bab 4: kata apa yang paling sering
    salah dikenali (mis. 'ustadzah' -> 'saudaraku')."""
    pairs: List[Tuple[str, str]] = []
    alignments = getattr(out, "alignments", None) or []
    refs = getattr(out, "references", None) or []
    hyps = getattr(out, "hypotheses", None) or []
    for i, chunks in enumerate(alignments):
        if i >= len(refs) or i >= len(hyps):
            break
        r, h = refs[i], hyps[i]
        for c in chunks:
            if getattr(c, "type", "") != "substitute":
                continue
            rw = r[c.ref_start_idx:c.ref_end_idx]
            hw = h[c.hyp_start_idx:c.hyp_end_idx]
            for a, b in zip(rw, hw):
                pairs.append((a, b))
    return pairs


def compute_metrics(reference: str,
                    hypothesis: str,
                    norm_cfg: Optional[NormalizationConfig] = None,
                    dialect_vocab: Optional[set] = None,
                    return_pairs: bool = False):
    """Hitung semua metrik. Return None kalau ground truth kosong.

    Aman untuk hipotesis kosong (dihitung WER 100%, semua deletion) —
    ini kasus nyata ketika Whisper menolak audio yang terlalu pelan.
    """
    jiwer = _require_jiwer()
    ref_norm = normalize_text(reference, norm_cfg)
    hyp_norm = normalize_text(hypothesis, norm_cfg)

    ref_wc = len(ref_norm.split())
    hyp_wc = len(hyp_norm.split())

    if ref_wc == 0:
        return (None, []) if return_pairs else None

    d_total, d_rec, d_recall = dialect_stats(ref_norm, hyp_norm, dialect_vocab)

    if hyp_wc == 0:
        metrics = {
            "wer": 100.0, "cer": 100.0,
            "hits": 0, "substitutions": 0, "deletions": ref_wc, "insertions": 0,
            "ref_word_count": ref_wc, "hyp_word_count": 0,
            "dialect_total": d_total, "dialect_recalled": 0,
            "dialect_recall": 0.0 if d_total else None,
            "empty_hyp": True,
        }
        return (metrics, []) if return_pairs else metrics

    out = _process_words(ref_norm, hyp_norm)
    try:
        c = jiwer.cer(ref_norm, hyp_norm)
    except Exception:
        c = float("nan")

    metrics = {
        "wer": round(float(out.wer) * 100, 2),
        "cer": round(float(c) * 100, 2),
        "hits": int(out.hits),
        "substitutions": int(out.substitutions),
        "deletions": int(out.deletions),
        "insertions": int(out.insertions),
        "ref_word_count": ref_wc,
        "hyp_word_count": hyp_wc,
        "dialect_total": d_total,
        "dialect_recalled": d_rec,
        "dialect_recall": d_recall,
        "empty_hyp": False,
    }
    if return_pairs:
        return metrics, collect_substitution_pairs(out)
    return metrics


# ============================================================================
# 5. DETEKSI HALUSINASI
# ============================================================================

def hallucination_report(text: str,
                         min_words: int = 30,
                         unique_ratio_threshold: float = 0.35,
                         ngram: int = 4,
                         ngram_repeat_threshold: int = 4) -> Dict[str, Any]:
    """Heuristik deteksi halusinasi berulang (loop) pada output Whisper.

    Tiga sinyal:
      - unique_ratio : rasio kata unik terhadap total kata (rendah = loop)
      - max_ngram_repeat : berapa kali n-gram paling sering muncul
      - zlib_ratio : rasio kompresi teks (tinggi = sangat repetitif)
    """
    words = normalize_text(text).split()
    n = len(words)
    report: Dict[str, Any] = {
        "n_words": n, "unique_ratio": None,
        "max_ngram_repeat": 0, "zlib_ratio": None, "hallucination": False,
    }
    if n == 0:
        return report

    report["unique_ratio"] = round(len(set(words)) / n, 3)

    if n >= ngram:
        counts: Dict[Tuple[str, ...], int] = {}
        for i in range(n - ngram + 1):
            g = tuple(words[i:i + ngram])
            counts[g] = counts.get(g, 0) + 1
        report["max_ngram_repeat"] = max(counts.values())

    raw = " ".join(words).encode("utf-8")
    if raw:
        try:
            report["zlib_ratio"] = round(len(raw) / max(len(zlib.compress(raw)), 1), 2)
        except Exception:
            pass

    if n >= min_words:
        flags = [
            report["unique_ratio"] < unique_ratio_threshold,
            report["max_ngram_repeat"] >= ngram_repeat_threshold,
            (report["zlib_ratio"] or 0) > 6.0,
        ]
        report["hallucination"] = sum(bool(f) for f in flags) >= 2
    return report


def segment_confidence_flag(text: str,
                            avg_logprob: Optional[float] = None,
                            no_speech_prob: Optional[float] = None,
                            logprob_threshold: float = -1.0,
                            no_speech_threshold: float = 0.6,
                            ngram: int = 3,
                            ngram_repeat_threshold: int = 3) -> bool:
    """Tandai SATU segmen sebagai 'kurang yakin' (untuk UI aplikasi Streamlit).

    Dipakai bersama supaya definisi 'kurang yakin' konsisten di semua tempat,
    bukan ditulis ulang beda-beda per file.

    Gabungan dua sinyal:
      1. Confidence asli dari decoder (avg_logprob rendah / no_speech_prob
         tinggi) -- tersedia dari openai-whisper maupun faster-whisper.
         Ambang default disamakan dengan DecodeConfig supaya konsisten dengan
         safeguard anti-halusinasi yang sudah dipakai saat decoding.
      2. Pengulangan kata DI DALAM segmen itu sendiri -- ambang lebih rendah
         dari hallucination_report() karena satu segmen jauh lebih pendek
         dari transkrip penuh (hallucination_report perlu >=30 kata untuk
         menilai, sedangkan kebanyakan segmen jauh lebih pendek dari itu).

    Aman kalau avg_logprob / no_speech_prob None (backend tidak menyediakan):
    sinyal itu dilewati, penilaian jatuh ke pengulangan kata saja.
    """
    if avg_logprob is not None and avg_logprob < logprob_threshold:
        return True
    if no_speech_prob is not None and no_speech_prob > no_speech_threshold:
        return True
    words = normalize_text(text).split()
    if len(words) >= ngram * 2:
        counts: Dict[Tuple[str, ...], int] = {}
        for i in range(len(words) - ngram + 1):
            g = tuple(words[i:i + ngram])
            counts[g] = counts.get(g, 0) + 1
        if counts and max(counts.values()) >= ngram_repeat_threshold:
            return True
    return False


# ============================================================================
# 6. BACKEND ASR
# ============================================================================

_DEVICE_CACHE: Optional[str] = None

KNOWN_WHISPER_MODELS = {
    "tiny", "tiny.en", "base", "base.en", "small", "small.en",
    "medium", "medium.en", "large", "large-v1", "large-v2", "large-v3",
    "large-v3-turbo", "turbo",
}


def get_device() -> str:
    global _DEVICE_CACHE
    if _DEVICE_CACHE is None:
        try:
            import torch
            _DEVICE_CACHE = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            _DEVICE_CACHE = "cpu"
    return _DEVICE_CACHE


def set_seed(seed: int = 0) -> None:
    """Kunci semua RNG supaya hasil run bisa direproduksi."""
    import random
    random.seed(seed)
    try:
        import numpy as np
        np.random.seed(seed)
    except Exception:
        pass
    try:
        import torch
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass


def load_asr_model(model_name: str, backend: str = "whisper",
                   device: Optional[str] = None,
                   compute_type: Optional[str] = None):
    """Load model. Return objek model (tipe tergantung backend)."""
    device = device or get_device()
    if backend == "whisper":
        try:
            import whisper
        except ImportError as e:
            raise ImportError(
                "openai-whisper belum terpasang. "
                "Jalankan: pip install openai-whisper"
            ) from e
        return whisper.load_model(model_name, device=device)

    if backend == "faster-whisper":
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise ImportError(
                "faster-whisper belum terpasang. "
                "Jalankan: pip install faster-whisper"
            ) from e
        if compute_type is None:
            compute_type = "float16" if device == "cuda" else "int8"
        return WhisperModel(model_name, device=device, compute_type=compute_type)

    raise ValueError(f"Backend tidak dikenal: {backend}")


def unload_model(model) -> None:
    """Bebaskan memori GPU sebelum load model berikutnya."""
    try:
        del model
    except Exception:
        pass
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:
        pass


def transcribe(model, audio_path: str | Path,
               cfg: Optional[DecodeConfig] = None,
               backend: str = "whisper") -> Dict[str, Any]:
    """Transkripsi satu file. Return dict {text, segments, language, backend}.

    Segmen dikembalikan dalam struktur yang SAMA dengan format ground truth
    (segment_id/speaker/start/end/text/metadata) supaya app Streamlit bisa
    langsung memakai hasilnya tanpa konversi.
    """
    cfg = cfg or DecodeConfig()
    audio_path = str(audio_path)
    device = get_device()
    fp16 = cfg.fp16 if cfg.fp16 is not None else (device == "cuda")
    temperature = tuple(cfg.temperature) if isinstance(cfg.temperature, (list, tuple)) \
        else cfg.temperature

    if backend == "whisper":
        kwargs: Dict[str, Any] = dict(
            language=cfg.language,
            task=cfg.task,
            initial_prompt=cfg.prompt_or_none(),
            temperature=temperature,
            compression_ratio_threshold=cfg.compression_ratio_threshold,
            logprob_threshold=cfg.logprob_threshold,
            no_speech_threshold=cfg.no_speech_threshold,
            condition_on_previous_text=cfg.condition_on_previous_text,
            word_timestamps=cfg.word_timestamps,
            fp16=fp16,
            verbose=False,
        )
        if cfg.beam_size:
            kwargs["beam_size"] = cfg.beam_size
        result = model.transcribe(audio_path, **kwargs)
        raw_segments = result.get("segments", []) or []
        language = result.get("language", cfg.language)
        segments = [_std_segment(
            i, s.get("start", 0.0), s.get("end", 0.0),
            str(s.get("text", "")).strip(),
            confidence={
                "avg_logprob": s.get("avg_logprob"),
                "no_speech_prob": s.get("no_speech_prob"),
                "compression_ratio": s.get("compression_ratio"),
            },
        ) for i, s in enumerate(raw_segments, 1)]

    elif backend == "faster-whisper":
        seg_iter, info = model.transcribe(
            audio_path,
            language=cfg.language,
            task=cfg.task,
            initial_prompt=cfg.prompt_or_none(),
            temperature=list(temperature) if isinstance(temperature, tuple) else temperature,
            compression_ratio_threshold=cfg.compression_ratio_threshold,
            log_prob_threshold=cfg.logprob_threshold,
            no_speech_threshold=cfg.no_speech_threshold,
            condition_on_previous_text=cfg.condition_on_previous_text,
            beam_size=cfg.beam_size or 5,
            word_timestamps=cfg.word_timestamps,
            vad_filter=cfg.vad_filter,
        )
        segments = [_std_segment(
            i, s.start, s.end, (s.text or "").strip(),
            confidence={
                "avg_logprob": getattr(s, "avg_logprob", None),
                "no_speech_prob": getattr(s, "no_speech_prob", None),
                "compression_ratio": getattr(s, "compression_ratio", None),
            },
        ) for i, s in enumerate(seg_iter, 1)]
        language = getattr(info, "language", cfg.language)
    else:
        raise ValueError(f"Backend tidak dikenal: {backend}")

    segments = [s for s in segments if s["text"]]
    text = " ".join(s["text"] for s in segments).strip()
    return {"text": text, "segments": segments,
            "language": language, "backend": backend}


def _std_segment(idx: int, start: float, end: float, text: str,
                 confidence: Optional[Dict[str, Optional[float]]] = None) -> Dict[str, Any]:
    seg = {
        "segment_id": idx,
        "speaker": "unassigned",
        "start": round(float(start or 0.0), 2),
        "end": round(float(end or 0.0), 2),
        "text": text,
        "metadata": {"language_accent": "unassigned", "emotion": "", "safety_label": ""},
    }
    # 'confidence' SENGAJA dipisah dari 'metadata': field metadata harus tetap
    # identik dengan skema ground truth manual (supaya hasil ini bisa langsung
    # jadi draft ground truth baru), sedangkan confidence murni kebutuhan
    # internal UI (menandai segmen kurang yakin) dan boleh dibuang saat
    # mengekspor ke format ground truth. Hanya dilampirkan kalau backend
    # benar-benar menyediakan nilainya (tidak semua-None).
    if confidence and any(v is not None for v in confidence.values()):
        seg["confidence"] = confidence
    return seg


# ============================================================================
# 7. UTILITAS
# ============================================================================

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".mp4", ".webm"}

# Sufiks hasil preprocessing yang harus diabaikan saat mencocokkan audio<->GT
_ID_SUFFIXES = (
    "_cleaned", "_clean", "_denoised", "_dn", "_norm", "_normalized",
    "_16k", "_16khz", "_mono", "_final", "_ground_truth", "_groundtruth",
    "_gt", "_transcript", "_fix", "_fixed",
)


def extract_file_id(name: str | Path) -> str:
    """K1_cleaned.wav -> 'K1' ; wawancara-03_16k.mp3 -> 'WAWANCARA-03'.

    Dibuat generik supaya tetap jalan untuk 32 file dengan pola nama apapun,
    bukan cuma pola K/P/S seperti versi lama.
    """
    stem = Path(str(name)).stem
    low = stem.lower()
    changed = True
    while changed:
        changed = False
        for suf in _ID_SUFFIXES:
            if low.endswith(suf):
                stem = stem[: len(stem) - len(suf)]
                low = stem.lower()
                changed = True
    stem = stem.strip(" -_.")
    return stem.upper() if stem else Path(str(name)).stem.upper()


def match_key(name: str | Path) -> str:
    """Kunci pencocokan longgar: huruf+angka saja, huruf besar.
    'K-1', 'k_1', 'K1' semuanya -> 'K1'."""
    return re.sub(r"[^A-Z0-9]", "", extract_file_id(name).upper())


def probe_duration(path: str | Path) -> Optional[float]:
    """Durasi audio dalam detik. None kalau tidak bisa dideteksi."""
    p = str(path)
    try:
        import soundfile as sf
        info = sf.info(p)
        if info.samplerate:
            return round(info.frames / float(info.samplerate), 2)
    except Exception:
        pass
    try:
        import wave
        with wave.open(p, "rb") as w:
            if w.getframerate():
                return round(w.getnframes() / float(w.getframerate()), 2)
    except Exception:
        pass
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", p],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode == 0 and out.stdout.strip():
            return round(float(out.stdout.strip()), 2)
    except Exception:
        pass
    return None


def format_hhmmss(seconds: Optional[float]) -> str:
    if seconds is None:
        return ""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def load_json_if_exists(path: Optional[str | Path]) -> Optional[Any]:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {p}")
    return json.loads(p.read_text(encoding="utf-8-sig"))


def load_vocab_file(path: Optional[str | Path]) -> set:
    """Baca kosakata dialek dari .txt (1 kata per baris) atau .json (list)."""
    if not path:
        return set(DEFAULT_DIALECT_VOCAB)
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        words = data if isinstance(data, list) else list(data)
    else:
        words = p.read_text(encoding="utf-8-sig").splitlines()
    return {normalize_text(w) for w in words if str(w).strip()}


def load_prompt_file(path: Optional[str | Path]) -> str:
    if not path:
        return DEFAULT_INITIAL_PROMPT
    return Path(path).read_text(encoding="utf-8-sig").strip()
