# Benchmark

Mengukur akurasi model Whisper terhadap transkrip acuan yang dikoreksi manual.

## Hasil

32 rekaman, `openai-whisper`, Google Colab GPU T4, 24 Juli 2026.

| Model | Kosakata dialek | WER mikro | WER makro | CER makro | Dialect recall | RTF |
|---|---|---:|---:|---:|---:|---:|
| `large-v3` | ya | **35,42** | 42,00 | 27,67 | 71,97 | 0,205 |
| `large-v3` | tidak | 35,76 | 42,22 | 27,99 | 68,40 | 0,185 |
| `medium` | tidak | 37,79 | 44,46 | 29,21 | 76,47 | 0,153 |
| `medium` | ya | 43,21 | 50,55 | 34,69 | 75,53 | 0,167 |
| `small` | tidak | 45,83 | 51,05 | 29,61 | 72,42 | 0,088 |
| `small` | ya | 48,00 | 55,31 | 35,27 | 71,29 | 0,095 |

Semua nilai dalam persen, kecuali RTF.

- **Kosakata dialek merugikan `medium`** (WER naik 5,42 poin, p < 0,001). Pada `large-v3`
  dan `small`, pengaruhnya tidak signifikan.
- [`results/benchmark_report.md`](results/benchmark_report.md): hasil per berkas, uji
  signifikansi, dan kata yang sering salah
- [`results/benchmark_summary.csv`](results/benchmark_summary.csv): tabel di atas dalam CSV

Data mentah dan transkrip hasil model tidak disertakan karena memuat isi wawancara.

## Menjalankan ulang

### 1. Siapkan data

Data tidak ada di repositori ini; minta akses kepada HUMIC. Susunannya:

```
asr-studio-data/
├── audio/            K1.wav, K2.wav, ...
├── ground_truth/     K1_ground_truth.json, ...
└── metadata.csv
```

Audio dan acuan dipasangkan dari ID di namanya. Berkas tanpa pasangan dilaporkan, bukan
diam-diam dilewati.

### 2. Jalankan di Google Colab

Pilih **Runtime → Change runtime type → T4 GPU**. Unggah folder `asr-studio` dan
`asr-studio-data` ke Google Drive, lalu jalankan:

```python
from google.colab import drive
drive.mount('/content/drive')
%cd /content/drive/MyDrive/asr-studio
!pip install -q -r benchmark/requirements.txt
```

Periksa pasangan berkas tanpa menjalankan model:

```python
DATA = "/content/drive/MyDrive/asr-studio-data"
!python benchmark/run_benchmark.py --audio-dir {DATA}/audio --gt-dir {DATA}/ground_truth \
    --metadata {DATA}/metadata.csv --dry-run
```

Jalankan benchmark penuh:

```python
!python benchmark/run_benchmark.py --audio-dir {DATA}/audio --gt-dir {DATA}/ground_truth \
    --metadata {DATA}/metadata.csv --models small medium large-v3 --prompt-mode both \
    --out-dir {DATA}/benchmark_output
```

Bila Colab terputus, jalankan perintah yang sama. Hasil yang sudah selesai dibaca dari
cache. Untuk percobaan singkat, tambahkan `--models small --limit 2`.

### Metadata

Buat templatnya dengan `--init-metadata metadata.csv`, lalu isi:

| Kolom | Isi |
|---|---|
| `file_id`, `duration` | Terisi otomatis |
| `gender` | `M` atau `F` |
| `clarity` | `A` tidak jelas, `B` sebagian jelas, `C` jelas |
| `gt_status` | `final` bila sudah dikoreksi, `draft` bila belum. Hanya `final` yang masuk kesimpulan |
| `note` | Catatan kondisi rekaman |

## Opsi penting

| Opsi | Kegunaan |
|---|---|
| `--backend faster-whisper` | Memakai backend yang sama dengan aplikasi |
| `--include K1 K2`, `--exclude K4` | Memilih berkas |
| `--numbers-to-words`, `--remove-fillers` | Mengubah normalisasi sebelum WER dihitung |
| `--no-resume` | Mengabaikan cache |

Daftar lengkap: `python benchmark/run_benchmark.py --help`

## Membaca metrik

- **WER mikro:** total kesalahan dibagi total kata, sehingga rekaman panjang berbobot lebih
  besar. **WER makro:** rata-rata WER antar berkas. Nilai bisa melebihi 100% bila model
  banyak menambahkan kata.
- **Dialect recall:** persentase kata Jawa, Sunda, dan kata khas konteks yang tertangkap.
- **RTF:** waktu proses dibagi durasi audio. Di bawah 1 berarti lebih cepat dari durasinya.
