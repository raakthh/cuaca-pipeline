import pandas as pd
import pytest

from src.validation.validate import read_raw


def _tulis(path, n):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"time": ["2024-01-01T00:00"] * n, "location_id": [1] * n}).to_parquet(path, index=False)


def test_read_raw_menggabungkan_semua_partisi(tmp_path):
    _tulis(tmp_path / "location=A" / "month=2024-01.parquet", 3)
    _tulis(tmp_path / "location=B" / "month=2024-01.parquet", 2)
    df = read_raw(tmp_path)
    assert len(df) == 5
    assert "source_file" in df.columns


def test_read_raw_menyebut_file_yang_rusak(tmp_path):
    _tulis(tmp_path / "location=A" / "month=2024-01.parquet", 3)
    rusak = tmp_path / "location=B" / "month=2024-02.parquet"
    rusak.parent.mkdir(parents=True)
    rusak.write_bytes(b"bukan parquet")
    with pytest.raises(ValueError, match="location=B/month=2024-02.parquet"):
        read_raw(tmp_path)
