# Laporan Benchmark ASR


## KONFIGURASI RUN

- Versi benchmark : 5.0 (asr_core 5.0)
- Backend         : whisper · device: cuda (Google Colab T4)
- Model           : small, medium, large-v3
- Prompt mode     : both
- Temperature     : (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
- condition_prev  : False
- Normalisasi WER : lowercase, split-hyphen, strip-punctuation
- Jumlah file     : 32

## STATUS GROUND TRUTH

- FINAL (32): K1, K2, K3, K4, K5, K_F1, K_F3, K_M1, K_M2, K_M3, P1, P2, P3, P4, P5, P_F1, P_F2, P_F3, P_M1, P_M2, P_M3, S1, S2, S3, S4, S5, S_F1, S_F2, S_F4, S_M1, S_M2, S_M3
- DRAFT (0): -

## WER (%) PER FILE PER MODEL  [prompt=with, GT final]

| file_id   |   large-v3 |   medium |   small |
|:----------|-----------:|---------:|--------:|
| K1        |      15.93 |    19.03 |   23.45 |
| K2        |      23.56 |    30.89 |   46.6  |
| K3        |      39.89 |    49.92 |   48.21 |
| K4        |     196.62 |   246.62 |  212.16 |
| K5        |      51.06 |    79.58 |   81.12 |
| K_F1      |      24.05 |    47.05 |   41.77 |
| K_F3      |      16.86 |    48.37 |   25.81 |
| K_M1      |      26.19 |    25.92 |   44.78 |
| K_M2      |      31.74 |    33.4  |   43.26 |
| K_M3      |      49.44 |    54.09 |   60.59 |
| P1        |      27.79 |    31.01 |   35.75 |
| P2        |      45.14 |    48.81 |   61.86 |
| P3        |     102.87 |   107.01 |   88.54 |
| P4        |      55.57 |    63.05 |   74.34 |
| P5        |      57.38 |    55.33 |   66.17 |
| P_F1      |      30.21 |    30.39 |   39.21 |
| P_F2      |      42.14 |    44.73 |   60.79 |
| P_F3      |      22.31 |    19.5  |   28.71 |
| P_M1      |      12.06 |    32.97 |   20.99 |
| P_M2      |      47.45 |    51.76 |   86.27 |
| P_M3      |      22.7  |    19.6  |   36.46 |
| S1        |      88.76 |   128.43 |   99.68 |
| S2        |      31.92 |    38.22 |   43.82 |
| S3        |      49.65 |    52.89 |   58.89 |
| S4        |      25.61 |    31.64 |   36.73 |
| S5        |      45.77 |    54.89 |   66.53 |
| S_F1      |      25.57 |    27.69 |   37.28 |
| S_F2      |      13.56 |    14.96 |   29.05 |
| S_F4      |      15.53 |    17.13 |   23.72 |
| S_M1      |      46.69 |    37.02 |   57.46 |
| S_M2      |      36.89 |    36.89 |   50.2  |
| S_M3      |      23.06 |    38.81 |   39.73 |

## RATA-RATA WER PER MODEL (makro vs mikro)

|    | prompt   | model    |   WER_makro |   WER_mikro |   CER_makro |   dialect_recall |   RTF |   n_file |
|---:|:---------|:---------|------------:|------------:|------------:|-----------------:|------:|---------:|
|  0 | with     | large-v3 |       42    |       35.42 |       27.67 |            71.97 | 0.205 |       32 |
|  1 | with     | medium   |       50.55 |       43.21 |       34.69 |            75.53 | 0.167 |       32 |
|  2 | with     | small    |       55.31 |       48    |       35.27 |            71.29 | 0.095 |       32 |
|  3 | without  | large-v3 |       42.22 |       35.76 |       27.99 |            68.4  | 0.185 |       32 |
|  4 | without  | medium   |       44.46 |       37.79 |       29.21 |            76.47 | 0.153 |       32 |
|  5 | without  | small    |       51.05 |       45.83 |       29.61 |            72.42 | 0.088 |       32 |

*makro* = rata-rata WER antar file; *mikro* = WER level korpus (total error / total kata). Laporkan keduanya.


## PERINGKAT MODEL  [prompt=with, GT final]

| model    |   WER_makro |   WER_mikro |   CER |   dialect_recall |   detik_per_file |   halusinasi |   kosong |
|:---------|------------:|------------:|------:|-----------------:|-----------------:|-------------:|---------:|
| large-v3 |       42    |       35.42 | 27.67 |            71.97 |             89.1 |            0 |        0 |
| medium   |       50.55 |       43.21 | 34.69 |            75.53 |             72.6 |            1 |        0 |
| small    |       55.31 |       48    | 35.27 |            71.29 |             40.9 |            1 |        0 |

**Model terbaik: `large-v3`** (WER mikro 35.42%).

|    | model   |   delta_WER_vs_best | CI95           |   p |   n_file |
|---:|:--------|--------------------:|:---------------|----:|---------:|
|  0 | medium  |                7.8  | [4.16, 12.27]  |   0 |       32 |
|  1 | small   |               12.58 | [10.82, 14.48] |   0 |       32 |

## EFEK initial_prompt (tanpa prompt -> dengan prompt)

|    | model    |   WER_tanpa |   WER_dengan |   delta |   dialek_tanpa |   dialek_dengan | CI95          |      p |
|---:|:---------|------------:|-------------:|--------:|---------------:|----------------:|:--------------|-------:|
|  0 | large-v3 |       35.76 |        35.42 |   -0.34 |          68.4  |           71.97 | [-1.92, 0.76] | 0.35   |
|  1 | medium   |       37.79 |        43.21 |    5.42 |          76.47 |           75.53 | [2.07, 9.39]  | 0      |
|  2 | small    |       45.83 |        48    |    2.17 |          72.42 |           71.29 | [-0.65, 4.94] | 0.0585 |

Delta negatif = prompt menurunkan WER (membantu).


## WER PER KATEGORI KEJELASAN  [prompt=with]

|                    |   large-v3 |   medium |   small |
|:-------------------|-----------:|---------:|--------:|
| A (tidak jelas)    |      54.91 |    61.1  |   66.76 |
| B (sebagian jelas) |      59.37 |    69.63 |   74.82 |
| C (jelas)          |      24.39 |    32.91 |   36.96 |

## WER PER GENDER  [prompt=with]

| gender   |   large-v3 |   medium |   small |
|:---------|-----------:|---------:|--------:|
| F        |      34.42 |    44.97 |   48.5  |
| M        |      48.68 |    55.48 |   61.32 |

## DETAIL ERROR RATA-RATA PER MODEL  [prompt=with]

| model    |   substitutions |   deletions |   insertions |   hyp_word_count |   ref_word_count |   time_sec |
|:---------|----------------:|------------:|-------------:|-----------------:|-----------------:|-----------:|
| large-v3 |           154.7 |        54.2 |         77.3 |            831.3 |            808.2 |       89   |
| medium   |           174   |        85.6 |         89.7 |            812.2 |            808.2 |       72.6 |
| small    |           225.9 |        73.4 |         88.6 |            823.4 |            808.2 |       40.9 |

## 5 FILE DENGAN WER TERTINGGI  [large-v3, prompt=with]

|    | file_id   |    wer |    cer | clarity   | gender   |
|---:|:----------|-------:|-------:|:----------|:---------|
|  0 | K4        | 196.62 | 167.7  | B         | M        |
|  1 | P3        | 102.87 |  68.21 | B         | M        |
|  2 | S1        |  88.76 |  72.85 | A         | F        |
|  3 | P5        |  57.38 |  38.91 | A         | M        |
|  4 | P4        |  55.57 |  36.79 | A         | F        |

## KATA YANG PALING SERING SALAH DIKENALI  [large-v3]

|    | ref_word   | hyp_word   |   jumlah |
|---:|:-----------|:-----------|---------:|
|  0 | nggak      | gak        |       81 |
|  1 | tuh        | itu        |       56 |
|  2 | kalo       | kalau      |       52 |
|  3 | gak        | nggak      |       46 |
|  4 | itu        | tuh        |       30 |
|  5 | temen      | teman      |       30 |
|  6 | teman      | temen      |       28 |
|  7 | gak        | enggak     |       26 |
|  8 | tau        | tahu       |       21 |
|  9 | nggak      | enggak     |       21 |
| 10 | kaya       | kayak      |       19 |
| 11 | enggak     | gak        |       19 |
| 12 | gitu       | itu        |       17 |
| 13 | cuman      | cuma       |       17 |
| 14 | enggak     | nggak      |       16 |
| 15 | tahu       | tau        |       15 |
| 16 | kalau      | kalo       |       15 |
| 17 | sampe      | sampai     |       14 |
| 18 | benar      | bener      |       12 |
| 19 | lho        | loh        |       12 |
