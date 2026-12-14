# Kamus Data

## 1. Data mentah (`data/raw/location=<kota>/month=<YYYY-MM>.parquet`)

| Kolom | Tipe | Satuan | Wajib | Aturan kontrak | Keterangan |
|---|---|---|---|---|---|
| time | datetime | WIB | ya | tidak null, format waktu valid | Waktu pengamatan per jam |
| location_id | integer | – | ya | 1–5 | 1 Surabaya, 2 Sidoarjo, 3 Gresik, 4 Malang, 5 Mojokerto |
| temperature_2m | float | °C | ya | 10–45 | Suhu udara 2 m |
| relative_humidity_2m | float | % | ya | 0–100 | Kelembapan relatif |
| precipitation | float | mm | ya | 0–200 | Curah hujan dalam 1 jam |
| cloud_cover | float | % | tidak | 0–100 | Tutupan awan |
| wind_speed_10m | float | km/jam | tidak | 0–150 | Kecepatan angin 10 m |
| surface_pressure | float | hPa | tidak | 900–1100 | Tekanan udara permukaan |
| weather_code | integer | – | tidak | 0–99 | Kode cuaca WMO |
| ingested_at | timestamp | UTC | – | – | Waktu data diambil pipeline |

Aturan tambahan: kombinasi `(time, location_id)` harus unik; kolom wajib yang hilang membuat seluruh batch ditolak (*schema drift*). Baris yang melanggar disimpan di `data/quarantine/` dengan kolom `reject_reason`.

## 2. Kolom hasil transformasi (`data/staging/weather_clean.parquet`)

| Kolom | Keterangan |
|---|---|
| city, terrain | Nama kota dan jenis wilayah (hasil join konfigurasi lokasi) |
| is_rain | Hujan jika `precipitation >= 0,5 mm` |
| is_extreme_rain | Curah hujan di atas persentil 99 jam hujan per kota (ditandai, tidak dibuang) |
| date, hour, month, year_month, day_of_week | Kolom turunan waktu |
| precip_lag1 | Curah hujan 1 jam sebelumnya (per kota) |
| humidity_change_3h, pressure_change_3h | Perubahan kelembapan / tekanan dalam 3 jam |
| rain_next_hour | **Target**: 1 jika jam berikutnya hujan, 0 jika tidak, kosong pada jam terakhir tiap kota |

## 3. Warehouse DuckDB (`data/warehouse/cuaca.duckdb`)

### Skema `mart` (Star Schema, grain fakta: 1 lokasi × 1 jam)

| Tabel | Kunci | Isi |
|---|---|---|
| fact_weather_hourly | location_key, date_key, time_key, weather_code_key (FK), ts | Ukuran cuaca per jam, is_rain, is_extreme_rain, fitur lag, rain_next_hour, pipeline_run_id, loaded_at |
| dim_location | location_key (PK) | city, latitude, longitude, terrain |
| dim_date | date_key (PK, YYYYMMDD) | date, day, month, month_name, quarter, year, day_of_week, day_name, is_weekend, season (hujan Nov–Apr / kemarau Mei–Okt) |
| dim_time | time_key (PK, jam 0–23) | hour_label, part_of_day, is_commute_morning (06–08), is_commute_evening (16–18) |
| dim_weather_code | weather_code_key (PK) | description, category (cerah, berawan, gerimis, hujan, badai, kabut) |
| agg_weather_daily | location_key, date_key | temp_mean, temp_max, humidity_mean, precip_total, rain_hours, extreme_hours |
| rain_prediction | location_key, ts | split, rain_probability, predicted_rain, actual_rain_next_hour, threshold, model_version, pipeline_run_id |
| rain_risk_by_hour | city, season, hour | risk_score (0–100) = rata-rata probabilitas hujan model |

### Skema `audit`

| Tabel | Isi |
|---|---|
| pipeline_runs | run_id, task, started_at, finished_at, rows_in, rows_out, status (success/failed), message |

## 4. Pemeriksaan kualitas di warehouse (`sql/02_dq_checks.sql`)

Semua harus bernilai 0: duplikat (location_key, ts), fakta tanpa pasangan dimensi (lokasi, tanggal, kode cuaca), curah hujan negatif, is_rain tidak konsisten dengan ambang 0,5 mm, kelembapan di luar 0–100, dan total curah hujan agregat yang tidak cocok dengan fakta.
