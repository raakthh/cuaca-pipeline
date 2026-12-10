"""Memuat data bersih ke DuckDB dalam bentuk Star Schema (idempotent)."""
import logging
from datetime import datetime, timezone

import duckdb
import pandas as pd

from src.common import config
from src.transformation.transform import load_locations

log = logging.getLogger(__name__)

SQL_DIR = config.BASE_DIR / "sql"

WEATHER_CODES = [  # kode cuaca WMO
    (0, "Cerah", "cerah"), (1, "Sebagian besar cerah", "cerah"), (2, "Berawan sebagian", "berawan"),
    (3, "Mendung", "berawan"), (45, "Kabut", "kabut"), (48, "Kabut beku", "kabut"),
    (51, "Gerimis ringan", "gerimis"), (53, "Gerimis sedang", "gerimis"), (55, "Gerimis lebat", "gerimis"),
    (61, "Hujan ringan", "hujan"), (63, "Hujan sedang", "hujan"), (65, "Hujan lebat", "hujan"),
    (80, "Hujan lokal ringan", "hujan"), (81, "Hujan lokal sedang", "hujan"), (82, "Hujan lokal lebat", "hujan"),
    (95, "Badai petir", "badai"), (96, "Badai petir + hujan es ringan", "badai"),
    (99, "Badai petir + hujan es lebat", "badai"),
]
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
          "September", "Oktober", "November", "Desember"]
DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def connect(db_path=None) -> duckdb.DuckDBPyConnection:
    db_path = db_path or config.DUCKDB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path))


def create_schema(con) -> None:
    con.execute((SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))


def build_dim_date(dates: pd.Series) -> pd.DataFrame:
    d = pd.DataFrame({"date": pd.date_range(dates.min(), dates.max(), freq="D")})
    d["date_key"] = d["date"].dt.strftime("%Y%m%d").astype(int)
    d["day"] = d["date"].dt.day
    d["month"] = d["date"].dt.month
    d["month_name"] = d["month"].map(lambda m: MONTHS[m - 1])
    d["quarter"] = d["date"].dt.quarter
    d["year"] = d["date"].dt.year
    d["day_of_week"] = d["date"].dt.dayofweek
    d["day_name"] = d["day_of_week"].map(lambda x: DAYS[x])
    d["is_weekend"] = d["day_of_week"] >= 5
    d["season"] = d["month"].map(lambda m: "hujan" if m in (11, 12, 1, 2, 3, 4) else "kemarau")
    d["date"] = d["date"].dt.date
    return d[["date_key", "date", "day", "month", "month_name", "quarter", "year",
              "day_of_week", "day_name", "is_weekend", "season"]]


def build_dim_time() -> pd.DataFrame:
    def part(h):
        if 5 <= h < 11:
            return "pagi"
        if 11 <= h < 15:
            return "siang"
        if 15 <= h < 18:
            return "sore"
        return "malam"
    t = pd.DataFrame({"time_key": range(24)})
    t["hour_label"] = t["time_key"].map(lambda h: f"{h:02d}:00")
    t["part_of_day"] = t["time_key"].map(part)
    t["is_commute_morning"] = t["time_key"].between(6, 8)
    t["is_commute_evening"] = t["time_key"].between(16, 18)
    return t


def upsert_dim(con, table: str, df: pd.DataFrame, key: str) -> int:
    """Masukkan baris dimensi yang belum ada (aman dijalankan ulang)."""
    con.register("new_dim", df)
    cols = ", ".join(df.columns)
    con.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM new_dim "
                f"WHERE {key} NOT IN (SELECT {key} FROM {table})")
    con.unregister("new_dim")
    return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def load_dimensions(con, clean: pd.DataFrame) -> dict:
    cfg_loc = load_locations()
    dim_location = cfg_loc.rename(columns={"location_id": "location_key", "lat": "latitude",
                                           "lon": "longitude"})[
        ["location_key", "city", "latitude", "longitude", "terrain"]]
    dim_weather = pd.DataFrame(WEATHER_CODES, columns=["weather_code_key", "description", "category"])
    # kode yang muncul di data tapi belum ada di daftar -> tetap dimasukkan agar FK tidak putus
    seen = set(clean["weather_code"].dropna().astype(int)) - set(dim_weather["weather_code_key"])
    if seen:
        extra = pd.DataFrame({"weather_code_key": sorted(seen),
                              "description": [f"Kode WMO {c}" for c in sorted(seen)], "category": "lainnya"})
        dim_weather = pd.concat([dim_weather, extra], ignore_index=True)
    counts = {
        "dim_location": upsert_dim(con, "mart.dim_location", dim_location, "location_key"),
        "dim_date": upsert_dim(con, "mart.dim_date", build_dim_date(pd.to_datetime(clean["time"])), "date_key"),
        "dim_time": upsert_dim(con, "mart.dim_time", build_dim_time(), "time_key"),
        "dim_weather_code": upsert_dim(con, "mart.dim_weather_code", dim_weather, "weather_code_key"),
    }
    log.info("Dimensi: %s", counts)
    return counts


def to_fact(clean: pd.DataFrame, run_id: str) -> pd.DataFrame:
    ts = pd.to_datetime(clean["time"])
    return pd.DataFrame({
        "location_key": clean["location_id"].astype(int),
        "date_key": ts.dt.strftime("%Y%m%d").astype(int),
        "time_key": ts.dt.hour,
        "weather_code_key": clean["weather_code"].astype("Int64"),
        "ts": ts,
        "temperature_c": clean["temperature_2m"],
        "humidity_pct": clean["relative_humidity_2m"],
        "precipitation_mm": clean["precipitation"],
        "cloud_cover_pct": clean["cloud_cover"],
        "wind_speed_kmh": clean["wind_speed_10m"],
        "pressure_hpa": clean["surface_pressure"],
        "is_rain": clean["is_rain"].astype(bool),
        "is_extreme_rain": clean["is_extreme_rain"].astype(bool),
        "precip_lag1": clean["precip_lag1"],
        "humidity_change_3h": clean["humidity_change_3h"],
        "pressure_change_3h": clean["pressure_change_3h"],
        "rain_next_hour": clean["rain_next_hour"],
        "pipeline_run_id": run_id,
        "loaded_at": pd.Timestamp.now(tz="UTC").tz_localize(None),
    })


def load_fact(con, clean: pd.DataFrame, run_id: str) -> int:
    """Delete-then-insert per (lokasi, waktu) dalam satu transaksi -> idempotent."""
    fact = to_fact(clean, run_id)
    con.register("new_fact", fact)
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("""DELETE FROM mart.fact_weather_hourly f
                       WHERE EXISTS (SELECT 1 FROM new_fact n
                                     WHERE n.location_key = f.location_key AND n.ts = f.ts)""")
        con.execute("INSERT INTO mart.fact_weather_hourly SELECT * FROM new_fact")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.unregister("new_fact")
    total = con.execute("SELECT COUNT(*) FROM mart.fact_weather_hourly").fetchone()[0]
    log.info("Fakta: %d baris dimuat, total di tabel %d", len(fact), total)
    return total


def build_daily_aggregate(con) -> int:
    con.execute("""
        CREATE OR REPLACE TABLE mart.agg_weather_daily AS
        SELECT location_key, date_key,
               AVG(temperature_c)              AS temp_mean,
               MAX(temperature_c)              AS temp_max,
               AVG(humidity_pct)               AS humidity_mean,
               SUM(precipitation_mm)           AS precip_total,
               SUM(is_rain::INTEGER)           AS rain_hours,
               SUM(is_extreme_rain::INTEGER)   AS extreme_hours
        FROM mart.fact_weather_hourly
        GROUP BY location_key, date_key""")
    return con.execute("SELECT COUNT(*) FROM mart.agg_weather_daily").fetchone()[0]


def run_dq_checks(con) -> dict:
    """Jalankan sql/02_dq_checks.sql; semua hasil harus 0."""
    text = (SQL_DIR / "02_dq_checks.sql").read_text(encoding="utf-8-sig")
    results, name = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("-- name:"):
            name = line.split(":", 1)[1].strip()
        elif line and not line.startswith("--") and name:
            results[name] = con.execute(line).fetchone()[0]
            name = None
    failed = {k: v for k, v in results.items() if v}
    for k, v in results.items():
        log.info("DQ %-32s : %d %s", k, v, "OK" if v == 0 else "GAGAL")
    if failed:
        raise ValueError(f"Data quality check gagal: {failed}")
    return results


def log_run(con, run_id, task, started, rows_in, rows_out, status, message=""):
    con.execute("INSERT INTO audit.pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [run_id, task, started, datetime.now(timezone.utc).replace(tzinfo=None),
                 rows_in, rows_out, status, message])


def run_load(run_id: str | None = None, clean_path=None, db_path=None) -> dict:
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    clean = pd.read_parquet(clean_path or config.STAGING_DIR / "weather_clean.parquet")
    con = connect(db_path)
    try:
        create_schema(con)
        dims = load_dimensions(con, clean)
        total = load_fact(con, clean, run_id)
        daily = build_daily_aggregate(con)
        dq = run_dq_checks(con)
        log_run(con, run_id, "load_warehouse", started, len(clean), total, "success")
    except Exception as e:
        log_run(con, run_id, "load_warehouse", started, len(clean), 0, "failed", str(e)[:500])
        raise
    finally:
        con.close()
    return {"run_id": run_id, "dimensions": dims, "fact_rows": total, "daily_rows": daily, "dq": dq}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    print(run_load())
