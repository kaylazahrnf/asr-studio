"""
editor.py — Transkrip interaktif + mode koreksi dalam SATU komponen dua arah
(st.components.v2). Pengguna bisa mendengar dan mengoreksi di tempat yang sama.

Mode Baca   : kalimat aktif menyala saat audio diputar, klik kalimat untuk
              lompat, istilah dialek bergaris bawah (arti muncul saat hover),
              tombol "Terjemahkan" pada kalimat yang mengandung istilah dialek.
Mode Koreksi: tiap segmen punya tombol putar (hanya memutar potongan itu),
              opsi "Ulangi segmen", kotak teks, label "Diubah", teks sebelumnya
              dicoret, urungkan per segmen & urungkan semua.
              Pintasan: Tab = segmen berikutnya, Ctrl+Spasi = putar segmen.

Komunikasi ke Python:
  state   "edits"      -> {index: teks_baru} (dikirim saat kotak teks ditinggalkan)
  trigger "translate"  -> index segmen yang minta diterjemahkan
  trigger "need_audio" -> komponen belum punya audio (mis. setelah muat ulang)

Audio dikirim ke browser SEKALI per hasil, lalu disimpan sebagai blob URL di
browser (window.__asr) supaya rerun berikutnya tidak mengirim ulang berkas besar.
"""

from __future__ import annotations

import base64
import html as _html
import re
from typing import Any, Dict, List, Optional

import streamlit as st

from . import dialect
from .exporters import format_timestamp

_TOKEN_RE = re.compile(r"([\w]+(?:-[\w]+)*)", re.UNICODE)


def annotate(text: str) -> str:
    out = []
    for part in _TOKEN_RE.split(text or ""):
        if not part:
            continue
        hit = dialect.lookup(part) if _TOKEN_RE.fullmatch(part) else None
        if hit:
            out.append(f'<span class="dw" data-g="{_html.escape(hit[0])} · {_html.escape(hit[1])}">'
                       f'{_html.escape(part)}</span>')
        else:
            out.append(_html.escape(part))
    return "".join(out)


CSS = r"""
:host{all:initial}
*{box-sizing:border-box}
.root{font-family:'Plus Jakarta Sans',system-ui,-apple-system,'Segoe UI',sans-serif;color:#0A1633}
.card{background:rgba(255,255,255,.78);border:1px solid rgba(10,22,51,.08);border-radius:18px;padding:16px 18px;display:flex;gap:16px;align-items:center}
.play{width:48px;height:48px;border-radius:50%;border:0;background:#1E4FD8;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;transition:background .2s,transform .15s}
.play:hover{background:#163BA8;transform:scale(1.04)}
.wave{position:relative;flex:1;height:56px;cursor:pointer}
canvas{width:100%;height:56px;display:block}
.ph{position:absolute;top:0;bottom:0;width:2px;background:#0A1633;border-radius:1px;pointer-events:none}
.mk{position:absolute;bottom:-7px;height:3px;border-radius:2px;background:#F59E0B}
.meta{display:flex;flex-direction:column;align-items:flex-end;gap:6px;font-size:12px;color:#5A6781;flex-shrink:0}
.mono{font-family:'IBM Plex Mono',ui-monospace,monospace}
select{font:inherit;font-size:12px;border:1px solid rgba(10,22,51,.14);border-radius:8px;padding:3px 6px;background:#fff;color:#0A1633}
.chk{display:flex;gap:6px;align-items:center;cursor:pointer;user-select:none}
.bar{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:14px 0 10px;flex-wrap:wrap}
.seg-ctl{display:inline-flex;padding:4px;background:rgba(10,22,51,.05);border-radius:12px;gap:2px}
.seg-ctl button{border:0;background:transparent;padding:7px 14px;border-radius:9px;font:inherit;font-size:13px;font-weight:500;color:#3D4B66;cursor:pointer;transition:all .2s}
.seg-ctl button.on{background:#fff;color:#0A1633;font-weight:700;box-shadow:0 1px 3px rgba(10,22,51,.1)}
.info{font-size:13px;color:#3D4B66;display:flex;align-items:center;gap:12px}
.prog{width:140px;height:6px;border-radius:3px;background:rgba(30,79,216,.1);overflow:hidden}
.prog i{display:block;height:6px;background:#1E4FD8;transition:width .3s}
.btn{border:1px solid rgba(10,22,51,.14);background:#fff;color:#0A1633;border-radius:10px;padding:7px 14px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;transition:all .2s}
.btn:hover{border-color:#1E4FD8;color:#1E4FD8}
.btn:disabled{opacity:.45;cursor:default;border-color:rgba(10,22,51,.14);color:#0A1633}
.list{max-height:560px;overflow-y:auto;background:rgba(255,255,255,.78);border:1px solid rgba(10,22,51,.08);border-radius:18px;padding:8px}
.row{display:grid;grid-template-columns:92px 1fr;gap:14px;padding:12px 14px;border-radius:12px;transition:background .25s;animation:fi .35s ease both}
@keyframes fi{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.row.read{cursor:pointer}.row.read:hover{background:rgba(30,79,216,.04)}
.row.on{background:rgba(30,79,216,.08)}
.row.on .t{color:#1E4FD8;font-weight:600}
.t{font-size:12px;color:#5A6781;line-height:24px;display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.tp{display:inline-flex;align-items:center;gap:6px;border:0;background:transparent;padding:0;font:inherit;font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:12px;color:#1E4FD8;cursor:pointer}
.x{font-size:15px;line-height:25px}
.badge{display:inline-block;font-size:11px;font-weight:600;padding:1px 8px;border-radius:999px;margin-left:6px;vertical-align:1px;font-family:'Plus Jakarta Sans',system-ui,sans-serif}
.rv{color:#92400E;background:#FEF3C7}
.ch{color:#fff;background:#1E4FD8}
.dw{position:relative;color:#163BA8;border-bottom:1.5px dotted #3B6BFF;cursor:help}
.dw:hover::after{content:attr(data-g);position:absolute;left:50%;bottom:130%;transform:translateX(-50%);white-space:nowrap;background:#0A1633;color:#fff;font-size:12px;padding:5px 10px;border-radius:8px;z-index:9;line-height:1.4}
.trb{margin-top:6px;border:0;background:transparent;padding:0;font:inherit;font-size:12px;font-weight:600;color:#1E4FD8;cursor:pointer}
.tr{margin-top:6px;font-size:13px;color:#3D4B66;background:rgba(30,79,216,.05);border-radius:8px;padding:6px 10px}
.tr b{font-size:11px;color:#5A6781;font-weight:600;display:block}
textarea{width:100%;resize:vertical;min-height:50px;border-radius:12px;border:1px solid rgba(10,22,51,.12);background:#fff;padding:10px 14px;font:inherit;font-size:15px;line-height:24px;color:#0A1633;transition:border-color .2s,box-shadow .2s}
textarea:focus{outline:none;border-color:#3B6BFF;box-shadow:0 0 0 3px rgba(59,107,255,.14)}
.prev{font-size:12px;color:#5A6781;margin-top:6px;display:flex;justify-content:space-between;gap:10px;align-items:flex-start}
.prev s{color:#8793A8}
.undo{border:0;background:transparent;font:inherit;font-size:12px;font-weight:600;color:#1E4FD8;cursor:pointer;white-space:nowrap}
.keys{font-size:12px;color:#5A6781;margin-top:10px;display:flex;gap:18px;flex-wrap:wrap}
kbd{font-family:'IBM Plex Mono',ui-monospace,monospace;background:rgba(10,22,51,.06);border-radius:5px;padding:1px 6px;color:#0A1633}
.warn{font-size:13px;color:#92400E;background:#FEF3C7;border-radius:10px;padding:8px 12px;margin-bottom:10px}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

JS = r"""
export default function (component) {
  const { data, parentElement, setStateValue, setTriggerValue } = component;
  if (!data) return;
  const G = (window.__asr = window.__asr || { audio: {}, peaks: {}, edits: {}, mode: {}, reviewed: {}, focus: null, player: null, cur: null });
  const rid = data.rid;
  const key = rid + (data.src === "clean" ? ":clean" : "");

  // ---- audio: simpan sebagai blob URL sekali saja ----
  function b64ToUrl(b64, mime) {
    const bin = atob(b64); const u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    return URL.createObjectURL(new Blob([u8], { type: mime }));
  }
  if (data.audio && !G.audio[key]) G.audio[key] = b64ToUrl(data.audio, data.mime);
  if (!G.audio[key]) { setTriggerValue("need_audio", key + "|" + Date.now()); }

  if (!G.edits[rid]) G.edits[rid] = Object.assign({}, data.edits || {});
  if (!G.reviewed[rid]) G.reviewed[rid] = {};
  const S = data.segs, D = data.dur || (S.length ? S[S.length - 1].e : 1);
  const edits = G.edits[rid];

  // ---- player global (tetap berbunyi walau komponen dirender ulang) ----
  if (!G.player) G.player = new Audio();
  const au = G.player;
  if (G.cur !== key && G.audio[key]) { au.pause(); au.src = G.audio[key]; G.cur = key; G.segEnd = null; }

  // ---- idempoten: kalau root untuk hasil ini sudah ada, cukup perbarui bagian dinamis ----
  let root = parentElement.querySelector(".root");
  if (root && root.dataset.key === key && root.dataset.v === String(data.version)) {
    // salin terjemahan baru ke data milik tampilan yang sudah ada, lalu perbarui
    const old = root.__S || [];
    S.forEach((s, i) => { if (old[i] && s.tr) old[i].tr = s.tr; });
    if (root.__upd) root.__upd(); return;
  }
  const keepScroll = root ? (root.querySelector(".list") || {}).scrollTop : 0;
  if (root) root.remove();
  root = document.createElement("div"); root.className = "root"; root.dataset.key = key; root.dataset.v = String(data.version);
  parentElement.appendChild(root);
  root.__S = S;

  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = (t) => { t = Math.max(0, Math.floor(t)); return String(Math.floor(t / 60)).padStart(2, "0") + ":" + String(t % 60).padStart(2, "0"); };
  const mode = () => G.mode[rid] || "read";
  const PLAY = '<svg width="18" height="18" viewBox="0 0 24 24" fill="#fff"><path d="M7 4l13 8-13 8z"/></svg>';
  const PAUSE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="#fff"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>';
  const MINI = '<svg width="11" height="11" viewBox="0 0 24 24" fill="#1E4FD8"><path d="M7 4l13 8-13 8z"/></svg>';

  root.innerHTML = `
    ${data.warn ? `<div class="warn">${esc(data.warn)}</div>` : ""}
    <div class="card">
      <button class="play" id="pb" aria-label="Putar atau jeda">${au.paused ? PLAY : PAUSE}</button>
      <div class="wave" id="wv"><canvas id="cv"></canvas><div class="ph" id="ph"></div></div>
      <div class="meta"><span class="mono" id="tm">00:00 / ${fmt(D)}</span>
        <select id="sp" aria-label="Kecepatan putar">${[0.75, 1, 1.25, 1.5].map(v => `<option value="${v}" ${au.playbackRate == v ? "selected" : ""}>${String(v).replace(".", ",")}×</option>`).join("")}</select>
        <label class="chk"><input type="checkbox" id="fl" ${G.follow === false ? "" : "checked"}> Ikuti audio</label></div>
    </div>
    <div class="bar">
      <div class="seg-ctl" role="tablist">
        <button data-m="read" class="${mode() === "read" ? "on" : ""}">Baca</button>
        <button data-m="edit" class="${mode() === "edit" ? "on" : ""}">Koreksi</button>
      </div>
      <div class="info" id="info"></div>
    </div>
    <div class="list" id="ls"></div>
    <div class="keys" id="keys"></div>`;

  const $ = (s) => root.querySelector(s);
  const cv = $("#cv"), ph = $("#ph"), wv = $("#wv"), ls = $("#ls");

  S.forEach((s) => { if (s.low) { const m = document.createElement("div"); m.className = "mk"; m.style.left = (s.s / D * 100) + "%"; m.style.width = Math.max(0.4, (s.e - s.s) / D * 100) + "%"; wv.appendChild(m); } });

  function draw() {
    const r = window.devicePixelRatio || 1, w = cv.clientWidth || 600, h = 56;
    cv.width = w * r; cv.height = h * r; const c = cv.getContext("2d"); c.scale(r, r);
    const n = Math.floor(w / 5), p = (au.currentTime || 0) / D, pk = G.peaks[key];
    for (let i = 0; i < n; i++) {
      const v = pk ? pk[Math.floor(i / n * pk.length)] : 0.25 + 0.2 * Math.abs(Math.sin(i * 0.4));
      const bh = Math.max(3, v * h * 0.95);
      c.fillStyle = (i / n < p) ? "#1E4FD8" : "#C9D5EE"; c.beginPath();
      c.roundRect ? c.roundRect(i * 5, (h - bh) / 2, 3, bh, 1.5) : c.rect(i * 5, (h - bh) / 2, 3, bh); c.fill();
    }
    ph.style.left = (p * 100) + "%";
    const tm = $("#tm"); if (tm) tm.textContent = fmt(au.currentTime || 0) + " / " + fmt(D);
  }
  if (!G.peaks[key] && G.audio[key]) {
    fetch(G.audio[key]).then(r => r.arrayBuffer()).then(b => new (window.AudioContext || window.webkitAudioContext)().decodeAudioData(b)).then(buf => {
      const d = buf.getChannelData(0), N = 400, st = Math.floor(d.length / N); const pk = []; let mx = 0;
      for (let i = 0; i < N; i++) { let m = 0; for (let j = 0; j < st; j += 16) { const a = Math.abs(d[i * st + j]); if (a > m) m = a; } pk.push(m); if (m > mx) mx = m; }
      G.peaks[key] = pk.map(x => x / (mx || 1)); draw();
    }).catch(() => {});
  }

  // ---- baris ----
  const textOf = (i) => (edits[i] !== undefined ? edits[i] : S[i].text);
  const changedCount = () => Object.keys(edits).filter(i => edits[i] !== S[i].text).length;

  function renderInfo() {
    const info = $("#info"); const keys = $("#keys");
    if (mode() === "edit") {
      const rv = Object.keys(G.reviewed[rid]).length, n = S.length;
      info.innerHTML = `<span><b>${changedCount()}</b> segmen diubah</span>
        <span class="prog" title="Segmen yang sudah diputar atau diedit"><i style="width:${n ? rv / n * 100 : 0}%"></i></span>
        <span>${rv} dari ${n} ditinjau</span>
        <label class="chk"><input type="checkbox" id="lp" ${G.loop ? "checked" : ""}> Ulangi segmen</label>
        <button class="btn" id="ua" ${changedCount() ? "" : "disabled"}>Urungkan semua</button>`;
      keys.innerHTML = `<span><kbd>Tab</kbd> segmen berikutnya</span><span><kbd>Ctrl</kbd> + <kbd>Spasi</kbd> putar ulang segmen</span><span>Perubahan tersimpan selama sesi ini</span>`;
      $("#lp").onchange = (e) => { G.loop = e.target.checked; };
      $("#ua").onclick = () => { Object.keys(edits).forEach(k => delete edits[k]); push(); renderList(); renderInfo(); };
    } else {
      info.innerHTML = changedCount() ? `<span><b>${changedCount()}</b> segmen sudah dikoreksi</span>` : `<span>Klik kalimat untuk memutar audio dari titik tersebut</span>`;
      keys.innerHTML = "";
    }
  }

  function renderList() {
    const edit = mode() === "edit";
    ls.innerHTML = S.map((s, i) => {
      const txt = textOf(i), changed = txt !== s.text;
      const badges = (s.low ? '<span class="badge rv">Perlu ditinjau</span>' : "") + (changed ? '<span class="badge ch">Diubah</span>' : "");
      if (edit) {
        return `<div class="row" data-i="${i}">
          <div class="t"><button class="tp" data-play="${i}" tabindex="-1" aria-label="Putar segmen ${fmt(s.s)}">${MINI}${fmt(s.s)}</button>${badges.replace(/margin-left:6px/g, "")}</div>
          <div><textarea data-i="${i}" rows="2" aria-label="Teks segmen ${fmt(s.s)}">${esc(txt)}</textarea>
          ${changed ? `<div class="prev"><span>Sebelumnya: <s>${esc(s.text)}</s></span><button class="undo" data-undo="${i}" tabindex="-1">Urungkan</button></div>` : ""}</div></div>`;
      }
      const body = changed ? esc(txt) : s.html;
      const tr = s.tr ? `<div class="tr"><b>Terjemahan mesin</b>${esc(s.tr)}</div>` : (s.dialect ? `<button class="trb" data-tr="${i}">Terjemahkan ke Bahasa Indonesia</button>` : "");
      return `<div class="row read" data-i="${i}"><span class="t mono">${fmt(s.s)}</span><div><span class="x">${body}</span>${badges}${tr}</div></div>`;
    }).join("");
    markActive(true);
  }

  function push() { setStateValue("edits", Object.assign({}, edits)); }

  function playSeg(i, loopable) {
    const s = S[i]; if (!s || !G.audio[key]) return;
    G.reviewed[rid][i] = 1; au.currentTime = s.s + 0.01; G.segEnd = loopable ? { s: s.s, e: s.e } : null; au.play();
    if (mode() === "edit") renderInfo();
  }

  let active = -1;
  function markActive(force) {
    const t = au.currentTime || 0; const k = S.findIndex(s => t >= s.s && t < s.e);
    if (k === active && !force) return;
    const prev = ls.querySelector(".row.on"); if (prev) prev.classList.remove("on");
    active = k; if (k < 0) return;
    const row = ls.querySelector(`.row[data-i="${k}"]`); if (!row) return; row.classList.add("on");
    const fl = $("#fl"); if (!force && fl && fl.checked && mode() === "read" && !au.paused) ls.scrollTop = row.offsetTop - ls.clientHeight / 3;
  }

  function updateTranslations() {
    S.forEach((s, i) => {
      if (!s.tr) return; const row = root.querySelector(`.row.read[data-i="${i}"]`); if (!row) return;
      const b = row.querySelector(".trb"); if (b) { const d = document.createElement("div"); d.className = "tr"; d.innerHTML = `<b>Terjemahan mesin</b>${esc(s.tr)}`; b.replaceWith(d); }
    });
  }

  // ---- event ----
  $("#pb").onclick = () => { G.segEnd = null; au.paused ? au.play() : au.pause(); };
  $("#sp").onchange = (e) => { au.playbackRate = +e.target.value; };
  $("#fl").onchange = (e) => { G.follow = e.target.checked; };
  wv.onclick = (e) => { const b = wv.getBoundingClientRect(); G.segEnd = null; au.currentTime = (e.clientX - b.left) / b.width * D; draw(); };
  root.querySelectorAll(".seg-ctl button").forEach(b => b.onclick = () => {
    G.mode[rid] = b.dataset.m; root.querySelectorAll(".seg-ctl button").forEach(x => x.classList.toggle("on", x === b));
    renderList(); renderInfo();
  });
  ls.addEventListener("click", (e) => {
    const p = e.target.closest("[data-play]"); if (p) { playSeg(+p.dataset.play, true); return; }
    const u = e.target.closest("[data-undo]"); if (u) { delete edits[+u.dataset.undo]; push(); renderList(); renderInfo(); return; }
    const t = e.target.closest("[data-tr]"); if (t) { t.textContent = "Menerjemahkan…"; t.disabled = true; setTriggerValue("translate", t.dataset.tr + "|" + Date.now()); return; }
    const r = e.target.closest(".row.read"); if (r) playSeg(+r.dataset.i, false);
  });
  ls.addEventListener("focusin", (e) => { if (e.target.tagName === "TEXTAREA") { const i = +e.target.dataset.i; G.focus = { rid, i }; G.reviewed[rid][i] = 1; renderInfo(); } });
  ls.addEventListener("change", (e) => {
    if (e.target.tagName !== "TEXTAREA") return;
    const i = +e.target.dataset.i, v = e.target.value.trim();
    if (v === S[i].text) delete edits[i]; else edits[i] = v;
    const row = e.target.closest(".row"); const t = row.querySelector(".t");
    t.querySelectorAll(".ch").forEach(x => x.remove());
    const old = row.querySelector(".prev"); if (old) old.remove();
    if (edits[i] !== undefined) {
      t.insertAdjacentHTML("beforeend", '<span class="badge ch">Diubah</span>');
      e.target.insertAdjacentHTML("afterend", `<div class="prev"><span>Sebelumnya: <s>${esc(S[i].text)}</s></span><button class="undo" data-undo="${i}" tabindex="-1">Urungkan</button></div>`);
    }
    renderInfo(); push();
  });
  ls.addEventListener("keydown", (e) => {
    if (e.target.tagName !== "TEXTAREA") return;
    if (e.ctrlKey && (e.code === "Space" || e.key === " ")) { e.preventDefault(); playSeg(+e.target.dataset.i, true); }
  });

  au.ontimeupdate = () => {
    if (G.segEnd && au.currentTime >= G.segEnd.e) {
      if (G.loop && mode() === "edit") au.currentTime = G.segEnd.s + 0.01; else { au.pause(); G.segEnd = null; }
    }
    if (root.isConnected) { draw(); markActive(false); }
  };
  au.onplay = () => { const b = root.querySelector("#pb"); if (b) b.innerHTML = PAUSE; };
  au.onpause = () => { const b = root.querySelector("#pb"); if (b) b.innerHTML = PLAY; };

  root.__upd = updateTranslations;
  renderList(); renderInfo(); draw();
  if (keepScroll) ls.scrollTop = keepScroll;
  if (G.focus && G.focus.rid === rid && mode() === "edit") {
    const ta = ls.querySelector(`textarea[data-i="${G.focus.i}"]`); if (ta) { ta.focus({ preventScroll: true }); }
  }
  window.addEventListener("resize", draw);
}
"""

_NAME = "asr_transcript_editor"
_COMPONENT = st.components.v2.component(_NAME, css=CSS, js=JS)


def _mount(**kwargs):
    """Pasang komponen; daftarkan ulang bila registry runtime baru (mis. setelah
    server dimuat ulang atau saat pengujian)."""
    global _COMPONENT
    try:
        return _COMPONENT(**kwargs)
    except Exception as e:  # StreamlitAPIException: not registered
        if "not registered" not in str(e):
            raise
        _COMPONENT = st.components.v2.component(_NAME, css=CSS, js=JS)
        return _COMPONENT(**kwargs)


def render(rid: str, segments: List[Dict[str, Any]], low_conf_ids: set, duration: float,
           audio: Optional[bytes], mime: str, send_audio: bool,
           edits: Dict[int, str], translations: Dict[int, str], version: int,
           src: str = "orig", warn: str = ""):
    """Pasang komponen. Return objek hasil (atribut: edits, translate, need_audio)."""
    segs = []
    for s in segments:
        text = str(s.get("text", "")).strip()
        idx = len(segs)
        segs.append({"s": float(s["start"]), "e": float(s["end"]), "text": text,
                     "html": annotate(text), "low": s.get("segment_id") in low_conf_ids,
                     "dialect": bool(dialect.find_terms(text)), "tr": translations.get(idx)})
    payload = {
        "rid": rid, "src": src, "version": version, "warn": warn,
        "dur": float(duration or (segs[-1]["e"] if segs else 1)),
        "segs": segs, "edits": {str(k): v for k, v in edits.items()},
        "mime": mime, "audio": base64.b64encode(audio).decode() if (audio and send_audio) else None,
    }
    return _mount(data=payload, key=f"editor_{rid}_{src}",
                      on_edits_change=lambda: None, on_translate_change=lambda: None,
                      on_need_audio_change=lambda: None)
