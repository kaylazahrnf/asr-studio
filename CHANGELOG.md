# Changelog

## 3.0.0

Versi serah terima.

### Ditambahkan
- Transkrip tersinkron audio, mode koreksi, dan label "Perlu ditinjau"
- Kamus dialek Jawa/Sunda dan terjemahan kalimat luring (NLLB-200)
- Halaman Riwayat sesi dan Panduan, serta tab Wawasan
- Transkrip acuan per berkas, dipasangkan otomatis dari nama, dengan peringatan bila tidak sesuai
- WER, CER, dan dialect recall tersimpan di catatan proses
- `setup.bat` untuk instalasi sekali klik

### Diubah
- Tampilan dirancang ulang
- Transkripsi berjalan di latar belakang, sehingga tetap jalan saat berpindah halaman
- Model bawaan `medium`; kosakata dialek mengikuti hasil benchmark tiap model
- Versi dependensi dikunci sesuai lingkungan pengujian
- Aplikasi hanya bisa dibuka dari komputer yang menjalankannya

## 2.0.0

- Backend berpindah ke faster-whisper agar lebih cepat di CPU
- Kode dipecah menjadi modul di `app/`
- Pemrosesan beberapa berkas, masukan YouTube, reduksi noise, dan ekspor Word/SRT/JSON

## 1.0.0

- Purwarupa: unggah audio, pilih model, transkripsi, dan hitung WER
