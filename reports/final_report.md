# Laporan Akhir — Pipeline Data Cuaca Jawa Timur

Laporan lengkap (langkah pengerjaan, tangkapan layar, dan pembahasan): [Laporan_Final_Project_DPW.pdf](Laporan_Final_Project_DPW.pdf)

## Ringkasan

Proyek ini membangun pipeline data end-to-end untuk data cuaca per jam di lima kota Jawa Timur (Open-Meteo API), mulai dari ingestion incremental, validasi dan karantina, transformasi, warehouse DuckDB dengan Star Schema, orkestrasi Airflow, pengujian, alert Discord, hingga CI/CD dengan GitHub Actions dan Docker Compose. Keluaran analitiknya adalah model prediksi hujan 1 jam ke depan dan skor risiko kehujanan bagi pengendara motor.

## Hasil analitik

| Temuan | Nilai |
|---|---|
| Musim hujan | November–April; hampir tidak hujan Juni–September |
| Puncak hujan harian | 13.00–16.00 |
| Peluang hujan jam berangkat (06–08) | 1,8–3,6% |
| Peluang hujan jam pulang (16–18) | 14,3–18,8% (4–8,5× lebih tinggi) |
| Kota paling berisiko | Malang (puncak ±51% pukul 14.00 saat musim hujan) |

![Berangkat vs pulang](figures/02_berangkat_vs_pulang.png)

## Evaluasi performa model (data test 8 Mei – 8 Desember 2026)

| Metrik | Random Forest | Baseline persistence |
|---|---|---|
| Precision | 0,49 | 0,49 |
| Recall | 0,53 | 0,49 |
| F1 | 0,51 | 0,49 |
| ROC-AUC | 0,96 | – |

Skor risiko kehujanan saat musim hujan: 3,9–7,5 pada jam berangkat, 23,7–30,8 pada pukul 16.00, dan 11,3–15,8 pada pukul 18.00. Detail metrik: [model_metrics.json](model_metrics.json).

## Kualitas data dan pipeline

- Validasi: 0 baris invalid pada data asli; 5 baris rusak buatan berhasil dikarantina.
- Dampak cleaning: ambang hujan 0,5 mm menurunkan porsi jam hujan dari 24,9% menjadi 8,9% ([cleaning_impact.csv](cleaning_impact.csv)).
- Warehouse: 8 DQ check = 0 pelanggaran; pemuatan idempotent (delete-then-insert).
- Pengujian: 25 test di laptop, 29 test di container Airflow.
- Monitoring: `audit.pipeline_runs` + alert Discord; skenario file rusak terdeteksi dan dipulihkan tanpa duplikasi.

## Keterbatasan

1. Data reanalisis beresolusi kasar; hujan lokal sempit bisa terlewat.
2. Periode test didominasi musim kemarau.
3. Model hanya sedikit lebih baik dari baseline; awal mula hujan sulit ditebak.
4. Pipeline berjalan lokal; DuckDB hanya bisa ditulis satu proses dalam satu waktu.

## Rekomendasi

- **Pengendara:** berangkat pagi relatif aman; hindari pulang tepat pukul 16.00 saat musim hujan, karena menunda hingga ≥18.00 memangkas risiko sekitar separuh.
- **Pengembangan:** tambah data BMKG/radar, fitur prakiraan cuaca, model lain, dashboard skor risiko, dan deployment ke server/cloud.
