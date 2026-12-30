
# ASR Studio

Aplikasi web lokal untuk mentranskripsi rekaman wawancara berbahasa Indonesia yang bercampur dengan bahasa Jawa dan Sunda.

## Fitur

- Transkripsi hingga 3 file audio sekaligus atau langsung dari link YouTube
- Pilihan model Whisper: `small`, `medium`, dan `large-v3`
- Transkrip yang tersinkron dengan audio, cukup klik kalimat untuk memutar bagian tersebut
- Koreksi transkrip per kalimat, dengan label "Perlu ditinjau" pada bagian yang meragukan
- Kamus dialek Jawa dan Sunda serta terjemahan kalimat ke bahasa Indonesia
- Perhitungan WER, CER, dan dialect recall jika tersedia transkrip acuan
- Unduh hasil dalam format Word, teks, subtitle, atau JSON

## Instalasi (Windows)

### 1. Siapkan kebutuhan instalasi

| Kebutuhan | Keterangan |
|---|---|
| [Python 3.10](https://www.python.org/downloads/release/python-31011/) | Centang **Add python.exe to PATH** saat instalasi |
| FFmpeg | Buka Terminal, lalu jalankan `winget install Gyan.FFmpeg` |
| RAM 8 GB | Spesifikasi minimum yang telah diuji |
| Ruang disk ±10 GB | Untuk menyimpan pustaka dan seluruh model |
| Internet | Hanya diperlukan saat instalasi, pertama kali mengunduh model, dan menggunakan fitur YouTube |

### 2. Unduh kode

Klik **Code → Download ZIP** di halaman ini, lalu ekstrak file tersebut. Jika menggunakan Git, cukup jalankan `git clone`.

### 3. Instal dan jalankan aplikasi

1. Klik dua kali **`setup.bat`**, lalu tunggu hingga muncul `[SELESAI]`. Langkah ini cukup dilakukan sekali.
2. Klik dua kali **`run.bat`**. Aplikasi akan terbuka di <http://localhost:8501>.

Untuk penggunaan selanjutnya, cukup jalankan `run.bat` dan biarkan jendela terminal tetap terbuka selama aplikasi digunakan.

> Setiap model hanya diunduh saat pertama kali digunakan: `small` ±0,5 GB, `medium` ±1,5 GB, `large-v3` ±3 GB, dan model terjemahan ±2,5 GB. Untuk mencoba aplikasi pertama kali, gunakan model `small` dengan audio berdurasi 1–2 menit.

<details>
<summary>Instalasi manual, Linux, dan macOS</summary>

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
.\run.bat
```

Linux/macOS (belum diuji):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
bash run.sh
```

</details>

Cara menggunakan setiap fitur dan mengatasi masalah umum bisa dilihat di [panduan pengguna](docs/user-guide.md).

## Hasil benchmark

Pengujian dilakukan pada 32 rekaman wawancara (±4 jam, 25.861 kata) menggunakan `openai-whisper` dengan GPU T4. Hasil ditampilkan dalam WER mikro, dengan nilai yang lebih kecil menunjukkan hasil yang lebih baik.

| Model | Tanpa kosakata dialek | Dengan kosakata dialek |
|---|---:|---:|
| `small` | 45,83% | 48,00% |
| `medium` | 37,79% | 43,21% |
| `large-v3` | 35,76% | **35,42%** |

Model `large-v3` memberikan hasil paling akurat, tetapi membutuhkan waktu lebih lama jika dijalankan tanpa GPU. Oleh karena itu, `medium` dipilih sebagai model bawaan aplikasi.

Rincian hasil pengujian dan cara menjalankan ulang pengujian tersedia di [benchmark](benchmark/README.md).

## Struktur repositori

```
asr-studio/
├── streamlit_app.py    File utama untuk menjalankan aplikasi
├── asr_core.py         Logika inti aplikasi dan benchmark
├── app/                Halaman, pemrosesan, kamus dialek, dan ekspor
├── benchmark/          Skrip evaluasi model dan ringkasan hasil
├── docs/               Panduan pengguna dan penjelasan arsitektur
├── setup.bat           Instalasi untuk Windows
├── run.bat / run.sh    Menjalankan aplikasi
└── requirements.txt    Dependensi Python
```

Penjelasan lebih lanjut mengenai setiap modul tersedia di [arsitektur](docs/architecture.md).

## Data penelitian

Rekaman dan transkrip acuan **tidak disertakan** dalam repositori ini karena memuat informasi wawancara yang bersifat sensitif. Data disimpan secara terpisah dan hanya dibagikan kepada pihak yang berwenang di HUMIC.

## Batasan

- Hasil transkripsi dan terjemahan dihasilkan secara otomatis sehingga tetap perlu diperiksa secara manual.
- Aplikasi dirancang untuk satu pengguna di satu komputer. Karena semua tab browser menggunakan riwayat yang sama, aplikasi tidak disarankan untuk dipasang di server publik tanpa sistem pemisahan pengguna.
- Hasil tidak tersimpan setelah aplikasi ditutup, jadi pastikan untuk mengunduhnya terlebih dahulu.

## Komponen pihak ketiga

Aplikasi ini menggunakan Whisper, NLLB-200, dan leksikon NusaX. Perlu diperhatikan bahwa model terjemahan NLLB-200 **hanya boleh digunakan untuk keperluan non-komersial**.

Informasi selengkapnya tersedia di [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
