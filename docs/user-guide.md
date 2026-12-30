# Panduan Pengguna

Panduan ini menganggap aplikasi sudah terpasang. Bila belum, ikuti
[instalasi di README](../README.md#instalasi-windows).

## Memulai transkripsi

![Halaman Transkripsi](images/home.png)

1. Jalankan `run.bat`. Aplikasi terbuka di <http://localhost:8501>.
2. Pada **Sumber audio**, unggah maksimal 3 berkas (masing-masing maksimal 60 menit dan
   200 MB) atau tempel tautan YouTube.
3. Pada **Pengaturan**, pilih model.
4. Klik **Mulai transkripsi**. Anda boleh berpindah halaman selama proses berjalan.

Format yang didukung: WAV, MP3, M4A, FLAC, OGG, OPUS, MP4, dan WEBM.

### Memilih model

Waktu diukur di laptop Intel Core i3-1005G1, RAM 8 GB, tanpa GPU.

| Model | Waktu untuk 10 menit audio | Cocok untuk |
|---|---|---|
| `small` | ±4 menit | Mencoba aplikasi |
| `medium` | ±10–28 menit | Pemakaian sehari-hari |
| `large-v3` | ±32 menit, bisa jauh lebih lama pada audio sulit | Hasil paling akurat |

### Pengaturan lain

- **Kosakata dialek** memberi petunjuk kata Jawa dan Sunda kepada model. Biarkan sesuai
  bawaan: aktif untuk `large-v3`, mati untuk `small` dan `medium`. Pada benchmark,
  mengaktifkannya di dua model terakhir justru menurunkan akurasi.
- **Reduksi noise** hanya untuk rekaman yang bising. Proses menjadi lebih lama.

## Memeriksa dan mengoreksi hasil

![Hasil transkripsi](images/transcript.png)

- **Mode Baca:** klik kalimat untuk memutar audionya. Kata bergaris bawah titik-titik
  adalah istilah Jawa atau Sunda; arahkan kursor untuk melihat artinya.
- **Mode Koreksi:** ubah teks langsung di kotaknya. Tombol putar di sebelah kiri hanya
  memutar potongan itu.
- **Perlu ditinjau:** label kuning untuk kalimat yang kurang diyakini model. Dahulukan
  kalimat ini, tetapi kalimat tanpa label juga bisa salah.
- **Terjemahkan ke Bahasa Indonesia:** muncul pada kalimat yang mengandung kata daerah.
  Hasilnya sering kurang tepat pada ucapan lisan, jadi gunakan sebagai bantuan saja.

| Pintasan | Fungsi |
|---|---|
| `Tab` | Pindah ke segmen berikutnya |
| `Ctrl + Spasi` | Putar ulang segmen yang sedang diedit |

## Mengunduh hasil

| Format | Kegunaan |
|---|---|
| `.docx` | Dibaca dan diedit di Word; kalimat yang perlu ditinjau ditandai `[?]` |
| `.txt` | Teks dengan cap waktu |
| `.srt` | Subtitle video |
| `.json` | Format transkrip acuan, untuk data penelitian |

Semua unduhan memakai teks yang sudah dikoreksi. **Unduh hasil sebelum menutup
`run.bat`**, karena transkrip tidak disimpan permanen.

## Menghitung akurasi

1. Buka **Evaluasi akurasi**, lalu unggah transkrip acuan (`.json`, `.txt`, atau `.srt`).
2. Acuan dipasangkan otomatis bila ID namanya sama, misalnya `K1.wav` dengan
   `K1_ground_truth.json`. Bila berbeda, pilih pasangannya secara manual.
3. Setelah transkripsi selesai, WER, CER, dan dialect recall tampil di halaman hasil.

Aplikasi hanya mencocokkan nama, bukan isi. Bila muncul peringatan acuan, pastikan
pasangannya benar.

## Masalah umum

| Masalah | Solusi |
|---|---|
| Windows menampilkan "Windows protected your PC" | Klik **More info → Run anyway**. Peringatan ini muncul karena berkas `.bat` diunduh dari internet |
| `Python 3.10 tidak ditemukan` | Pasang Python 3.10 dan centang **Add python.exe to PATH**, lalu ulangi `setup.bat` |
| `Aplikasi belum terpasang` | Jalankan `setup.bat` terlebih dahulu |
| Error setelah folder dipindahkan | Hapus folder `.venv`, lalu jalankan `setup.bat` lagi |
| Lama di "Memuat model" | Model sedang diunduh saat pertama dipakai. Pastikan internet tersambung |
| Durasi tidak terbaca, atau reduksi noise dan YouTube gagal | Pasang FFmpeg dengan `winget install Gyan.FFmpeg`, lalu buka ulang `run.bat` |
| Unduhan YouTube gagal | Perbarui pustakanya: `.venv\Scripts\python.exe -m pip install -U yt-dlp` |
| Komputer sangat lambat | Pakai `small` atau `medium`, dan tutup aplikasi lain |
| Tampilan tidak berubah setelah pembaruan | Tekan `Ctrl + Shift + R` di browser |
