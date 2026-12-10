"""Pengujian otomatis aturan kualitas data (kontrak)."""
import pandas as pd
import pytest

from src.validation.validate import split_valid_invalid


def test_data_bersih_lolos_semua(raw_df):
    valid, invalid = split_valid_invalid(raw_df)
    assert len(valid) == len(raw_df)
    assert invalid.empty


@pytest.mark.parametrize("kolom,nilai", [
    ("relative_humidity_2m", 150),   # kelembapan > 100%
    ("temperature_2m", 70.0),        # suhu tidak masuk akal
    ("precipitation", -3.0),         # curah hujan negatif
    ("surface_pressure", 500.0),     # tekanan di luar rentang
    ("location_id", 9),              # kota tidak dikenal
])
def test_nilai_di_luar_rentang_dikarantina(raw_df, kolom, nilai):
    raw_df.loc[0, kolom] = nilai
    valid, invalid = split_valid_invalid(raw_df)
    assert list(invalid.index) == [0]
    assert kolom in invalid.loc[0, "reject_reason"]
    assert len(valid) == len(raw_df) - 1


def test_waktu_tidak_valid_dikarantina(raw_df):
    raw_df.loc[3, "time"] = "bukan-tanggal"
    _, invalid = split_valid_invalid(raw_df)
    assert "time" in invalid.loc[3, "reject_reason"]


def test_duplikat_hanya_salinan_lama_dikarantina(raw_df):
    df = pd.concat([raw_df, raw_df.iloc[[5]]], ignore_index=True)
    valid, invalid = split_valid_invalid(df)
    assert len(invalid) == 1
    assert "duplikat" in invalid.iloc[0]["reject_reason"]
    assert len(valid) == len(raw_df)


def test_kolom_wajib_hilang_ditolak(raw_df):
    with pytest.raises(ValueError, match="Schema drift"):
        split_valid_invalid(raw_df.drop(columns=["precipitation"]))
