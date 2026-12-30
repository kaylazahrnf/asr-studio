"""
insights.py — Statistik sederhana untuk tab "Wawasan".

Semua dihitung dari segmen (start/end/text), tanpa model tambahan:
  - tempo bicara (kata per menit, per menit audio)
  - porsi bicara vs hening
  - jeda panjang (celah antar segmen >= ambang)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import config as cfg


def compute(segments: List[Dict[str, Any]], duration: Optional[float]) -> Dict[str, Any]:
    if not segments:
        return {}
    total_dur = duration or max(float(s.get("end", 0)) for s in segments)
    words_total = sum(len(str(s.get("text", "")).split()) for s in segments)
    speech_sec = sum(max(0.0, float(s["end"]) - float(s["start"])) for s in segments)

    n_min = max(1, int(total_dur // 60) + 1)
    per_min = [0] * n_min
    for s in segments:
        idx = min(n_min - 1, int(float(s["start"]) // 60))
        per_min[idx] += len(str(s.get("text", "")).split())

    pauses = []
    for a, b in zip(segments, segments[1:]):
        gap = float(b["start"]) - float(a["end"])
        if gap >= cfg.LONG_PAUSE_SEC:
            pauses.append({"at": float(a["end"]), "len": gap})

    return {
        "duration": total_dur,
        "wpm_avg": round(words_total / (speech_sec / 60), 0) if speech_sec > 0 else 0,
        "speech_ratio": round(100 * speech_sec / total_dur) if total_dur else 0,
        "per_min": per_min,
        "pauses": pauses,
        "longest_pause": max(pauses, key=lambda p: p["len"]) if pauses else None,
    }
