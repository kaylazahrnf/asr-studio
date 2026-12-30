@echo off
setlocal
REM ============================================================
REM  ASR Studio - instalasi (Windows). Cukup dijalankan sekali.
REM  Membuat virtual environment .venv lalu memasang dependensi.
REM ============================================================
cd /d "%~dp0"

REM --- cari Python: utamakan 3.10 (versi yang diuji) ---
set "PY="
py -3.10 --version >nul 2>&1 && set "PY=py -3.10"
if not defined PY (
    python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [GAGAL] Python 3.10 tidak ditemukan.
    echo Unduh dari https://www.python.org/downloads/release/python-31011/
    echo lalu centang "Add python.exe to PATH" saat memasang.
    pause
    exit /b 1
)
echo Memakai Python:
%PY% --version

REM --- FFmpeg dibutuhkan untuk MP3, M4A, YouTube, dan reduksi noise ---
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo [PERINGATAN] FFmpeg belum terpasang. Pasang dengan perintah berikut,
    echo lalu buka ulang jendela ini:
    echo     winget install Gyan.FFmpeg
    echo Instalasi tetap dilanjutkan.
)

if not exist .venv\Scripts\python.exe (
    echo Membuat virtual environment .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto :gagal
)

echo Memasang dependensi. Unduhan cukup besar, mohon tunggu ...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :gagal

echo.
echo [SELESAI] Instalasi berhasil. Jalankan aplikasi dengan run.bat
pause
exit /b 0

:gagal
echo.
echo [GAGAL] Instalasi tidak selesai. Periksa pesan di atas dan koneksi internet,
echo lalu jalankan setup.bat lagi.
pause
exit /b 1
