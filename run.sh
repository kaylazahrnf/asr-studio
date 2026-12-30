#!/usr/bin/env bash
# ASR Studio - jalankan aplikasi (Linux/macOS). Lihat README untuk instalasi.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "Virtual environment belum ada. Jalankan:"
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
fi
.venv/bin/python -m streamlit run streamlit_app.py
