"""
wordcloud_util.py — Buat gambar wordcloud dari teks transkrip.

Wordcloud memvisualkan kata yang paling sering muncul. Supaya bermakna:
  - stopword (kata fungsi: yang, itu, saya, dan, ...) dibuang, kalau tidak
    wordcloud isinya cuma kata umum yang tidak informatif.
  - kata dialek TIDAK dibuang (nggih, mboten, dst) — sesuai keputusan bahwa
    istilah lokal justru penting untuk riset.

Mengembalikan PNG sebagai bytes (bukan file) supaya cocok dengan st.image dan
tidak menulis ke disk.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from typing import List, Optional

from . import config as cfg

# Stopword Bahasa Indonesia (ringkas tapi mencakup kata fungsi tersering).
# Sengaja TIDAK memasukkan kata dialek Jawa/Sunda.
STOPWORDS_ID = {
    "yang", "untuk", "pada", "ke", "para", "namun", "menurut", "antara",
    "dia", "dua", "ia", "seperti", "jika", "sehingga", "kembali", "dan",
    "tidak", "ini", "itu", "atau", "dengan", "akan", "juga", "dari", "saya",
    "aku", "kamu", "kita", "mereka", "adalah", "dalam", "bisa", "ada", "kan",
    "nya", "tersebut", "dapat", "oleh", "karena", "sudah", "saat", "lebih",
    "punya", "belum", "masih", "hanya", "sangat", "semua", "banyak", "kalau",
    "gitu", "gini", "terus", "jadi", "kayak", "kaya", "sih", "deh", "dong",
    "aja", "udah", "gak", "nggak", "enggak", "tapi", "biar", "bikin", "buat",
    "apa", "siapa", "kenapa", "mana", "kapan", "bagaimana", "yaitu", "yakni",
    "ya", "nah", "oh", "eh", "hmm", "kok", "lah", "pun", "toh", "juga",
    "mau", "ingin", "harus", "boleh", "pernah", "sering", "kadang", "selalu",
    "di", "an", "se", "pak", "bu", "mas", "mbak",
    # tambahan: konjungsi, kata depan, pengisi percakapan
    "tapi", "tetapi", "lalu", "kemudian", "agar", "supaya", "bahwa", "setelah",
    "sebelum", "ketika", "sambil", "serta", "maupun", "bahkan", "hingga",
    "sampai", "sama", "kalo", "trus", "abis", "habis", "emang", "memang",
    "gimana", "begitu", "begini", "seperti", "kayaknya", "mungkin", "banget",
    "cuma", "saja", "lagi", "baru", "tadi", "nanti", "sekarang", "kemarin",
    "orang", "hal", "sih", "lho", "loh", "yah", "iya", "oke", "ok", "emm",
    "ehm", "hmm", "mmm", "anu", "gini", "gitu", "kami", "kalian", "beliau",
    "dia", "nya", "kah", "pula", "tuh", "nih", "dulu", "kali", "satu",
}


def _clean_tokens(text: str) -> List[str]:
    text = text.lower()
    # pertahankan huruf, angka, dan tanda hubung dalam kata (ngolok-ngolok)
    text = re.sub(r"[^\w\s-]", " ", text, flags=re.UNICODE)
    tokens = []
    for w in text.split():
        w = w.strip("-_")
        if len(w) < cfg.WORDCLOUD_MIN_WORD_LEN:
            continue
        if w in STOPWORDS_ID:
            continue
        if w.isdigit():
            continue
        tokens.append(w)
    return tokens


def word_frequencies(text: str, top_n: Optional[int] = None) -> dict:
    counts = Counter(_clean_tokens(text))
    if top_n:
        return dict(counts.most_common(top_n))
    return dict(counts)


def generate_png(text: str) -> Optional[bytes]:
    """Buat wordcloud PNG (bytes). None kalau teks kosong / tak cukup kata.

    Impor berat (wordcloud, matplotlib) dilakukan di dalam fungsi supaya modul
    ini ringan saat di-import dan tidak gagal kalau library belum terpasang
    di lingkungan yang tidak butuh wordcloud.
    """
    freqs = word_frequencies(text, top_n=cfg.WORDCLOUD_MAX_WORDS)
    if len(freqs) < 3:
        return None

    try:
        import random
        from wordcloud import WordCloud
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    palette = cfg.WORDCLOUD_PALETTE

    def color_func(*args, **kwargs):
        return random.choice(palette)

    wc = WordCloud(
        width=1000, height=500,
        mode="RGBA", background_color=None,
        color_func=color_func,
        prefer_horizontal=0.92,
        margin=6,
        max_words=cfg.WORDCLOUD_MAX_WORDS,
        relative_scaling=0.5,
    ).generate_from_frequencies(freqs)

    fig = plt.figure(figsize=(10, 5))
    fig.patch.set_alpha(0)
    plt.imshow(wc, interpolation="bilinear")
    plt.axis("off")
    plt.tight_layout(pad=0)

    buf = io.BytesIO()
    plt.savefig(buf, format="png", transparent=True,
                bbox_inches="tight", pad_inches=0.12, dpi=130)
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
