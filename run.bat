@echo off
REM ============================================================
REM  ASR Studio - jalankan aplikasi (Windows)
REM  Jalankan setup.bat lebih dulu, cukup sekali.
REM  Tema dan batas unggah diatur di .streamlit\config.toml.
REM ============================================================
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Aplikasi belum terpasang. Jalankan setup.bat terlebih dahulu.
    pause
    exit /b 1
)
echo ASR Studio berjalan di http://localhost:8501
echo Jangan tutup jendela ini selama aplikasi dipakai. Berhenti: Ctrl + C.
.venv\Scripts\python.exe -m streamlit run streamlit_app.py
pause
