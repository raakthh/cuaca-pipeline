"""Cleaning dan transformasi data cuaca hasil validasi.

Setiap langkah dicatat dampaknya ke reports/cleaning_impact.csv.
"""
import logging

import pandas as pd
import yaml

from src.common import config

log = logging.getLogger(__name__)

NUMERIC_COLS = ["temperature_2m", "relative_humidity_2m", "precipitation", "cloud_cover",
                "wind_speed_10m", "surface_pressure", "weather_code"]
HIGHLAND = {"Malang"}  # kota dataran tinggi


class ImpactLog:
    def __init__(self):
        self.rows = []

    def add(self, step, rows_before, rows_after, affected, note):
        self.rows.append({"langkah": step, "baris_sebelum": rows_before, "baris_sesudah": rows_after,
                          "baris_terdampak": int(affected), "dampak": note})
        log.info("[%s] terdampak=%d | %s", step, affected, note)

    def save(self, path):
        pd.DataFrame(self.rows).to_csv(path, index=False)


def load_locations(cfg_path=config.CONFIG_PATH) -> pd.DataFrame:
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    loc = pd.DataFrame(cfg["locations"]).rename(columns={"id": "location_id", "name": "city"})
    loc["terrain"] = loc["city"].map(lambda c: "dataran tinggi" if c in HIGHLAND else "dataran rendah/pesisir")
    return loc


def clean(df: pd.DataFrame, locations: pd.DataFrame, impact: ImpactLog) -> pd.DataFrame:
    n0 = len(df)

    # 1. Standardisasi tipe & urutan
    df = df.copy()
    df["time"] = pd.to_datetime(df["time"])
    df[NUMERIC_COLS] = df[NUMERIC_COLS].astype(float)
    df = df.sort_values(["location_id", "time"]).reset_index(drop=True)
    impact.add("standardisasi tipe", n0, len(df), 0,
               "time -> datetime, kolom numerik -> float, diurutkan per kota & waktu")

    # 2. Duplikat persis (pengaman tambahan setelah validasi)
    before = len(df)
    df = df.drop_duplicates(subset=["location_id", "time"], keep="last")
    impact.add("hapus duplikat", before, len(df), before - len(df),
               "mencegah satu jam dihitung dua kali")

    # 3. Missing value: interpolasi maks 3 jam per kota, sisanya dibuang
    miss_before = int(df[NUMERIC_COLS].isna().sum().sum())
    g = df.groupby("location_id")
    for c in ["temperature_2m", "relative_humidity_2m", "surface_pressure"]:
        df[c] = g[c].transform(lambda s: s.interpolate(limit=3, limit_area="inside"))
    for c in ["cloud_cover", "wind_speed_10m", "weather_code"]:
        df[c] = g[c].transform(lambda s: s.ffill(limit=3))
    df["precipitation"] = df["precipitation"].fillna(0.0)
    filled = miss_before - int(df[NUMERIC_COLS].isna().sum().sum())
    before = len(df)
    df = df.dropna(subset=["temperature_2m", "relative_humidity_2m"])
    impact.add("missing value", before, len(df), filled + (before - len(df)),
               f"{filled} sel diisi (interpolasi/ffill maks 3 jam), {before - len(df)} baris dibuang")

    # 4. Join dengan atribut lokasi
    df = df.merge(locations[["location_id", "city", "terrain"]], on="location_id", how="left")
    impact.add("join lokasi", len(df), len(df), 0, "menambah nama kota & jenis wilayah")

    # 5. Definisi hujan (ambang 0,5 mm/jam)
    any_rain = (df["precipitation"] > 0).mean()
    df["is_rain"] = df["precipitation"] >= config.RAIN_THRESHOLD_MM
    drizzle = int(((df["precipitation"] > 0) & ~df["is_rain"]).sum())
    impact.add("ambang hujan 0,5 mm", len(df), len(df), drizzle,
               f"porsi jam hujan turun dari {any_rain:.1%} (>0 mm) ke {df['is_rain'].mean():.1%} (>=0,5 mm); "
               "gerimis sangat tipis tidak dihitung hujan")

    # 6. Outlier: ditandai, tidak dibuang (persentil 99 jam hujan per kota)
    p99 = df[df["is_rain"]].groupby("location_id")["precipitation"].quantile(0.99)
    df["is_extreme_rain"] = df["precipitation"] > df["location_id"].map(p99)
    impact.add("tandai hujan ekstrem", len(df), len(df), df["is_extreme_rain"].sum(),
               "outlier tidak dibuang agar kejadian ekstrem tetap teranalisis; dipakai untuk deteksi anomali")

    # 7. Kolom turunan waktu
    df["date"] = df["time"].dt.date
    df["hour"] = df["time"].dt.hour
    df["month"] = df["time"].dt.month
    df["year_month"] = df["time"].dt.strftime("%Y-%m")
    df["day_of_week"] = df["time"].dt.dayofweek

    # 8. Fitur & target model (dihitung per kota agar tidak bocor antar kota)
    g = df.groupby("location_id")
    df["precip_lag1"] = g["precipitation"].shift(1)
    df["humidity_change_3h"] = df["relative_humidity_2m"] - g["relative_humidity_2m"].shift(3)
    df["pressure_change_3h"] = df["surface_pressure"] - g["surface_pressure"].shift(3)
    df["rain_next_hour"] = g["is_rain"].shift(-1).astype(float)  # 1=hujan, 0=tidak, NaN=tak ada
    no_target = int(df["rain_next_hour"].isna().sum())
    impact.add("fitur lag & target", len(df), len(df), no_target,
               f"{no_target} baris (jam terakhir tiap kota) tanpa target, dikecualikan saat training")
    return df


def daily_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Agregasi harian per kota."""
    return (df.groupby(["location_id", "city", "date"], as_index=False)
              .agg(temp_mean=("temperature_2m", "mean"), temp_max=("temperature_2m", "max"),
                   humidity_mean=("relative_humidity_2m", "mean"),
                   precip_total=("precipitation", "sum"), rain_hours=("is_rain", "sum"),
                   extreme_hours=("is_extreme_rain", "sum")))


def run_transform(input_path=None) -> dict:
    input_path = input_path or config.STAGING_DIR / "validated.parquet"
    df = pd.read_parquet(input_path)
    impact = ImpactLog()
    clean_df = clean(df, load_locations(), impact)
    daily = daily_summary(clean_df)

    config.STAGING_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    clean_path = config.STAGING_DIR / "weather_clean.parquet"
    daily_path = config.STAGING_DIR / "weather_daily.parquet"
    clean_df.to_parquet(clean_path, index=False)
    daily.to_parquet(daily_path, index=False)
    impact.save(config.REPORTS_DIR / "cleaning_impact.csv")
    log.info("Transformasi selesai: %d baris bersih, %d baris harian", len(clean_df), len(daily))
    return {"clean_path": str(clean_path), "daily_path": str(daily_path),
            "rows_clean": len(clean_df), "rows_daily": len(daily)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    print(run_transform())