"""Kontrak data untuk data cuaca mentah (skema, tipe, kolom wajib, rentang nilai)."""
import pandas as pd
import pandera as pa
from pandera import Check, Column

REQUIRED_COLUMNS = [
    "time", "location_id", "temperature_2m", "relative_humidity_2m",
    "precipitation", "cloud_cover", "wind_speed_10m", "surface_pressure", "weather_code",
]

WeatherContract = pa.DataFrameSchema(
    {
        "time": Column("datetime64[ns]", nullable=False),
        "location_id": Column(int, Check.isin([1, 2, 3, 4, 5]), nullable=False),
        "temperature_2m": Column(float, Check.in_range(10, 45), nullable=False),
        "relative_humidity_2m": Column(float, Check.in_range(0, 100), nullable=False),
        "precipitation": Column(float, Check.in_range(0, 200), nullable=False),
        "cloud_cover": Column(float, Check.in_range(0, 100), nullable=True),
        "wind_speed_10m": Column(float, Check.in_range(0, 150), nullable=True),
        "surface_pressure": Column(float, Check.in_range(900, 1100), nullable=True),
        "weather_code": Column(float, Check.in_range(0, 99), nullable=True),
    },
    coerce=True,
    strict=False,
)


def check_columns(df: pd.DataFrame) -> None:
    """Schema drift: kolom wajib hilang -> seluruh batch ditolak."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Schema drift: kolom wajib hilang {missing}")