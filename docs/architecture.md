# Arsitektur Pipeline Cuaca Jawa Timur

![Arsitektur dan aliran data](architecture.png)

## Aliran data
1. **ingest_api**: mengambil data cuaca per jam 5 kota dari Open-Meteo API, per kota per bulan, dengan retry/backoff, timeout, penanganan rate limit, dan watermark (incremental). Hasil: Parquet di `data/raw/`.
2. **validate_data**: memvalidasi data mentah terhadap kontrak (Pandera). Baris invalid dikarantina ke `data/quarantine/` beserta `reject_reason`. Quality gate menghentikan pipeline jika lebih dari 20% baris invalid.
3. **transform_data**: cleaning, penanganan missing value, penandaan hujan dan hujan ekstrem, fitur lag, target `rain_next_hour`, dan agregasi harian. Hasil: Parquet di `data/staging/`.
4. **load_dimensions** dan **load_fact**: memuat data ke DuckDB dalam bentuk Star Schema dengan pola delete-then-insert (idempotent).
5. **dq_checks**: 8 pemeriksaan kualitas SQL di warehouse.
6. **train_model**: melatih model prediksi hujan dan menyimpan prediksi serta skor risiko ke `mart.rain_prediction` dan `mart.rain_risk_by_hour`.

Setiap task mencatat status dan jumlah baris ke `audit.pipeline_runs`. Jika task gagal, Airflow mencoba ulang 2 kali lalu mengirim alert ke Discord.

## Star Schema

![Star Schema](star_schema.png)

Grain tabel fakta: 1 lokasi × 1 jam. Tabel fakta terhubung ke dimensi lokasi, tanggal, jam, dan kode cuaca.

## CI/CD dan deployment
Setiap push ke GitHub menjalankan GitHub Actions: ruff, pytest, build image Docker, dan test DAG di dalam container. Deployment memakai Docker Compose (PostgreSQL, Airflow webserver, Airflow scheduler).

File sumber diagram (bisa diedit di app.diagrams.net): `arsitektur_pipeline.drawio` dan `star_schema.drawio`.
