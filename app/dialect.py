"""
dialect.py — Kamus istilah Jawa/Sunda untuk fitur "Kamus dialek".

Sumber:
  1. Leksikon bilingual NusaX (Winata dkk., EACL 2023; IndoNLP/nusax) untuk
     pasangan Indonesia–Jawa dan Indonesia–Sunda, dibalik menjadi
     kata daerah -> arti Indonesia. Kata yang juga merupakan kata Indonesia
     (menurut korpus NusaX-MT sisi Indonesia) dibuang supaya kata umum seperti
     "ada" atau "apa" tidak ikut ditandai.
     Lisensi leksikon: CC BY-SA 4.0.
  2. Glosarium manual tambahan (kata percakapan & konteks pesantren) yang
     tidak ada di NusaX.
Berkas: app/data/dialect_lexicon.csv (word, lang, meaning, source).
Arti bersifat bantuan baca, bukan rujukan linguistik resmi.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_LEXICON_PATH = Path(__file__).parent / "data" / "dialect_lexicon.csv"
_WORD_RE = re.compile(r"[\w]+(?:-[\w]+)*", re.UNICODE)


@lru_cache(maxsize=1)
def lexicon() -> Dict[str, Tuple[str, str]]:
    """word -> (bahasa, arti). Entri manual diutamakan; kata yang ada di dua
    bahasa digabung, mis. ('Jawa/Sunda', 'cantik')."""
    out: Dict[str, Tuple[str, str]] = {}
    if not _LEXICON_PATH.exists():
        return out
    rows = list(csv.DictReader(open(_LEXICON_PATH, encoding="utf-8")))
    rows.sort(key=lambda r: r["source"] != "manual")  # manual lebih dulu
    for r in rows:
        w = r["word"].strip().lower()
        if w in out:
            lang, meaning = out[w]
            if r["lang"] not in lang.split("/"):
                out[w] = (f"{lang}/{r['lang']}", meaning)
            continue
        out[w] = (r["lang"], r["meaning"])
    return out


def lookup(token: str) -> Optional[Tuple[str, str]]:
    """Cari arti. 'ngolok-ngolok' dicocokkan lewat bagian dasarnya."""
    lex = lexicon()
    t = token.lower()
    if t in lex:
        return lex[t]
    return lex.get(t.split("-")[0])


def find_terms(text: str) -> Counter:
    c: Counter = Counter()
    for m in _WORD_RE.finditer(text or ""):
        w = m.group(0).lower()
        if lookup(w):
            c[w] += 1
    return c


def summary(text: str) -> List[Dict]:
    """Daftar istilah terurut frekuensi: [{word, lang, meaning, count}]."""
    rows = []
    for w, n in find_terms(text).most_common():
        lang, meaning = lookup(w)
        rows.append({"word": w, "lang": lang, "meaning": meaning, "count": n})
    return rows


def dominant_lang(text: str) -> Optional[str]:
    """'Jawa' / 'Sunda' / None — dipakai untuk memilih bahasa sumber terjemahan."""
    c: Counter = Counter()
    for w, n in find_terms(text).items():
        for lang in lookup(w)[0].split("/"):
            c[lang] += n
    return c.most_common(1)[0][0] if c else None
