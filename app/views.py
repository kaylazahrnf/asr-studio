"""
views.py — Tiga halaman aplikasi: Transkripsi, Riwayat sesi, Panduan.

Data kerja (berkas siap proses, transkrip acuan, hasil, koreksi, terjemahan,
audio) disimpan di store.Workspace di memori server, sehingga tetap ada saat
pindah halaman atau memuat ulang, dan hilang saat aplikasi ditutup.
Transkripsi berjalan di thread latar belakang (store.Workspace.start).

State per tab browser (st.session_state) hanya untuk tampilan:
  sent      : set kunci audio yang sudah dikirim ke pemutar di tab ini
  up_key, ref_key, yt_key : penghitung untuk mengosongkan kotak unggah
  seen_ver  : versi Workspace terakhir yang sudah ditampilkan
"""

from __future__ import annotations

import io
import json
import time
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

import asr_core as core

from . import config as cfg
from . import dialect, editor, insights, runlog, store, theme, translate
from . import exporters as ex
from . import pipeline as pl
from . import wordcloud_util as wcloud
from . import youtube as yt

AUDIO_TYPES = ["wav", "mp3", "m4a", "flac", "ogg", "opus", "mp4", "webm"]
PAGES: dict = {}   # diisi streamlit_app.py: {"transkripsi": Page, "riwayat": Page, "panduan": Page}


def init_state() -> None:
    """State per tab browser. Data kerja (berkas, hasil, koreksi) ada di store.Workspace."""
    ss = st.session_state
    for k, v in {"sent": set(), "up_key": 0, "ref_key": 0, "yt_key": 0,
                 "seen_ver": -1, "flash": []}.items():
        ss.setdefault(k, v)
    ss.setdefault("default_model", cfg.resolve_default_model())


def W() -> store.Workspace:
    return store.get()


def _result(rid):
    return next((r for r in list(W().results) if getattr(r, "rid", None) == rid), None)


def label_of(rid) -> str:
    m = W().meta.get(rid, {})
    return f"{m.get('name', '?')} · {m.get('time', '')}"


def corrected_segments(res, ws=None):
    e = (ws or W()).edits.get(res.rid, {})
    return [{**s, "text": e.get(i, s["text"])} for i, s in enumerate(res.segments)]


def _fmt_size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


# ===========================================================================
# Halaman 1 — Transkripsi
# ===========================================================================
def page_transkripsi() -> None:
    ss, ws = st.session_state, W()
    ss.seen_ver = ws.version
    st.markdown(theme.hero(), unsafe_allow_html=True)

    col_src, col_set = st.columns([1.7, 1], gap="large")
    with col_src:
        with st.container(border=True):
            st.markdown(theme.section_head("01", "Sumber audio"), unsafe_allow_html=True)
            tab_up, tab_yt = st.tabs(["Unggah berkas", "Tautan YouTube"])
            with tab_up, st.container(key="drop_big" if not ws.staged else "drop_compact"):
                uploaded = st.file_uploader(
                    f"Pilih hingga {cfg.MAX_FILES_PER_BATCH} berkas, maksimal "
                    f"{cfg.MAX_DURATION_SEC // 60} menit per berkas",
                    type=AUDIO_TYPES, accept_multiple_files=True, key=f"up_{ss.up_key}")
                if uploaded:
                    ss.flash = [m for m in (ws.add_audio(uf.name, bytes(uf.getbuffer()))
                                            for uf in uploaded) if m]
                    ss.up_key += 1
                    st.rerun()
            with tab_yt:
                yt_url = st.text_input("Tautan video", placeholder="https://youtube.com/watch?v=…",
                                       key=f"yt_{ss.yt_key}")
                if yt_url and not yt.is_youtube_url(yt_url):
                    st.warning("Tautan ini tidak dikenali sebagai video YouTube.")
            for m in ss.flash:
                st.warning(m)
            ss.flash = []
            _staged_list(ws)
            _reference_box(ws)

    staged = list(ws.staged)
    done_sha = ws.processed_shas()
    dups = [x for x in staged if x["sha"] in done_sha]
    reprocess = False
    if dups:
        with col_src:
            st.info("Berkas berikut sudah diproses di sesi ini: "
                    + ", ".join(d["name"] for d in dups) + ". Hasilnya bisa dibuka di Riwayat sesi.")
            reprocess = st.checkbox("Proses ulang berkas yang sama", value=False)
    jobs_files = [x for x in staged if reprocess or x["sha"] not in done_sha]
    is_yt = bool(yt_url and yt.is_youtube_url(yt_url))

    with col_set:
        with st.container(border=True):
            st.markdown(theme.section_head("02", "Pengaturan"), unsafe_allow_html=True)
            model_name = st.selectbox("Model", cfg.AVAILABLE_MODELS,
                                      index=cfg.default_model_index(cfg.AVAILABLE_MODELS, ss.default_model))
            hint_box = st.empty()
            st.divider()
            # key per model: default ikut berubah saat model diganti, pilihan pengguna
            # untuk tiap model tetap diingat selama sesi.
            use_prompt = st.toggle("Kosakata dialek",
                                   value=cfg.PROMPT_DEFAULT_BY_MODEL.get(model_name, False),
                                   key=f"prompt_{model_name}",
                                   help="Membantu model mengenali bahasa Jawa dan Sunda.")
            use_denoise = st.toggle("Reduksi noise", value=False,
                                    help="Aktifkan hanya untuk rekaman yang bising. "
                                         "Versi audio bersih dapat diunduh setelah proses selesai.")
            note = cfg.MODEL_DESCRIPTIONS.get(model_name, "")
            if model_name == cfg.DEFAULT_MODEL:
                note += " Disarankan untuk laptop tanpa GPU."
            wer = cfg.BENCHMARK_WER_MIKRO.get((model_name, bool(use_prompt)))
            if wer is not None:
                note += (f"<br>WER benchmark {wer:.2f}% ".replace(".", ",") +
                         f"({'dengan' if use_prompt else 'tanpa'} kosakata dialek, 32 berkas uji).")
            hint_box.markdown(f'<div class="hint">{note}</div>', unsafe_allow_html=True)
        process = st.button("Mulai transkripsi", type="primary", width="stretch",
                            icon=":material/arrow_forward:", icon_position="right",
                            disabled=ws.busy or not (jobs_files or is_yt))
        if ws.busy:
            st.markdown('<div class="hint" style="text-align:center;margin-top:4px">Tunggu proses yang '
                        'sedang berjalan selesai. Berkas baru tetap bisa ditambahkan.</div>',
                        unsafe_allow_html=True)
        elif jobs_files:
            total, basis = runlog.estimate(model_name, [x["dur"] for x in jobs_files])
            if total:
                st.markdown(f'<div class="hint" style="text-align:center;margin-top:4px">Estimasi proses '
                            f'±{max(1, round(total / 60))} menit untuk {len(jobs_files)} berkas '
                            f'({basis}).</div>', unsafe_allow_html=True)

    if process:
        n = len(jobs_files) + (1 if is_yt else 0)
        err = pl.check_batch_limits(n)
        if not err:
            err = ws.start([dict(x) for x in jobs_files], model_name, use_prompt, use_denoise,
                           yt_url if is_yt else None)
        if err:
            st.error(err)
        else:
            if is_yt:
                ss.yt_key += 1
            st.rerun()

    job_panel()
    if ws.results:
        _render_results_area()


def _staged_list(ws) -> None:
    """Berkas audio yang sudah diunggah dan menunggu diproses, beserta pasangan acuannya."""
    staged = list(ws.staged)
    if not staged:
        return
    st.markdown("**Siap diproses**")
    opts = [None] + [r["sid"] for r in ws.refs]
    names = {r["sid"]: r["name"] for r in ws.refs}
    for x in staged:
        with st.container(border=True):
            c1, c2, c3 = st.columns([2.2, 2.2, 0.6], vertical_alignment="center")
            dur = core.format_hhmmss(x["dur"]) if x["dur"] else "durasi ?"
            c1.markdown(f"**{x['name']}**  \n<span class='mono'>{dur} · {_fmt_size(x['size'])}</span>",
                        unsafe_allow_html=True)
            if ws.refs:
                cur = x["ref"] if x["ref"] in opts else None
                pick = c2.selectbox("Transkrip acuan", opts, index=opts.index(cur),
                                    format_func=lambda v: "Tanpa acuan" if v is None else names[v],
                                    key=f"refsel_{x['sid']}_{cur}_{len(opts)}",
                                    label_visibility="collapsed")
                if pick != cur:
                    ws.set_ref(x["sid"], pick)
                    st.rerun()
                cands = ws.match_candidates(x["name"])
                if cur and not x["ref_manual"]:
                    c2.caption("Dipasangkan otomatis dari nama berkas.")
                elif cur:
                    c2.caption("Dipilih manual.")
                elif len(cands) > 1:
                    c2.caption("Lebih dari satu acuan cocok dengan nama ini. Pilih manual.")
                else:
                    c2.caption("Tidak ada acuan dengan nama yang cocok. Pilih manual bila ada.")
            if c3.button("", key=f"rm_{x['sid']}", icon=":material/close:", help="Hapus dari daftar"):
                ws.remove_audio(x["sid"])
                st.rerun()


def _reference_box(ws) -> None:
    ss = st.session_state
    with st.expander("Evaluasi akurasi (opsional)", expanded=bool(ws.refs)):
        st.caption("Unggah transkrip acuan yang sudah dikoreksi manual untuk menghitung WER. Beberapa acuan "
                   "boleh diunggah sekaligus. Acuan dipasangkan otomatis bila nama berkasnya memuat ID yang "
                   "sama dengan audio (misalnya K1.m4a dengan K1_ground_truth.json). Bila nama berbeda, pilih "
                   "pasangannya secara manual. Aplikasi hanya mencocokkan nama, bukan isi, jadi periksa "
                   "kembali pasangan sebelum memulai.")
        files = st.file_uploader("Transkrip acuan (.json, .txt, .srt)", type=["json", "txt", "srt"],
                                 accept_multiple_files=True, key=f"ref_{ss.ref_key}")
        if files:
            ss.flash = [m for m in (ws.add_ref(f.name, bytes(f.getbuffer())) for f in files) if m]
            ss.ref_key += 1
            st.rerun()
        for r in list(ws.refs):
            c1, c2 = st.columns([5, 0.6], vertical_alignment="center")
            c1.markdown(f"<span class='mono'>{r['name']} · {r['words']} kata · ID {r['key']}</span>",
                        unsafe_allow_html=True)
            if c2.button("", key=f"rmref_{r['sid']}", icon=":material/close:", help="Hapus acuan"):
                ws.remove_ref(r["sid"])
                st.rerun()


STATE_LABEL = {"menunggu": "Menunggu", "memproses": "Memproses", "selesai": "Selesai",
               "gagal": "Gagal", "dibatalkan": "Dihentikan"}


def job_panel() -> None:
    """Status proses latar belakang. Dipanggil di halaman Transkripsi dan Riwayat sesi."""
    ws = W()
    if ws.job is None:
        return
    if ws.busy:
        _job_live()
    else:
        _job_rows(ws.job, live=False)


@st.fragment(run_every=1.0)
def _job_live() -> None:
    ws, ss = W(), st.session_state
    if ss.seen_ver != ws.version:      # ada hasil baru atau proses selesai -> muat ulang halaman
        ss.seen_ver = ws.version
        st.rerun(scope="app")
    _job_rows(ws.job, live=True)


def _job_rows(job, live: bool) -> None:
    ws = W()
    with st.container(border=True):
        st.markdown(theme.section_head("03", "Memproses" if live else "Proses terakhir"),
                    unsafe_allow_html=True)
        elapsed = (job["finished"] or time.time()) - job["started"]
        st.caption(f"Model {job['model']} · kosakata dialek {'aktif' if job['use_prompt'] else 'mati'} · "
                   f"reduksi noise {'aktif' if job['use_denoise'] else 'mati'} · "
                   f"berjalan {core.format_hhmmss(elapsed)}"
                   + (f" · {job['msg']}" if job["msg"] else ""))
        for row in job["rows"]:
            text = f"{row['name']} · {STATE_LABEL.get(row['state'], row['state'])}"
            if row["msg"] and row["state"] in ("memproses", "gagal"):
                text += f" · {row['msg']}"
            st.progress(row["frac"] if row["state"] != "menunggu" else 0.0, text=text)
        if live:
            st.caption("Proses berjalan di latar belakang. Anda boleh berpindah halaman atau memuat ulang; "
                       "proses berhenti hanya bila aplikasi (jendela run.bat) ditutup.")
            if st.button("Hentikan proses", icon=":material/stop:", disabled=job["cancel"]):
                ws.cancel()
        elif st.button("Tutup ringkasan proses", icon=":material/close:"):
            ws.dismiss_job()
            st.rerun()


def _render_results_area():
    ws = W()
    results = list(ws.results)
    rids = [r.rid for r in results]
    if ws.selected not in rids:
        ws.selected = rids[0]
    st.markdown(theme.results_title(len(rids)), unsafe_allow_html=True)
    a, b, _ = st.columns([1, 1, 2])
    a.download_button("Unduh semua (.zip)", lambda _ws=ws: zip_all(_ws), file_name="transkrip.zip", width="stretch",
                      icon=":material/download:")
    if b.button("Lihat riwayat sesi", width="stretch"):
        st.switch_page(PAGES["riwayat"])
    if len(rids) > 1:
        pick = st.segmented_control("Berkas", rids, format_func=label_of, default=ws.selected,
                                    key=f"pick_{ws.selected}", label_visibility="collapsed")
        if pick and pick != ws.selected:
            ws.selected = pick
            st.rerun()
    render_result(_result(ws.selected))
    st.caption("Hasil tersimpan selama aplikasi menyala, termasuk saat berpindah halaman atau memuat ulang. "
               "Unduh hasil sebelum menutup aplikasi (jendela run.bat).")


def _evaluation(res) -> dict:
    m = dict(res.wer or {})
    m.update({"berkas": res.display_name, "acuan": res.ref_name, "model": res.model,
              "kosakata_dialek": res.used_prompt, "reduksi_noise": res.used_denoise,
              "peringatan_acuan": res.ref_warning})
    return m


def files_for(res, ws=None):
    ws = ws or W()
    segs = corrected_segments(res, ws)
    stem = res.file_id or "transkrip"
    meta_lines = [f"Berkas: {res.display_name}",
                  f"Model: {res.model} · Kosakata dialek: {'aktif' if res.used_prompt else 'nonaktif'}",
                  f"Durasi audio: {core.format_hhmmss(res.duration_sec) or '?'}"]
    if ws.edits.get(res.rid):
        meta_lines.append(f"Dikoreksi manual: {len(ws.edits[res.rid])} segmen")
    out = {
        f"{stem}.docx": ex.build_docx(segs, title=f"Transkrip {stem}", meta_lines=meta_lines,
                                      low_conf_ids=res.low_conf_ids),
        f"{stem}.txt": ex.build_plain_text(segs),
        f"{stem}.srt": ex.build_srt(segs),
        f"{stem}.json": ex.build_ground_truth_json(segs),
    }
    if res.wer:
        out[f"{stem}_evaluasi.json"] = json.dumps(_evaluation(res), ensure_ascii=False, indent=2).encode("utf-8")
    return out


def _folder_name(res, ws=None) -> str:
    t = (ws or W()).meta.get(res.rid, {}).get("time", "").replace(".", "")
    return f"{res.file_id}_{res.model}{'_dialek' if res.used_prompt else ''}{'_noise' if res.used_denoise else ''}_{t}"


def zip_all(ws=None):
    """Dibuat saat tombol diklik (bukan setiap halaman dimuat ulang), supaya
    pembuatan .docx untuk semua hasil tidak membebani CPU selama transkripsi."""
    ws = ws or W()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for r in list(ws.results):
            if r.error:
                continue
            folder = _folder_name(r, ws)
            for fn, data in files_for(r, ws).items():
                z.writestr(f"{folder}/{fn}", data)
            if r.rid in ws.audio_clean:
                z.writestr(f"{folder}/{r.file_id}_bersih.wav", ws.audio_clean[r.rid])
        rows = runlog.csv_bytes()
        if rows:
            z.writestr("riwayat_proses.csv", rows)
    return buf.getvalue()


@st.cache_resource(show_spinner=False)
def _nllb():
    return translate.load()


def render_result(res):
    ss, ws = st.session_state, W()
    if res is None:
        return
    if res.error:
        st.error(f"{res.display_name}: {res.error}")
        return
    rid = res.rid
    ws.edits.setdefault(rid, {})
    ws.trans.setdefault(rid, {})
    segs_now = corrected_segments(res)
    text_now = " ".join(s["text"] for s in segs_now)
    terms = dialect.summary(text_now)
    ins = insights.compute(res.segments, res.duration_sec)
    st.markdown(theme.stats([
        ("Durasi", core.format_hhmmss(res.duration_sec) or "?"),
        ("Segmen", res.n_segments),
        ("Jumlah kata", f"{len(text_now.split()):,}".replace(",", ".")),
        ("Istilah dialek", sum(t["count"] for t in terms)),
        ("Perlu ditinjau", f"{res.n_low_conf} segmen"),
    ]), unsafe_allow_html=True)

    t1, t2 = st.tabs(["Transkrip", "Wawasan"])
    with t1:
        if res.wer:
            c = st.columns(5)
            c[0].metric("WER", f"{res.wer['wer']:.1f}%".replace(".", ","))
            c[1].metric("CER", f"{res.wer['cer']:.1f}%".replace(".", ","))
            c[2].metric("Substitusi", res.wer["substitutions"])
            c[3].metric("Terhapus", res.wer["deletions"])
            c[4].metric("Tersisip", res.wer["insertions"])
            dr = res.wer.get("dialect_recall")
            st.caption(f"Acuan: {res.ref_name or '?'} · {res.wer['ref_word_count']} kata acuan, "
                       f"{res.wer['hyp_word_count']} kata hasil"
                       + (f" · dialect recall {dr:.1f}% ({res.wer['dialect_recalled']} dari "
                          f"{res.wer['dialect_total']} kata dialek)".replace(".", ",", 1) if dr is not None else ""))
            if res.ref_warning:
                st.warning(res.ref_warning)
        left, right = st.columns([1.9, 1], gap="large")
        with left:
            src = "orig"
            if rid in ws.audio_clean:
                choice = st.segmented_control("Audio", ["Asli", "Bersih"], default="Asli",
                                              key=f"src_{rid}", label_visibility="collapsed")
                src = "clean" if choice == "Bersih" else "orig"
            audio, mime = ws.audio.get(rid, (None, "audio/wav"))
            if src == "clean":
                audio, mime = ws.audio_clean[rid], "audio/wav"
            akey = f"{rid}:{src}"
            warn = res.denoise_note or ""
            if audio and len(audio) > cfg.PLAYER_MAX_MB * 1024 * 1024:
                warn = (f"Audio lebih dari {cfg.PLAYER_MAX_MB} MB, jadi pemutar terintegrasi tidak dipakai. "
                        "Gunakan pemutar di bawah.")
                st.audio(audio, format=mime)
                audio = None
            out = editor.render(rid, res.segments, res.low_conf_ids, res.duration_sec or 0,
                                audio, mime, send_audio=akey not in ss.sent,
                                edits=ws.edits[rid], translations=ws.trans[rid], version=1,
                                src=src, warn=warn)
            if audio:
                ss.sent.add(akey)
            # --- terima data dari komponen ---
            new_edits = getattr(out, "edits", None)
            if isinstance(new_edits, dict):
                parsed = {int(k): v for k, v in new_edits.items()}
                if parsed != ws.edits[rid]:
                    ws.edits[rid] = parsed
            need = getattr(out, "need_audio", None)
            if need:
                ss.sent.discard(str(need).split("|")[0])
                st.rerun()
            req = getattr(out, "translate", None)
            if req:
                idx = int(str(req).split("|")[0])
                if idx not in ws.trans[rid]:
                    if not translate.available():
                        st.warning(translate.INSTALL_HINT)
                    else:
                        with st.spinner(translate.status_text()):
                            try:
                                text = segs_now[idx]["text"]
                                ws.trans[rid][idx] = translate.translate(_nllb(), text, dialect.dominant_lang(text))
                            except Exception as e:
                                st.error(f"Terjemahan gagal: {e}")
                        st.rerun()
        with right:
            with st.container(border=True):
                st.markdown("**Kamus dialek**")
                st.markdown(theme.glossary(terms, limit=8), unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown("**Unduh berkas ini**")
                if ws.edits[rid]:
                    st.caption(f"Berkas berisi hasil koreksi ({len(ws.edits[rid])} segmen diubah).")
                labels = {".docx": "Dokumen Word", ".txt": "Teks polos", ".srt": "Subtitle",
                          ".json": "Data ground truth"}
                for fn, data in files_for(res).items():
                    st.download_button(f"{labels[Path(fn).suffix]} ({Path(fn).suffix})", data,
                                       file_name=fn, width="stretch", key=f"dl_{rid}_{fn}")
                if rid in ws.audio_clean:
                    st.download_button("Audio bersih (.wav)", ws.audio_clean[rid],
                                       file_name=f"{res.file_id}_bersih.wav", mime="audio/wav",
                                       width="stretch", key=f"dl_{rid}_clean")

    with t2:
        a, b = st.columns([1.5, 1], gap="large")
        with a:
            with st.container(border=True):
                st.markdown("**Awan kata**")
                png = wcloud.generate_png(text_now)
                if png:
                    st.image(png, width="stretch")
                    st.download_button("Unduh PNG", png, file_name=f"{res.file_id}_awan_kata.png",
                                       key=f"wc_{rid}")
                else:
                    st.caption("Belum cukup kata untuk membuat awan kata.")
        with b:
            with st.container(border=True):
                st.markdown("**Kata paling sering**")
                st.markdown(theme.bars(list(wcloud.word_frequencies(text_now, top_n=8).items())),
                            unsafe_allow_html=True)
        if ins:
            c = st.columns(4)
            c[0].metric("Tempo rata-rata", f"{ins['wpm_avg']:.0f} kata/menit")
            c[1].metric("Porsi bicara", f"{ins['speech_ratio']}%")
            c[2].metric(f"Jeda > {cfg.LONG_PAUSE_SEC:.0f} detik", len(ins["pauses"]))
            lp = ins["longest_pause"]
            c[3].metric("Jeda terpanjang", f"{lp['len']:.0f} detik" if lp else "–")
            a, b = st.columns([1.5, 1], gap="large")
            with a:
                with st.container(border=True):
                    st.markdown("**Tempo bicara per menit**")
                    st.markdown(theme.tempo_svg(ins["per_min"]), unsafe_allow_html=True)
                    st.markdown("**Sebaran jeda panjang**")
                    st.markdown(theme.pause_timeline(ins["pauses"], ins["duration"]), unsafe_allow_html=True)
            with b:
                with st.container(border=True):
                    langs = Counter()
                    for t in terms:
                        for lg in t["lang"].split("/"):
                            langs[lg] += t["count"]
                    st.markdown("**Istilah dialek** " + " · ".join(
                        f'<span class="mono">{k} {v}</span>' for k, v in langs.items()),
                        unsafe_allow_html=True)
                    st.markdown(theme.glossary(terms), unsafe_allow_html=True)


# ===========================================================================
# Halaman 2 — Riwayat sesi
# ===========================================================================
def page_riwayat() -> None:
    ss, ws = st.session_state, W()
    ss.seen_ver = ws.version
    st.markdown(theme.page_title("Riwayat", "sesi."), unsafe_allow_html=True)
    st.caption("Daftar berkas yang diproses selama aplikasi menyala. Riwayat tetap ada saat berpindah halaman "
               "atau memuat ulang, dan hilang saat aplikasi (jendela run.bat) ditutup, karena rekaman tidak "
               "disimpan permanen.")
    job_panel()
    results = list(ws.results)
    if not results:
        with st.container(border=True):
            st.markdown("**Belum ada berkas yang diproses.**")
            st.caption("Mulai dari halaman Transkripsi.")
            if st.button("Ke halaman Transkripsi", type="primary", icon=":material/arrow_forward:",
                         icon_position="right"):
                st.switch_page(PAGES["transkripsi"])
        _process_log_card()
        return
    for res in results:
        m = ws.meta.get(res.rid, {})
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 3, 1.4], vertical_alignment="center")
            c1.markdown(f"**{res.display_name}**  \n<span class='mono'>Diproses pukul {m.get('time', '?')}</span>",
                        unsafe_allow_html=True)
            if res.error:
                c2.markdown(f"<span class='review'>Gagal</span> <span class='mono'>{res.error}</span>",
                            unsafe_allow_html=True)
            else:
                n_ed = len(ws.edits.get(res.rid, {}))
                wer = f" · WER {res.wer['wer']:.1f}%".replace(".", ",") if res.wer else ""
                c2.markdown(
                    f"<span class='mono'>{res.model} · {core.format_hhmmss(res.duration_sec) or '?'} · "
                    f"{res.n_segments} segmen · {n_ed} dikoreksi{wer}"
                    f"{' · audio bersih' if res.rid in ws.audio_clean else ''}</span>",
                    unsafe_allow_html=True)
                if c3.button("Buka", key=f"open_{res.rid}", width="stretch", icon=":material/open_in_new:"):
                    ws.selected = res.rid
                    st.switch_page(PAGES["transkripsi"])
    a, b, _ = st.columns([1, 1, 2])
    a.download_button("Unduh semua (.zip)", lambda _ws=ws: zip_all(_ws), file_name="transkrip.zip", width="stretch",
                      icon=":material/download:")
    if b.button("Hapus riwayat sesi", width="stretch", disabled=ws.busy,
                help="Tidak bisa dihapus selama proses berjalan." if ws.busy else None):
        ws.clear_results()
        ss.sent = set()
        st.rerun()
    _process_log_card()


def _process_log_card() -> None:
    """Catatan waktu proses di perangkat ini (tetap ada walau sesi berakhir)."""
    rows = runlog.read_all()
    with st.container(border=True):
        st.markdown("**Catatan waktu proses di perangkat ini**")
        st.caption("Tersimpan di folder data_lokal dan dipakai untuk estimasi waktu serta dokumentasi "
                   "pengujian. Berisi ID berkas, nama acuan, dan angka (waktu, WER), tanpa isi transkrip.")
        if not rows:
            st.caption("Belum ada catatan. Catatan bertambah setiap kali satu berkas selesai diproses.")
            return
        st.dataframe(pd.DataFrame(rows[::-1]), hide_index=True, width="stretch")
        st.download_button("Unduh catatan (.csv)", runlog.csv_bytes(),
                           file_name="riwayat_proses.csv", mime="text/csv",
                           icon=":material/download:")


# ===========================================================================
# Halaman 3 — Panduan
# ===========================================================================
def page_panduan() -> None:
    st.markdown(theme.page_title("Panduan", "penggunaan."), unsafe_allow_html=True)
    sections = [
        ("Memulai transkripsi",
         "1. Buka halaman **Transkripsi**, lalu unggah hingga 3 berkas audio atau tempel tautan YouTube. "
         "Berkas masuk ke daftar **Siap diproses**.\n"
         "2. Pilih model. *small* paling cepat, *large-v3* paling akurat tetapi lebih lambat.\n"
         "3. Klik **Mulai transkripsi**. Berkas diproses berurutan di latar belakang, jadi Anda boleh "
         "berpindah halaman atau memuat ulang tanpa menghentikan proses."),
        ("Evaluasi akurasi",
         "- Buka **Evaluasi akurasi**, lalu unggah satu atau beberapa transkrip acuan.\n"
         "- Acuan dipasangkan otomatis bila namanya memuat ID audio yang sama, misalnya `K1.m4a` dengan "
         "`K1_ground_truth.json`. Bila nama berbeda, pilih pasangannya di daftar **Siap diproses**.\n"
         "- Aplikasi hanya mencocokkan nama berkas, bukan isinya. Bila WER sangat tinggi, aplikasi "
         "memberi peringatan agar pasangan acuan diperiksa kembali.\n"
         "- WER, CER, dan dialect recall tercatat di **Catatan waktu proses** pada halaman Riwayat sesi."),
        ("Mendengarkan dan mengoreksi",
         "- Mode **Baca**: klik kalimat untuk memutar audio dari titik itu. Kata bergaris bawah titik-titik "
         "adalah istilah Jawa atau Sunda; arahkan kursor untuk melihat artinya.\n"
         "- Mode **Koreksi**: tombol putar di kiri tiap kotak hanya memutar potongan tersebut. Aktifkan "
         "**Ulangi segmen** agar potongan diputar berulang selama Anda mengetik.\n"
         "- Pintasan: `Tab` pindah ke segmen berikutnya, `Ctrl + Spasi` memutar ulang segmen yang sedang diedit.\n"
         "- Label kuning **Perlu ditinjau** menandai kalimat yang model kurang yakin.\n"
         "- Semua berkas unduhan otomatis memakai teks hasil koreksi."),
        ("Pengaturan",
         "- **Model**: medium dipakai secara bawaan karena seimbang untuk laptop tanpa GPU. "
         "large-v3 paling akurat pada pengujian, tetapi prosesnya jauh lebih lama.\n"
         "- **Kosakata dialek**: memberi petunjuk kosakata Jawa dan Sunda kepada model. Secara bawaan aktif "
         "untuk large-v3 dan mati untuk small dan medium, karena pada pengujian 32 berkas petunjuk ini "
         "hanya membantu large-v3. Pengaturan tetap bisa diubah.\n"
         "- **Reduksi noise**: gunakan hanya untuk rekaman bising. Audio bersih bisa diputar dan diunduh "
         "setelah proses selesai."),
        ("Format unduhan",
         "- **.docx** untuk dibaca dan diedit di Word; segmen yang perlu ditinjau ditandai [?].\n"
         "- **.txt** teks dengan cap waktu, **.srt** subtitle.\n"
         "- **.json** berformat ground truth, siap dipakai sebagai data riset."),
        ("Batasan",
         f"- Maksimal {cfg.MAX_FILES_PER_BATCH} berkas per proses dan {cfg.MAX_DURATION_SEC // 60} menit per berkas.\n"
         "- Hasil transkripsi dan terjemahan dibuat oleh mesin dan tetap perlu diperiksa manusia.\n"
         "- Hasil disimpan di memori selama aplikasi menyala dan hilang saat aplikasi ditutup; unduh "
         "hasil sebelum menutup jendela run.bat.\n"
         "- Aplikasi dirancang untuk satu pengguna di satu komputer; semua tab browser melihat riwayat yang sama.\n"
         "- Pasangan transkrip acuan ditentukan dari nama berkas; aplikasi tidak bisa memastikan isi acuan sesuai.\n"
         "- Estimasi waktu dihitung dari catatan proses sebelumnya di perangkat ini, jadi tetap perkiraan."),
        ("Sumber data dan model",
         "- Transkripsi: model Whisper (OpenAI) melalui faster-whisper.\n"
         "- Kamus dialek: leksikon bilingual NusaX (IndoNLP, CC BY-SA 4.0) ditambah glosarium manual.\n"
         "- Terjemahan kalimat: NLLB-200 distilled 600M (Meta, CC BY-NC 4.0), berjalan lokal tanpa mengirim data ke pihak lain."),
    ]
    for title, body in sections:
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.markdown(body)
