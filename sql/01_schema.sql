-- Skema warehouse cuaca (Star Schema)
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS audit;

-- ===== Dimensi =====
CREATE TABLE IF NOT EXISTS mart.dim_location (
    location_key INTEGER PRIMARY KEY,
    city         VARCHAR NOT NULL,
    latitude     DOUBLE,
    longitude    DOUBLE,
    terrain      VARCHAR
);

CREATE TABLE IF NOT EXISTS mart.dim_date (
    date_key     INTEGER PRIMARY KEY,      -- YYYYMMDD
    date         DATE NOT NULL,
    day          INTEGER,
    month        INTEGER,
    month_name   VARCHAR,
    quarter      INTEGER,
    year         INTEGER,
    day_of_week  INTEGER,                  -- 0 = Senin
    day_name     VARCHAR,
    is_weekend   BOOLEAN,
    season       VARCHAR                   -- musim hujan (Nov-Apr) / kemarau (Mei-Okt)
);

CREATE TABLE IF NOT EXISTS mart.dim_time (
    time_key           INTEGER PRIMARY KEY, -- jam 0-23
    hour_label         VARCHAR,
    part_of_day        VARCHAR,
    is_commute_morning BOOLEAN,             -- jam berangkat 06-08
    is_commute_evening BOOLEAN              -- jam pulang 16-18
);

CREATE TABLE IF NOT EXISTS mart.dim_weather_code (
    weather_code_key INTEGER PRIMARY KEY,
    description      VARCHAR,
    category         VARCHAR
);

-- ===== Fakta (grain: 1 lokasi x 1 jam) =====
CREATE TABLE IF NOT EXISTS mart.fact_weather_hourly (
    location_key        INTEGER NOT NULL REFERENCES mart.dim_location(location_key),
    date_key            INTEGER NOT NULL REFERENCES mart.dim_date(date_key),
    time_key            INTEGER NOT NULL REFERENCES mart.dim_time(time_key),
    weather_code_key    INTEGER REFERENCES mart.dim_weather_code(weather_code_key),
    ts                  TIMESTAMP NOT NULL,
    temperature_c       DOUBLE,
    humidity_pct        DOUBLE,
    precipitation_mm    DOUBLE,
    cloud_cover_pct     DOUBLE,
    wind_speed_kmh      DOUBLE,
    pressure_hpa        DOUBLE,
    is_rain             BOOLEAN,
    is_extreme_rain     BOOLEAN,
    precip_lag1         DOUBLE,
    humidity_change_3h  DOUBLE,
    pressure_change_3h  DOUBLE,
    rain_next_hour      DOUBLE,
    pipeline_run_id     VARCHAR,
    loaded_at           TIMESTAMP
    -- keunikan (location_key, ts) dijaga oleh pola delete-then-insert
    -- dan dicek oleh data quality check "pk_duplikat"
);

-- ===== Tabel agregat (ringkasan harian) =====
CREATE TABLE IF NOT EXISTS mart.agg_weather_daily (
    location_key   INTEGER NOT NULL,
    date_key       INTEGER NOT NULL,
    temp_mean      DOUBLE,
    temp_max       DOUBLE,
    humidity_mean  DOUBLE,
    precip_total   DOUBLE,
    rain_hours     INTEGER,
    extreme_hours  INTEGER
);

-- ===== Audit / monitoring =====
CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
    run_id       VARCHAR,
    task         VARCHAR,
    started_at   TIMESTAMP,
    finished_at  TIMESTAMP,
    rows_in      BIGINT,
    rows_out     BIGINT,
    status       VARCHAR,
    message      VARCHAR
);