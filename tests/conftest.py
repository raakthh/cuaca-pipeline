import pandas as pd
import pytest


@pytest.fixture
def raw_df():
    """24 jam data mentah untuk 2 kota, format sama seperti hasil ingestion."""
    t = pd.date_range("2024-01-01", periods=24, freq="h").strftime("%Y-%m-%dT%H:%M")
    rows = []
    for loc in (1, 4):
        for i, ts in enumerate(t):
            rows.append({"time": ts, "location_id": loc, "temperature_2m": 27.0 + i * 0.1,
                         "relative_humidity_2m": 80, "precipitation": 1.0 if i % 6 == 0 else 0.0,
                         "cloud_cover": 50, "wind_speed_10m": 5.0, "surface_pressure": 1008.0,
                         "weather_code": 3})
    return pd.DataFrame(rows)
