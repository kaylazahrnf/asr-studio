# Arsitektur

Dokumen ini untuk pengembang yang akan melanjutkan proyek.

## Gambaran umum

Aplikasi dan benchmark memakai satu berkas logika yang sama, `asr_core.py`. Karena itu,
aturan normalisasi dan perhitungan WER di keduanya selalu sama.

```mermaid
flowchart LR
    U[Pengguna] --> V[app/views.py]
    V --> S[app/store.py<br/>antrean dan data sesi]
    S --> P[app/pipeline.py]
    P --> C[asr_core.py]
    B[benchmark/run_benchmark.py] --> C
    C --> FW[faster-whisper<br/>aplikasi]
    C --> OW[openai-whisper<br/>benchmark]
    V --> E[app/exporters.py]
```

## Modul

| Berkas | Tanggung jawab |
|---|---|
| `streamlit_app.py` | Titik masuk: tema, logo, navigasi |
| `asr_core.py` | Prompt, parameter decoding, normalisasi, metrik, backend ASR |
| `app/config.py` | Batas unggahan, model bawaan, ambang, warna |
| `app/views.py` | Halaman Transkripsi, Riwayat sesi, dan Panduan |
| `app/store.py` | Data sesi di memori dan proses latar belakang |
| `app/pipeline.py` | Validasi, reduksi noise, transkripsi, penandaan segmen, WER |
| `app/editor.py` | Komponen transkrip interaktif dan koreksi |
| `app/dialect.py` | Pencarian kata di kamus dialek |
| `app/translate.py` | Terjemahan NLLB-200 |
| `app/insights.py`, `app/wordcloud_util.py` | Isi tab Wawasan |
| `app/exporters.py` | Ekspor `.txt`, `.srt`, `.docx`, `.json` |
| `app/runlog.py` | Catatan waktu proses dan estimasi |
| `app/youtube.py` | Unduh audio YouTube |
| `app/theme.py` | CSS dan komponen HTML |

## Alur satu berkas

1. Periksa durasi berkas.
2. Kurangi noise bila diaktifkan. Bila gagal, audio asli yang dipakai.
3. Transkripsi per segmen dengan faster-whisper (`int8` di CPU, `float16` di GPU).
4. Tandai segmen "Perlu ditinjau" bila `avg_logprob < -1,0`, `no_speech_prob > 0,6`,
   atau ada frasa tiga kata yang berulang minimal tiga kali.
5. Hitung WER, CER, dan dialect recall bila ada transkrip acuan.

## Keputusan desain

- **Diproses secara lokal.** Rekaman wawancara bersifat sensitif, sehingga tidak dikirim
  ke layanan lain.
- **Data hanya di memori.** Transkrip hilang saat aplikasi ditutup. Audio sementara berada
  di folder temp sistem. Yang disimpan permanen hanya `data_lokal/riwayat_proses.csv`,
  berisi nama berkas dan angka.
- **Satu ruang kerja bersama.** `store.get()` memakai `st.cache_resource`, sehingga semua
  tab melihat data yang sama.
- **Transkripsi di thread terpisah.** Streamlit menjalankan ulang skrip pada setiap klik;
  thread membuat proses tidak ikut terhenti.
- **Tanpa `condition_on_previous_text`.** Mencegah halusinasi menular antarsegmen.

## Format transkrip acuan

```json
[
  {
    "segment_id": 1,
    "speaker": "unassigned",
    "start": 0.0,
    "end": 4.5,
    "text": "iya nggih, kulo mboten ...",
    "metadata": {"language_accent": "unassigned", "emotion": "", "safety_label": ""}
  }
]
```

Berkas `.txt`, `.srt`, dan `.vtt` juga diterima benchmark. Ekspor `.json` dari aplikasi
memakai format ini, sehingga hasil koreksi bisa langsung menjadi transkrip acuan baru.

## Bila akan dipasang di server

Versi ini belum siap dipakai banyak orang. Yang perlu ditambahkan lebih dulu:

1. Pemisahan data per pengguna. Ganti `st.cache_resource` di `store.get()`; tanpa ini,
   transkrip seseorang terlihat oleh semua pengunjung.
2. Login dan HTTPS.
3. Antrean proses dan sebaiknya GPU, terutama untuk `large-v3`.

## Pengembangan lanjutan

- Kalibrasi ambang "Perlu ditinjau" per model. Pada pengujian, label ini menandai 58%
  segmen `medium`, tetapi hanya 24% segmen `large-v3`.
- Terjemahan yang lebih tepat untuk ucapan lisan Jawa dan Sunda.
- Fine-tuning Whisper bila data berlabel sudah lebih banyak.
