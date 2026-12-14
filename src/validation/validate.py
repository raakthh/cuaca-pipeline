"""Validasi data mentah terhadap kontrak; baris invalid dikarantina beserta alasannya."""
import json
import logging
import uuid
from datetime import datetime, timezone

import pandas as pd
import pandera as pa

from src.common import config
from src.validation.contract import WeatherContract, check_columns

log = logging.getLogger(__name__)


class QualityGateError(Exception):
    """Dilempar jika porsi data invalid melebihi ambang batas."""


def read_raw(raw_dir=config.RAW_DIR) -> pd.DataFrame:
    files = sorted(raw_dir.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"Tidak ada file Parquet di {raw_dir}")
        parts = []
    for f in files:
        try:
            parts.append(pd.read_parquet(f).assign(source_file=f.name))
        except Exception as e:  # file rusak / terpotong -> sebutkan file mana
            raise ValueError(f"File Parquet rusak: {f.parent.name}/{f.name} ({type(e).__name__})") from e
    df = pd.concat(parts, ignore_index=True)
    log.info("Membaca %d file, %d baris", len(files), len(df))
    return df


def split_valid_invalid(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Kembalikan (valid, invalid). Invalid berisi kolom reject_reason."""
    check_columns(df)
    df = df.reset_index(drop=True)
    # konversi tipe dulu; nilai yang tidak bisa dikonversi menjadi NaN/NaT lalu tertangkap kontrak
    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    for c in ["temperature_2m", "relative_humidity_2m", "precipitation", "cloud_cover",
              "wind_speed_10m", "surface_pressure", "weather_code"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    df["location_id"] = pd.to_numeric(df["location_id"], errors="coerce").fillna(-1).astype(int)

    reasons = {}
    # aturan 1: kunci (time, location_id) harus unik -> salinan yang lebih lama dikarantina
    dup = df.duplicated(subset=["time", "location_id"], keep="last") & df["time"].notna()
    for i in df.index[dup]:
        reasons.setdefault(i, []).append("duplikat (time, location_id)")

    # aturan 2: tipe, kolom wajib, rentang nilai sesuai kontrak
    try:
        WeatherContract.validate(df, lazy=True)
    except pa.errors.SchemaErrors as err:
        fc = err.failure_cases.dropna(subset=["index"])
        for i, col, chk, val in zip(fc["index"].astype(int), fc["column"], fc["check"], fc["failure_case"]):
            reasons.setdefault(i, []).append(f"{col} gagal {chk} (nilai={val})")

    if not reasons:
        return df, df.iloc[0:0].assign(reject_reason=pd.Series(dtype=str))
    idx = sorted(reasons)
    invalid = df.loc[idx].assign(reject_reason=["; ".join(sorted(set(reasons[i]))) for i in idx])
    return df.drop(index=idx), invalid


def run_validation(run_id: str | None = None, raw_dir=config.RAW_DIR,
                   max_ratio: float = config.MAX_QUARANTINE_RATIO) -> dict:
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:6]
    df = read_raw(raw_dir)
    valid, invalid = split_valid_invalid(df)

    config.STAGING_DIR.mkdir(parents=True, exist_ok=True)
    config.QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    valid_path = config.STAGING_DIR / "validated.parquet"
    valid.to_parquet(valid_path, index=False)  # overwrite -> idempotent

    q_path = None
    if len(invalid):
        q_path = config.QUARANTINE_DIR / f"run_{run_id}.parquet"
        invalid.assign(run_id=run_id, quarantined_at=pd.Timestamp.now(tz="UTC")).to_parquet(q_path, index=False)

    ratio = len(invalid) / len(df)
    summary = {
        "run_id": run_id,
        "rows_in": len(df),
        "rows_valid": len(valid),
        "rows_quarantined": len(invalid),
        "quarantine_ratio": round(ratio, 4),
        "top_reasons": invalid["reject_reason"].str.split(" \\(").str[0].value_counts().head(5).to_dict()
        if len(invalid) else {},
        "valid_path": str(valid_path),
        "quarantine_path": str(q_path) if q_path else None,
    }
    (config.REPORTS_DIR).mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2))
    log.info("Validasi: %d masuk, %d valid, %d dikarantina (%.2f%%)",
             len(df), len(valid), len(invalid), ratio * 100)

    if ratio > max_ratio:
        raise QualityGateError(
            f"Quality gate gagal: {ratio:.1%} baris invalid (batas {max_ratio:.0%}). "
            f"Lihat {q_path}")
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    print(json.dumps(run_validation(), indent=2))