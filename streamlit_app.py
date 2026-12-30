"""
streamlit_app.py — ASR Studio (titik masuk aplikasi).

Hanya mengurus kerangka: konfigurasi halaman, tema, logo, dan navigasi atas
(Transkripsi · Riwayat sesi · Panduan). Isi setiap halaman ada di app/views.py;
logika transkripsi tetap di asr_core.py dan app/pipeline.py.

Jalankan: run.bat (Windows) atau run.sh (Linux/macOS).
Membutuhkan Streamlit 1.64 (navigasi atas & komponen dua arah v2).
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from app import config as cfg
from app import theme, views

st.set_page_config(page_title=cfg.APP_NAME, layout="wide", initial_sidebar_state="collapsed")
st.markdown(theme.inject_css(), unsafe_allow_html=True)
st.logo(str(Path(__file__).parent / "app" / "logo.svg"), size="large")
views.init_state()

pages = {
    "transkripsi": st.Page(views.page_transkripsi, title="Transkripsi", url_path="transkripsi", default=True),
    "riwayat": st.Page(views.page_riwayat, title="Riwayat sesi", url_path="riwayat"),
    "panduan": st.Page(views.page_panduan, title="Panduan", url_path="panduan"),
}
views.PAGES.update(pages)

# Peringatan bila tema dari .streamlit/config.toml tidak terbaca.
if str(st.get_option("theme.primaryColor") or "").lower() != cfg.COLOR_PRIMARY.lower():
    st.warning("Tema belum terbaca. Jalankan aplikasi lewat run.bat (Windows) atau run.sh, "
               "atau pastikan folder .streamlit berada di folder yang sama dengan streamlit_app.py.")

st.navigation(list(pages.values()), position="top").run()
