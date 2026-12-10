import duckdb
import pandas as pd
import pytest

from src.modeling.load_warehouse import build_dim_time, run_load
from src.transformation.transform import ImpactLog, clean
from src.validation.validate import split_valid_invalid

LOC = pd.DataFrame({"location_id": [1, 4], "city": ["Surabaya", "Malang"],
                    "terrain": ["dataran rendah/pesisir", "dataran tinggi"]})


@pytest.fixture
def clean_file(raw_df, tmp_path):
    valid, _ = split_valid_invalid(raw_df)
    path = tmp_path / "weather_clean.parquet"
    clean(valid, LOC, ImpactLog()).to_parquet(path, index=False)
    return path


def _count(db, sql):
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql).fetchone()[0]
    finally:
        con.close()


def test_load_mengisi_star_schema(clean_file, tmp_path):
    db = tmp_path / "test.duckdb"
    result = run_load(run_id="t1", clean_path=clean_file, db_path=db)
    assert result["fact_rows"] == 48                      # 2 kota x 24 jam
    assert result["daily_rows"] == 2                      # 2 kota x 1 hari
    assert all(v == 0 for v in result["dq"].values())     # semua DQ check lolos
    assert _count(db, "SELECT COUNT(*) FROM mart.dim_time") == 24


def test_load_idempotent(clean_file, tmp_path):
    db = tmp_path / "test.duckdb"
    run_load(run_id="r1", clean_path=clean_file, db_path=db)
    run_load(run_id="r2", clean_path=clean_file, db_path=db)   # dijalankan ulang
    assert _count(db, "SELECT COUNT(*) FROM mart.fact_weather_hourly") == 48
    assert _count(db, "SELECT COUNT(*) FROM mart.dim_date") == 1
    assert _count(db, "SELECT COUNT(*) FROM audit.pipeline_runs WHERE status = 'success'") == 2


def test_dim_time_jam_komuter():
    t = build_dim_time()
    assert t.loc[t.is_commute_morning, "time_key"].tolist() == [6, 7, 8]
    assert t.loc[t.is_commute_evening, "time_key"].tolist() == [16, 17, 18]
