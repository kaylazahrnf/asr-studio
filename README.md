# ASR Studio

Aplikasi web lokal untuk mentranskripsi rekaman wawancara berbahasa Indonesia yang
bercampur bahasa Jawa dan Sunda. Rekaman diproses di komputer sendiri dan tidak dikirim
ke layanan pihak ketiga.

Dikembangkan dalam Kerja Praktik di Human Centric Engineering Research Center (HUMIC),
Universitas Telkom.

![Tampilan hasil transkripsi](docs/images/transcript.png)

## Fitur

- Transkripsi hingga 3 berkas audio sekaligus, atau dari tautan YouTube
- Pilihan model Whisper: `small`, `medium` (bawaan), dan `large-v3`
- Transkrip tersinkron dengan audio: klik kalimat untuk memutar bagian itu
- Mode koreksi per kalimat, dengan label "Perlu ditinjau" untuk bagian yang meragukan
- Kamus dialek Jawa/Sunda dan terjemahan kalimat ke Bahasa Indonesia
- Hitung WER, CER, dan dialect recall bila tersedia transkrip acuan
- Unduh hasil sebagai Word, teks, subtitle, atau JSON

## Instalasi (Windows)

### 1. Siapkan prasyarat

| Kebutuhan | Keterangan |
|---|---|
| [Python 3.10](https://www.python.org/downloads/release/python-31011/) | Centang **Add python.exe to PATH** saat memasang |
| FFmpeg | Buka Terminal, jalankan `winget install Gyan.FFmpeg` |
| RAM 8 GB | Spesifikasi minimum yang sudah diuji |
| Ruang disk ±10 GB | Untuk pustaka dan semua model |
| Internet | Hanya untuk instalasi, unduhan model pertama, dan fitur YouTube |

### 2. Unduh kode

Klik **Code → Download ZIP** di halaman ini, lalu ekstrak. Pengguna Git bisa memakai
`git clone`.

### 3. Pasang dan jalankan

1. Klik dua kali **`setup.bat`**. Cukup sekali; tunggu sampai muncul `[SELESAI]`.
2. Klik dua kali **`run.bat`**. Aplikasi terbuka di <http://localhost:8501>.

Untuk pemakaian berikutnya, cukup jalankan `run.bat`. Biarkan jendelanya terbuka selama
aplikasi dipakai.

> Model diunduh satu kali saat pertama dipakai: `small` ±0,5 GB, `medium` ±1,5 GB,
> `large-v3` ±3 GB, dan model terjemahan ±2,5 GB. Untuk percobaan pertama, gunakan
> `small` dengan audio 1–2 menit.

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

Cara memakai setiap fitur dan solusi masalah umum ada di
[panduan pengguna](docs/user-guide.md).

## Hasil benchmark

Diuji pada 32 rekaman wawancara (±4 jam, 25.861 kata) dengan `openai-whisper` di GPU T4.
Angka adalah WER mikro; makin kecil makin baik.

| Model | Tanpa kosakata dialek | Dengan kosakata dialek |
|---|---:|---:|
| `small` | 45,83% | 48,00% |
| `medium` | 37,79% | 43,21% |
| `large-v3` | 35,76% | **35,42%** |

`large-v3` paling akurat, tetapi lambat tanpa GPU. Karena itu aplikasi memakai `medium`
sebagai bawaan. Rincian dan cara menjalankan ulang ada di [benchmark](benchmark/README.md).

## Struktur repositori

```
asr-studio/
├── streamlit_app.py     Titik masuk aplikasi
├── asr_core.py          Logika inti, dipakai aplikasi dan benchmark
├── app/                 Halaman, pemrosesan, kamus dialek, dan ekspor
├── benchmark/           Skrip evaluasi model dan ringkasan hasilnya
├── docs/                Panduan pengguna dan penjelasan arsitektur
├── setup.bat            Instalasi (Windows)
├── run.bat / run.sh     Menjalankan aplikasi
└── requirements.txt     Dependensi Python
```

Penjelasan tiap modul: [arsitektur](docs/architecture.md).

## Data penelitian

Rekaman dan transkrip acuan **tidak disertakan** di repositori ini karena berisi wawancara
yang bersifat sensitif. Data disimpan terpisah dan hanya dibagikan kepada pihak yang
berwenang di HUMIC.

## Batasan

- Hasil transkripsi dan terjemahan dibuat oleh mesin dan tetap perlu diperiksa manusia.
- Dirancang untuk satu pengguna di satu komputer. Semua tab browser melihat riwayat yang
  sama, jadi jangan dipasang di server publik tanpa menambahkan pemisahan pengguna.
- Hasil hilang saat aplikasi ditutup; unduh lebih dulu.

## Komponen pihak ketiga

Aplikasi ini memakai Whisper, NLLB-200, dan leksikon NusaX. Model terjemahan NLLB-200
**hanya boleh dipakai untuk keperluan non-komersial**. Selengkapnya di
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
