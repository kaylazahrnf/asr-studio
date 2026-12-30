"""
exporters.py — Ubah hasil transkripsi jadi berkas yang bisa diunduh.

Empat format:
  - .txt  : teks bersih, per segmen dengan timestamp
  - .srt  : subtitle standar (untuk video)
  - .docx : Word, mudah diedit dosen
  - .json : PERSIS format ground truth manual (segment_id/speaker/start/end/
            text/metadata) supaya hasil ini bisa langsung jadi draft ground
            truth baru setelah dikoreksi.

Semua fungsi mengembalikan `bytes` supaya langsung dipakai st.download_button
tanpa menulis file sementara ke disk.
"""

from __future__ import annotations

import io
import json
from typing import Any, Dict, List


def format_timestamp(seconds: float) -> str:
    """Detik -> MM:SS (untuk tampilan & .txt)."""
    seconds = max(0, int(round(float(seconds or 0))))
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _srt_timestamp(seconds: float) -> str:
    """Detik -> HH:MM:SS,mmm (format SRT)."""
    ms = int(round(float(seconds or 0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_plain_text(segments: List[Dict[str, Any]], with_timestamps: bool = True) -> bytes:
    """Teks polos. Dengan timestamp per segmen (default) atau paragraf mengalir."""
    if with_timestamps:
        lines = []
        for seg in segments:
            ts = f"[{format_timestamp(seg.get('start', 0))} - {format_timestamp(seg.get('end', 0))}]"
            lines.append(f"{ts} {str(seg.get('text', '')).strip()}")
        body = "\n".join(lines)
    else:
        body = " ".join(str(seg.get("text", "")).strip() for seg in segments).strip()
    return body.encode("utf-8")


def build_srt(segments: List[Dict[str, Any]]) -> bytes:
    """Subtitle SRT."""
    blocks = []
    for i, seg in enumerate(segments, 1):
        start = _srt_timestamp(seg.get("start", 0))
        end = _srt_timestamp(seg.get("end", 0))
        text = str(seg.get("text", "")).strip()
        blocks.append(f"{i}\n{start} --> {end}\n{text}\n")
    return "\n".join(blocks).encode("utf-8")


def build_ground_truth_json(segments: List[Dict[str, Any]],
                            include_confidence: bool = False) -> bytes:
    """JSON dengan skema IDENTIK ground truth manual.

    Secara default field 'confidence' DIBUANG supaya berkas ini benar-benar
    setara ground truth (yang tidak punya confidence). Set include_confidence=
    True kalau ingin menyimpan skornya untuk keperluan analisis.
    """
    out = []
    for seg in segments:
        clean = {
            "segment_id": seg.get("segment_id"),
            "speaker": seg.get("speaker", "unassigned"),
            "start": seg.get("start", 0.0),
            "end": seg.get("end", 0.0),
            "text": str(seg.get("text", "")).strip(),
            "metadata": seg.get("metadata", {
                "language_accent": "unassigned", "emotion": "", "safety_label": ""}),
        }
        if include_confidence and "confidence" in seg:
            clean["confidence"] = seg["confidence"]
        out.append(clean)
    return json.dumps(out, ensure_ascii=False, indent=2).encode("utf-8")


def build_docx(segments: List[Dict[str, Any]],
               title: str = "Transkrip",
               meta_lines: List[str] | None = None,
               low_conf_ids: set | None = None) -> bytes:
    """Dokumen Word. Segmen kurang yakin ditandai dengan penanda teks [?]
    (bukan warna, supaya tetap terbaca saat dicetak hitam-putih)."""
    from docx import Document
    from docx.shared import Pt, RGBColor

    low_conf_ids = low_conf_ids or set()
    doc = Document()

    doc.add_heading(title, level=1)
    if meta_lines:
        for line in meta_lines:
            p = doc.add_paragraph()
            run = p.add_run(line)
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x70, 0x70, 0x70)
        doc.add_paragraph()

    for seg in segments:
        sid = seg.get("segment_id")
        ts = f"[{format_timestamp(seg.get('start', 0))} - {format_timestamp(seg.get('end', 0))}]"
        para = doc.add_paragraph()
        run_ts = para.add_run(ts + "  ")
        run_ts.font.size = Pt(8)
        run_ts.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
        run_txt = para.add_run(str(seg.get("text", "")).strip())
        run_txt.font.size = Pt(11)
        if sid in low_conf_ids:
            mark = para.add_run("  [?]")
            mark.font.size = Pt(8)
            mark.bold = True
            mark.font.color.rgb = RGBColor(0xB0, 0x6A, 0x00)

    if low_conf_ids:
        doc.add_paragraph()
        note = doc.add_paragraph()
        r = note.add_run("Catatan: [?] menandai segmen yang model kurang yakin, "
                         "sebaiknya dicek ulang dengan mendengarkan audio.")
        r.italic = True
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0xB0, 0x6A, 0x00)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
