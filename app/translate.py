"""
translate.py — Terjemahan kalimat Jawa/Sunda -> Indonesia (offline) memakai
NLLB-200 distilled 600M (Meta, lisensi CC-BY-NC 4.0: untuk riset non-komersial).

Model hanya dimuat saat pertama kali dibutuhkan (lazy). Unduhan pertama
sekitar 2,5 GB dari Hugging Face, lalu tersimpan di cache lokal. Hasilnya
adalah terjemahan mesin dan harus diberi label demikian di antarmuka.
"""

from __future__ import annotations

from typing import Optional, Tuple

MODEL_ID = "facebook/nllb-200-distilled-600M"
LANG_CODES = {"Jawa": "jav_Latn", "Sunda": "sun_Latn"}
TARGET = "ind_Latn"

INSTALL_HINT = ("Fitur terjemahan membutuhkan library tambahan. Jalankan: "
                "pip install transformers sentencepiece torch")


def available() -> bool:
    try:
        import transformers  # noqa: F401
        import sentencepiece  # noqa: F401
        import torch  # noqa: F401
        return True
    except ImportError:
        return False


_LOADED = False


def downloaded() -> bool:
    """True bila berkas model sudah ada di cache Hugging Face lokal."""
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(MODEL_ID, "config.json"), str)
    except Exception:
        return False


def loaded() -> bool:
    """True bila model sudah dimuat ke memori selama aplikasi menyala."""
    return _LOADED


def status_text() -> str:
    """Teks indikator yang sesuai keadaan model, supaya tidak menyesatkan."""
    if loaded():
        return "Menerjemahkan…"
    if downloaded():
        return "Memuat model terjemahan ke memori (hanya sekali selama aplikasi menyala)…"
    return "Mengunduh model terjemahan sekitar 2,5 GB (hanya sekali di perangkat ini)…"


def load() -> Tuple[object, object]:
    global _LOADED
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_ID)
    model.eval()
    _LOADED = True
    return tok, model


def translate(tok_model: Tuple[object, object], text: str, lang: Optional[str]) -> str:
    import torch
    tok, model = tok_model
    tok.src_lang = LANG_CODES.get(lang or "Jawa", "jav_Latn")
    enc = tok(text, return_tensors="pt", truncation=True, max_length=256)
    with torch.no_grad():
        out = model.generate(**enc, forced_bos_token_id=tok.convert_tokens_to_ids(TARGET),
                             max_new_tokens=256, num_beams=4)
    return tok.batch_decode(out, skip_special_tokens=True)[0].strip()
