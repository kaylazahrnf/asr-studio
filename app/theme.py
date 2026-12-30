"""
theme.py — Tema terang "ASR Studio": putih kebiruan, aksen biru kobalt,
kartu kaca (glass) yang lembut, latar gradasi bergerak pelan, dan animasi
masuk/scroll yang halus. Efek sengaja dibuat minimal (tanpa glow/neon).
Semua animasi mati otomatis bila pengguna memilih "reduce motion".
"""

from __future__ import annotations

import html as _html
from typing import Dict, List

from . import config as cfg

_WAVE1 = "M0 30 Q60 8 120 30 " + " ".join(f"T{x} 30" for x in range(240, 2881, 120))
_WAVE2 = "M0 30 Q90 16 180 30 " + " ".join(f"T{x} 30" for x in range(360, 2881, 180))


def inject_css() -> str:
    return """
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=Instrument+Serif:ital@0;1&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--ink:#0A1633;--soft:#3D4B66;--muted:#5A6781;--pri:#1E4FD8;--pri-d:#163BA8;--line:rgba(10,22,51,.08)}
html,body,.stApp,[class*="css"],button,input,textarea,select{font-family:'Plus Jakarta Sans',system-ui,sans-serif!important}
.stApp{background:#F7F9FF;color:var(--ink)}
.stApp::before{content:"";position:fixed;inset:-20%;z-index:0;pointer-events:none;
 background:radial-gradient(38% 34% at 82% 8%,rgba(59,107,255,.16),transparent 70%),
            radial-gradient(34% 30% at 10% 12%,rgba(125,178,255,.18),transparent 70%),
            radial-gradient(30% 28% at 55% 85%,rgba(160,196,255,.12),transparent 70%);
 animation:drift 36s ease-in-out infinite alternate}
@keyframes drift{0%{transform:translate(0,0) scale(1)}50%{transform:translate(-3%,2%) scale(1.05)}100%{transform:translate(2%,-2%) scale(1)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
@keyframes waveMove{from{transform:translateX(0)}to{transform:translateX(-1440px)}}
@keyframes reveal{from{opacity:0;transform:translateY(24px)}to{opacity:1;transform:none}}
header[data-testid="stHeader"]{background:rgba(255,255,255,.72);backdrop-filter:blur(16px) saturate(160%);-webkit-backdrop-filter:blur(16px) saturate(160%);border-bottom:1px solid rgba(10,22,51,.06);height:64px}
[data-testid="stAppDeployButton"],#MainMenu,[data-testid="stMainMenu"],footer,[data-testid="stSidebarCollapsedControl"],[data-testid="stStatusWidget"]{display:none!important}
header [data-testid="stLogo"],header img[data-testid="stHeaderLogo"]{height:30px!important;max-height:30px!important}
header a[data-testid="stTopNavLink"],header [data-testid="stTopNavLink"]{border-radius:999px!important;padding:6px 14px!important;font-weight:500;color:#3D4B66!important;transition:background .2s}
header [data-testid="stTopNavLink"]:hover{background:rgba(30,79,216,.06)!important}
header [data-testid="stTopNavLink"][aria-current="page"],header [data-testid="stTopNavLink"].active{background:rgba(30,79,216,.09)!important;color:#0A1633!important;font-weight:700}
header [data-testid="stTopNavLink"] *{color:inherit!important}
.main .block-container,[data-testid="stMainBlockContainer"]{max-width:1180px;padding-top:5rem;position:relative;z-index:1}
h1,h2,h3,h4{color:var(--ink)!important;letter-spacing:-.02em}
/* kartu kaca */
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:20px!important;animation:fadeUp .55s cubic-bezier(.2,.7,.2,1) both}
.stVerticalBlock [data-testid="stVerticalBlockBorderWrapper"]{background:rgba(255,255,255,.66);backdrop-filter:blur(18px) saturate(150%);-webkit-backdrop-filter:blur(18px) saturate(150%);border-color:var(--line)!important;box-shadow:0 1px 2px rgba(10,22,51,.04),0 10px 30px -18px rgba(10,22,51,.18)}
/* tombol */
.stButton>button,.stDownloadButton>button{border-radius:12px;border:1px solid rgba(10,22,51,.12);background:rgba(255,255,255,.9);color:var(--ink);font-weight:600;padding:.55rem 1.1rem;transition:all .2s ease}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--pri);color:var(--pri);transform:translateY(-1px)}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:var(--pri);border:0;color:#fff;min-height:52px;font-size:15px}
.stButton>button[kind="primary"]:hover,.stDownloadButton>button[kind="primary"]:hover{background:var(--pri-d);color:#fff}
.stButton>button[kind="primary"] *,.stDownloadButton>button[kind="primary"] *{color:#fff!important}
.stButton>button[kind="primary"] p{font-weight:700;letter-spacing:-.01em}
.stButton>button:focus,.stDownloadButton>button:focus{box-shadow:none!important;outline:none!important}
.stButton>button:focus-visible,.stDownloadButton>button:focus-visible{outline:2px solid rgba(30,79,216,.35)!important;outline-offset:2px}
.stButton>button:disabled{background:#E3E9F5!important;color:#8793A8!important}
/* input */
.stTextInput input,.stTextArea textarea,div[data-baseweb="select"]>div{border-radius:12px!important;background:rgba(255,255,255,.9)!important}
[data-testid="stFileUploaderDropzone"]{background:linear-gradient(180deg,rgba(238,243,255,.8),rgba(255,255,255,.5));border:1.5px dashed rgba(30,79,216,.3);border-radius:16px;transition:border-color .2s,background .2s}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--pri);background:rgba(238,243,255,.95)}
/* area unggah audio utama: besar saat daftar masih kosong, ringkas setelah ada berkas */
.st-key-drop_big [data-testid="stFileUploaderDropzone"]{min-height:190px;flex-direction:column;justify-content:center;align-items:center;gap:12px;text-align:center;padding:28px 20px}
.st-key-drop_big [data-testid="stFileUploaderDropzone"]::before{content:"";width:44px;height:44px;border-radius:12px;background:rgba(30,79,216,.1) url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%231E4FD8' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'><path d='M12 16V4'/><path d='m7 9 5-5 5 5'/><path d='M20 16v3a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-3'/></svg>") center/22px no-repeat;order:-2}
.st-key-drop_big [data-testid="stFileUploaderDropzone"]::after{content:"Tarik dan lepas berkas audio ke sini, atau klik Upload";order:-1;font-size:15px;font-weight:600;color:var(--ink);margin-bottom:2px}
.st-key-drop_big [data-testid="stFileUploaderDropzoneInstructions"]{order:2}
.st-key-drop_big [data-testid="stFileUploaderDropzone"]>span,.st-key-drop_big [data-testid="stFileUploaderDropzone"] button{order:1}
/* tab */
.stTabs [data-baseweb="tab-list"]{gap:22px;border-bottom:1px solid var(--line)}
.stTabs [data-baseweb="tab"]{background:transparent;padding:8px 2px 12px;font-weight:600;color:var(--muted)}
.stTabs [aria-selected="true"]{color:var(--ink)!important}
.stTabs [data-baseweb="tab-highlight"]{background:var(--pri)}
.stTabs [data-baseweb="tab-panel"]{animation:fadeIn .4s ease both}
.stProgress>div>div>div>div{background:var(--pri)}
details{border-radius:14px!important;border-color:var(--line)!important;background:rgba(255,255,255,.5)}
[data-testid="stMetricValue"]{font-weight:800;letter-spacing:-.03em}
/* komponen kustom */
.nav{display:flex;justify-content:space-between;align-items:center;padding:4px 0 8px;animation:fadeIn .6s both}
.brand{font-size:19px;font-weight:800;letter-spacing:-.03em;color:var(--ink)}
.brand i{font-family:'Instrument Serif',Georgia,serif;font-weight:400;font-size:22px;color:var(--pri)}
.pill{display:inline-flex;align-items:center;gap:8px;font-size:13px;color:var(--soft);padding:6px 14px;border-radius:999px;background:rgba(255,255,255,.75);border:1px solid var(--line)}
.dot{width:7px;height:7px;border-radius:50%;background:var(--pri)}
.hero{text-align:center;padding:28px 0 0;animation:fadeUp .8s cubic-bezier(.2,.7,.2,1) both}
.hero h1{font-size:60px!important;line-height:1.08!important;font-weight:800!important;letter-spacing:-.045em!important;margin:0!important;padding:0!important}
.serif{font-family:'Instrument Serif',Georgia,serif;font-style:italic;font-weight:400;letter-spacing:-.01em;color:var(--pri)}
.hero p{font-size:17px;line-height:1.65;color:var(--soft);max-width:600px;margin:16px auto 0}
.wave{position:relative;height:60px;overflow:hidden;opacity:.55;margin:6px 0 10px}
.wave svg{position:absolute;left:0;top:0}
.w1{animation:waveMove 20s linear infinite}.w2{animation:waveMove 30s linear infinite}
.sh{display:flex;flex-direction:column;gap:2px;margin-bottom:6px}
.sh .n{font-family:'IBM Plex Mono',monospace;font-size:12px;color:var(--pri)}
.sh .h{font-size:19px;font-weight:700;letter-spacing:-.02em;color:var(--ink)}
.hint{font-size:12.5px;color:var(--muted);line-height:1.55;margin-top:-6px}
.stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:6px 0 18px}
.stat{background:rgba(255,255,255,.66);border:1px solid var(--line);border-radius:16px;padding:14px 16px;animation:fadeUp .5s both}
.stat:nth-child(2){animation-delay:.05s}.stat:nth-child(3){animation-delay:.1s}.stat:nth-child(4){animation-delay:.15s}.stat:nth-child(5){animation-delay:.2s}
.stat .l{font-size:12px;color:var(--muted);font-weight:500}.stat .v{font-size:23px;font-weight:800;letter-spacing:-.03em;color:var(--ink)}
.review{display:inline-block;font-size:11px;font-weight:600;color:#92400E;background:#FEF3C7;padding:2px 9px;border-radius:999px}
.bar{display:grid;grid-template-columns:120px 1fr 32px;gap:12px;align-items:center;margin:9px 0;font-size:13px}
.bar .tr{height:8px;border-radius:4px;background:rgba(30,79,216,.08);overflow:hidden}
.bar .fi{height:8px;border-radius:4px;background:var(--pri);transform-origin:left;animation:grow .9s cubic-bezier(.2,.7,.2,1) both}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.mono{font-family:'IBM Plex Mono',monospace;font-size:12px;color:var(--muted)}
.gl{display:grid;grid-template-columns:1fr auto;padding:9px 0;border-bottom:1px solid rgba(10,22,51,.05)}
.gl b{color:#163BA8}.gl span{font-size:12px;color:var(--soft)}
.ptl{position:relative;height:22px;border-radius:6px;background:rgba(30,79,216,.07);margin:8px 0}
.ptl i{position:absolute;top:0;bottom:0;border-radius:3px;background:var(--pri);min-width:3px}
@media (prefers-reduced-motion:reduce){*,.stApp::before{animation:none!important;transition:none!important}}
/* ===== PENGAMAN TEMA: warna widget dipaksa terang walau browser/OS dalam mode gelap
   atau config.toml tidak terbaca ===== */
.stApp,.stApp li,.stMarkdown{color:var(--ink)}
.stApp :not(button) > [data-testid="stMarkdownContainer"],.stApp :not(button) > [data-testid="stMarkdownContainer"] p{color:var(--ink)}
[data-testid="stWidgetLabel"],[data-testid="stWidgetLabel"] *{color:var(--ink)!important}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] *{color:var(--muted)!important}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]),
.stVerticalBlock [data-testid="stVerticalBlockBorderWrapper"]{border:1px solid rgba(10,22,51,.09)!important;background:rgba(255,255,255,.7)!important}
div[data-baseweb="select"]>div{background:#fff!important;border:1px solid rgba(10,22,51,.12)!important;color:var(--ink)!important}
div[data-baseweb="select"] *{color:var(--ink)!important}
div[data-baseweb="select"] svg{fill:var(--soft)!important}
div[data-baseweb="popover"] ul,div[data-baseweb="popover"] li,div[data-baseweb="menu"]{background:#fff!important;color:var(--ink)!important}
div[data-baseweb="popover"] li:hover,div[data-baseweb="popover"] li[aria-selected="true"]{background:#EEF3FF!important}
.stTextInput input,.stTextArea textarea{color:var(--ink)!important;border:1px solid rgba(10,22,51,.12)!important}
.stTextInput>div>div,.stTextArea>div>div{background:#fff!important;border-color:rgba(10,22,51,.12)!important}
[data-testid="stFileUploaderDropzone"] *{color:var(--muted)!important}
[data-testid="stFileUploaderDropzone"] button{background:#fff!important;color:var(--ink)!important;border:1px solid rgba(10,22,51,.14)!important;border-radius:10px!important}
[data-testid="stFileUploaderDropzone"] button *{color:var(--ink)!important}
[data-testid="stFileUploaderFile"] *,[data-testid="stFileUploaderFileName"]{color:var(--ink)!important}
.stTabs [data-baseweb="tab"],.stTabs [data-baseweb="tab"] *{color:var(--muted)!important}
.stTabs [aria-selected="true"],.stTabs [aria-selected="true"] *{color:var(--ink)!important}
.stTabs [data-baseweb="tab-highlight"]{background-color:var(--pri)!important}
.stTabs [data-baseweb="tab-border"]{background-color:rgba(10,22,51,.08)!important}
[data-testid="stExpander"] details,[data-testid="stExpander"] summary{background:rgba(255,255,255,.7)!important;color:var(--ink)!important}
[data-testid="stExpander"] summary *{color:var(--ink)!important}
[data-testid="stExpander"] details{border:1px solid rgba(10,22,51,.09)!important}
/* toggle: track abu-abu saat mati, biru saat aktif */
[data-testid="stCheckbox"] label[data-baseweb="checkbox"] > div:first-child{background:#D6DEEC!important}
[data-testid="stCheckbox"] label[data-baseweb="checkbox"]:has(input:checked) > div:first-child{background:var(--pri)!important}
[data-testid="stCheckbox"] label[data-baseweb="checkbox"] > div:first-child > div{background:#fff!important;box-shadow:0 1px 3px rgba(10,22,51,.25)!important}
[data-testid="stCheckbox"] *{color:var(--ink)}
[data-testid="stTooltipIcon"] svg{stroke:var(--muted)!important}
hr{border-color:rgba(10,22,51,.08)!important}
[data-testid="stMetricLabel"] *{color:var(--muted)!important}[data-testid="stMetricValue"]{color:var(--ink)!important}
[data-testid="stAlert"] *{color:inherit}
</style>"""


def nav(status: str = "Model siap") -> str:
    return (f'<div class="nav"><div class="brand">ASR<i>Studio</i></div>'
            f'<span class="pill"><span class="dot"></span>{_html.escape(status)}</span></div>')


def hero() -> str:
    return f"""
<div class="hero">
  <h1>Transkripsi audio,<br><span class="serif" style="font-size:66px">dari rekaman menjadi teks.</span></h1>
  <p>Unggah rekaman wawancara, dengarkan kembali setiap kalimat, lalu unduh transkripnya dalam format yang Anda butuhkan.</p>
</div>
<div class="wave" aria-hidden="true">
  <svg class="w1" width="2880" height="60" viewBox="0 0 2880 60"><path d="{_WAVE1}" fill="none" stroke="#3B6BFF" stroke-opacity=".5" stroke-width="1.4"/></svg>
  <svg class="w2" width="2880" height="60" viewBox="0 0 2880 60"><path d="{_WAVE2}" fill="none" stroke="#7FA8FF" stroke-opacity=".5" stroke-width="1.1"/></svg>
</div>"""


def section_head(num: str, title: str) -> str:
    return f'<div class="sh"><span class="n">{num}</span><span class="h">{_html.escape(title)}</span></div>'


def results_title(n_files: int) -> str:
    return (f'<div style="margin:28px 0 8px;animation:fadeUp .6s both">'
            f'<div style="font-size:13px;font-weight:600;color:{cfg.COLOR_PRIMARY}">Selesai · {n_files} berkas</div>'
            f'<h2 style="font-size:44px;font-weight:800;letter-spacing:-.045em;margin:4px 0 0">Hasil '
            f'<span class="serif" style="font-size:50px">transkripsi.</span></h2></div>')


def stats(items: List[tuple]) -> str:
    cells = "".join(f'<div class="stat"><div class="l">{_html.escape(l)}</div>'
                    f'<div class="v">{_html.escape(str(v))}</div></div>' for l, v in items)
    return f'<div class="stats">{cells}</div>'


def bars(rows: List[tuple]) -> str:
    if not rows:
        return '<div class="mono">Belum cukup kata.</div>'
    mx = max(c for _, c in rows) or 1
    return "".join(f'<div class="bar"><span style="font-weight:600">{_html.escape(w)}</span>'
                   f'<span class="tr"><span class="fi" style="display:block;width:{100*c/mx:.0f}%;animation-delay:{i*.05:.2f}s"></span></span>'
                   f'<span class="mono" style="text-align:right">{c}</span></div>'
                   for i, (w, c) in enumerate(rows))


def glossary(rows: List[Dict], limit: int | None = None) -> str:
    if not rows:
        return '<div class="mono">Tidak ada istilah dialek yang dikenali.</div>'
    rows = rows[:limit] if limit else rows
    return "".join(f'<div class="gl"><b>{_html.escape(r["word"])}</b><span class="mono">{r["count"]}×</span>'
                   f'<span>{r["lang"]} · {_html.escape(r["meaning"])}</span><span></span></div>' for r in rows)


def tempo_svg(per_min: List[int]) -> str:
    if len(per_min) < 2:
        return '<div class="mono">Audio terlalu pendek untuk grafik tempo.</div>'
    w, h, mx = 640, 160, max(per_min) or 1
    pts = " ".join(f"{i*w/(len(per_min)-1):.0f},{h-8-(v/mx)*(h-24):.0f}" for i, v in enumerate(per_min))
    return (f'<svg viewBox="0 0 {w} {h}" style="width:100%;height:auto"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#3B6BFF" stop-opacity=".18"/><stop offset="1" stop-color="#3B6BFF" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon points="0,{h} {pts} {w},{h}" fill="url(#g)"/><polyline points="{pts}" fill="none" stroke="#1E4FD8" stroke-width="2.2" stroke-linejoin="round"/></svg>')


def pause_timeline(pauses: List[Dict], duration: float) -> str:
    marks = "".join(f'<i style="left:{100*p["at"]/duration:.2f}%;width:{100*p["len"]/duration:.2f}%" title="{p["len"]:.1f} detik"></i>'
                    for p in pauses) if duration else ""
    return f'<div class="ptl">{marks}</div>'


def page_title(word: str, serif: str) -> str:
    return (f'<div style="margin:18px 0 6px;animation:fadeUp .6s both"><h1 style="font-size:48px;font-weight:800;'
            f'letter-spacing:-.045em;margin:0;padding:0">{_html.escape(word)} '
            f'<span class="serif" style="font-size:54px">{_html.escape(serif)}</span></h1></div>')
