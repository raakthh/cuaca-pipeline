import pandas as pd

from src.transformation.transform import ImpactLog, clean, daily_summary
from src.validation.validate import split_valid_invalid

LOC = pd.DataFrame({"location_id": [1, 4], "city": ["Surabaya", "Malang"],
                    "terrain": ["dataran rendah/pesisir", "dataran tinggi"]})


def _clean(raw_df):
    valid, _ = split_valid_invalid(raw_df)
    return clean(valid, LOC, ImpactLog())


def test_ambang_hujan(raw_df):
    raw_df.loc[1, "precipitation"] = 0.3   # gerimis tipis
    out = _clean(raw_df)
    assert out.loc[0, "is_rain"]           # 1.0 mm -> hujan
    assert not out.loc[1, "is_rain"]       # 0.3 mm -> bukan hujan


def test_target_tidak_bocor_antar_kota(raw_df):
    out = _clean(raw_df)
    last_per_city = out.groupby("location_id").tail(1)
    assert last_per_city["rain_next_hour"].isna().all()


def test_target_sama_dengan_jam_berikutnya(raw_df):
    out = _clean(raw_df)
    sby = out[out.location_id == 1].reset_index(drop=True)
    assert sby.loc[5, "rain_next_hour"] == float(sby.loc[6, "is_rain"])


def test_interpolasi_mengisi_celah_pendek(raw_df):
    valid, _ = split_valid_invalid(raw_df)
    valid.loc[2, "temperature_2m"] = None
    out = clean(valid, LOC, ImpactLog())
    assert out["temperature_2m"].notna().all()


def test_agregasi_harian(raw_df):
    daily = daily_summary(_clean(raw_df))
    assert len(daily) == 2                       # 2 kota x 1 hari
    assert (daily["rain_hours"] == 4).all()      # jam 0, 6, 12, 18