# Komponen Pihak Ketiga

Repositori ini memakai data dan model berikut. Masing-masing tunduk pada lisensi pemiliknya.

## Data yang disertakan

### Leksikon NusaX
- **Berkas:** `app/data/dialect_lexicon.csv`, baris dengan `source` bernilai `NusaX`
- **Sumber:** <https://github.com/IndoNLP/nusax>
- **Rujukan:** Winata dkk., *NusaX: Multilingual Parallel Sentiment Dataset for 10
  Indonesian Local Languages*, EACL 2023
- **Lisensi:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
- **Perubahan:** pasangan kata Indonesia–Jawa dan Indonesia–Sunda dibalik menjadi kata
  daerah ke arti Indonesia, kata yang juga merupakan kata Bahasa Indonesia dibuang, dan
  ditambahkan 47 entri manual (`source` bernilai `manual`)

Berkas leksikon hasil perubahan ini dibagikan dengan lisensi yang sama, CC BY-SA 4.0.

## Model yang diunduh saat aplikasi dipakai

Berkas model tidak disertakan di repositori.

| Model | Kegunaan | Lisensi |
|---|---|---|
| [Whisper](https://github.com/openai/whisper) (OpenAI), dalam format [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Transkripsi | MIT |
| [NLLB-200 distilled 600M](https://huggingface.co/facebook/nllb-200-distilled-600M) (Meta) | Terjemahan Jawa/Sunda ke Indonesia | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), **non-komersial** |

Bila aplikasi akan dipakai secara komersial, fitur terjemahan harus dilepas atau modelnya
diganti.

## Pustaka Python

Pustaka di `requirements.txt` dipasang dari PyPI dan mengikuti lisensi masing-masing.
