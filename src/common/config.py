"""Lokasi folder dan parameter pipeline yang dipakai bersama."""
import os
from pathlib import Path

BASE_DIR = Path(os.getenv("PIPELINE_HOME", Path(__file__).resolve().parents[2]))
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
STAGING_DIR = DATA_DIR / "staging"
QUARANTINE_DIR = DATA_DIR / "quarantine"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
REPORTS_DIR = BASE_DIR / "reports"
CONFIG_PATH = BASE_DIR / "config" / "locations.yaml"
DUCKDB_PATH = Path(os.getenv("DUCKDB_PATH", WAREHOUSE_DIR / "cuaca.duckdb"))

MAX_QUARANTINE_RATIO = 0.20   
RAIN_THRESHOLD_MM = 0.5       