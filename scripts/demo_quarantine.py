"""Demo karantina: salin data mentah ke folder sementara, sisipkan baris rusak, lalu validasi.

Data mentah asli TIDAK diubah.
"""
import logging
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from src.common import config
from src.validation.validate import run_validation

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")

tmp = Path(tempfile.mkdtemp()) / "raw"
# hasil validasi demo ditulis ke folder sementara agar staging & laporan asli tidak tertimpa
config.STAGING_DIR = tmp.parent / "staging"
config.REPORTS_DIR = tmp.parent / "reports"
shutil.copytree(config.RAW_DIR, tmp)
target = sorted((tmp / "location=Surabaya").glob("*.parquet"))[0]
df = pd.read_parquet(target)
df.loc[0, "relative_humidity_2m"] = 150      # kelembapan > 100%
df.loc[1, "temperature_2m"] = 70             # suhu tidak masuk akal
df.loc[2, "precipitation"] = -3              # curah hujan negatif
df.loc[3, "time"] = "bukan-tanggal"          # format waktu rusak
df = pd.concat([df, df.iloc[[10]]])          # baris duplikat
df.to_parquet(target, index=False)
print(f"5 baris rusak disisipkan ke salinan {target.name} (Surabaya)\n")

summary = run_validation(run_id="demo_karantina", raw_dir=tmp)
q = pd.read_parquet(summary["quarantine_path"])
pd.set_option("display.max_colwidth", 80)
print("\nIsi file karantina:")
print(q[["time", "location_id", "relative_humidity_2m", "temperature_2m", "precipitation", "reject_reason"]])
shutil.rmtree(tmp.parent)
