# Pipeline Data Cuaca Jawa Timur: Prediksi Risiko Kehujanan Pengendara Motor

![CI](https://github.com/USERNAME/cuaca-pipeline/actions/workflows/ci.yml/badge.svg)

Final project mata kuliah **Data Processing Workflow** — Politeknik Elektronika Negeri Surabaya.
Disusun oleh **Faradhya Salma Nuraidah** (3324600056), Sains Data Terapan B.

## Masalah

Pengendara motor di Surabaya dan sekitarnya sering kehujanan di perjalanan karena tidak tahu kapan risiko hujan sedang tinggi. Proyek ini membangun pipeline data end-to-end yang mengolah data cuaca per jam di lima kota Jawa Timur menjadi:

1. analisis pola waktu hujan, khususnya jam berangkat (06.00–08.00) dan jam pulang (16.00–18.00);
2. model prediksi hujan 1 jam ke depan dan **skor risiko kehujanan** per kota per jam.

## Dataset

| Item           | Keterangan                                                                                                                     |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Sumber         | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (reanalisis ERA5, Copernicus/ECMWF) |
| Lisensi        | CC BY 4.0 — _Weather data by Open-Meteo.com_                                                                                   |
| Lokasi         | Surabaya, Sidoarjo, Gresik, Malang, Mojokerto                                                                                  |
| Periode        | 1 Januari 2024 – sekarang (bertambah otomatis, incremental)                                                                    |
| Unit observasi | 1 lokasi × 1 jam (±128 ribu baris)                                                                                             |
| Sampel         | [`data/sample/sample.csv`](data/sample/sample.csv) (1.000 baris)                                                               |

Dokumentasi lengkap: [`docs/data_source.md`](docs/data_source.md) dan [`docs/data_dictionary.md`](docs/data_dictionary.md).

## Arsitektur

![Arsitektur](docs/architecture.png)

DAG Airflow `weather_pipeline` berisi 7 task berurutan:

| #   | Task              | Fungsi                                                                                                                           |
| --- | ----------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| 1   | `ingest_api`      | Ambil data per kota per bulan dengan timeout, retry/backoff, penanganan rate limit, dan watermark (incremental). Simpan Parquet. |
| 2   | `validate_data`   | Validasi kontrak data (Pandera). Baris invalid dikarantina beserta `reject_reason`. Quality gate 20%.                            |
| 3   | `transform_data`  | Cleaning, missing value, penandaan hujan & hujan ekstrem, fitur lag, target, agregasi harian.                                    |
| 4   | `load_dimensions` | Isi tabel dimensi di DuckDB.                                                                                                     |
| 5   | `load_fact`       | Muat tabel fakta dengan pola delete-then-insert (idempotent).                                                                    |
| 6   | `dq_checks`       | 8 pemeriksaan kualitas SQL di warehouse.                                                                                         |
| 7   | `train_model`     | Latih Random Forest, simpan prediksi dan skor risiko ke warehouse.                                                               |

Star Schema (grain: 1 lokasi × 1 jam):

![Star Schema](docs/star_schema.png)

Detail: [`docs/architecture.md`](docs/architecture.md).

## Teknologi

Python · Parquet (pyarrow) · Pandera · DuckDB · Apache Airflow 2.10 · Docker Compose · PostgreSQL (metadata Airflow) · pytest · ruff · GitHub Actions · scikit-learn · matplotlib · webhook Discord.

## Struktur repository

```text
dags/            DAG Airflow
src/
  ingestion/     pengambilan data dari API
  validation/    kontrak data dan validasi + karantina
  transformation/ cleaning dan transformasi
  modeling/      pemuatan ke warehouse DuckDB
  analytics/     EDA dan model prediksi hujan
  common/        konfigurasi dan alerting
  pipeline.py    fungsi task (dipakai DAG, bisa dijalankan tanpa Airflow)
sql/             skema warehouse dan DQ check
tests/           unit test, data quality test, test DAG
scripts/         skrip pendukung (sampel, demo karantina, simulasi kegagalan, cek warehouse)
config/          konfigurasi lokasi dan variabel cuaca
docs/            dokumentasi dan diagram
reports/         hasil validasi, dampak cleaning, metrik model, grafik, laporan akhir
```

## Instalasi

Prasyarat: Python 3.11+, Git, Docker Desktop.

```bash
git clone https://github.com/USERNAME/cuaca-pipeline.git
cd cuaca-pipeline

# environment lokal (untuk test dan menjalankan skrip)
python -m venv .venv
.venv\Scripts\activate          # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# konfigurasi rahasia (isi ALERT_WEBHOOK_URL dengan webhook Discord, boleh kosong)
cp .env.example .env
```

## Cara menjalankan

### Dengan Airflow (Docker Compose)

```bash
docker compose build
docker compose up airflow-init
docker compose up -d
```

Buka **http://localhost:8081** (login `admin` / `admin`), aktifkan DAG `weather_pipeline`.

- **Terjadwal:** otomatis setiap hari pukul 07.00 WIB (`schedule="0 7 * * *"`).
- **Manual (UI):** tombol **Trigger DAG**.
- **Manual (terminal):** `docker compose exec airflow-scheduler airflow dags trigger weather_pipeline`

Matikan dengan `docker compose down`.

### Tanpa Airflow (debugging)

```bash
python -m src.pipeline              # seluruh pipeline berurutan
python -m src.analytics.eda         # grafik EDA ke reports/figures
python -m src.analytics.train_model # model + skor risiko
python -m scripts.show_warehouse    # lihat isi warehouse
```

### Test dan lint

```bash
python -m pytest -q                 # 25 passed, 1 skipped (test DAG dilewati tanpa Airflow)
ruff check src tests scripts dags
docker compose exec airflow-scheduler bash -c "cd /opt/airflow/project && python -m pytest -q -p no:cacheprovider tests"   # 29 passed
```

### Demo kegagalan dan pemulihan

```bash
python -m scripts.simulate_failure corrupt   # rusak 1 file Parquet -> trigger DAG -> validate_data gagal -> alert Discord
python -m scripts.simulate_failure recover   # hapus file rusak & mundurkan watermark -> Clear run di Airflow
```

## CI/CD

Setiap push ke GitHub menjalankan [GitHub Actions](.github/workflows/ci.yml):

1. **Lint & unit test** — ruff + pytest.
2. **Build image & DAG test** — build Docker image lalu jalankan seluruh test (termasuk test DAG) di dalam container Airflow.

Deploy: `git pull` lalu `docker compose up -d --build`. Secret disimpan di `.env` (tidak di-commit); repo hanya berisi `.env.example`.

## Hasil

- Hujan terkonsentrasi pada **November–April** dengan puncak harian **13.00–16.00**.
- Peluang hujan saat **jam pulang (16.00–18.00) 14,3–18,8%**, sekitar **4–8,5× lebih tinggi** dibanding jam berangkat (1,8–3,6%). Malang paling berisiko.
- Model Random Forest (prediksi hujan 1 jam ke depan): **F1 0,51**, **ROC-AUC 0,96**, sedikit di atas baseline persistence (F1 0,49).
- Skor risiko kehujanan saat musim hujan: **23,7–30,8 pada pukul 16.00**, turun ke **11,3–15,8 pada pukul 18.00**. Menunda pulang hingga ≥18.00 memangkas risiko sekitar separuh.

Grafik ada di [`reports/figures/`](reports/figures/), metrik di [`reports/model_metrics.json`](reports/model_metrics.json), laporan lengkap di [`reports/final_report.md`](reports/final_report.md).

## Keterbatasan

Data reanalisis beresolusi kasar; periode test model didominasi musim kemarau; model hanya sedikit lebih baik dari baseline; pipeline berjalan lokal.

## Atribusi

Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
