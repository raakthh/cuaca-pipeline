"""Simulasi kegagalan yang aman + pemulihannya.

  python -m scripts.simulate_failure corrupt   -> rusak 1 file Parquet (backup disimpan dulu)
  python -m scripts.simulate_failure recover   -> hapus file rusak & mundurkan watermark,
                                                  agar run berikutnya mengambil ulang dari API
"""
import json
import shutil
import sys
from datetime import date, timedelta

from src.common import config

CITY = "Surabaya"
BACKUP_DIR = config.DATA_DIR / "backup"


def latest_partition():
    files = sorted((config.RAW_DIR / f"location={CITY}").glob("month=*.parquet"))
    if not files:
        sys.exit(f"Tidak ada file Parquet untuk {CITY}")
    return files[-1]


def corrupt():
    target = latest_partition()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, BACKUP_DIR / f"{CITY}_{target.name}")
    target.write_bytes(b"FILE RUSAK: simulasi unduhan terpotong / disk error")
    print(f"[SIMULASI] {target.relative_to(config.BASE_DIR)} sengaja dirusak.")
    print(f"           Backup asli: {(BACKUP_DIR / f'{CITY}_{target.name}').relative_to(config.BASE_DIR)}")
    print("           Trigger DAG -> task validate_data akan gagal -> retry -> alert Discord.")


def recover():
    target = latest_partition()
    month = target.stem.split("=")[1]                       # contoh: 2026-12
    first_day = date.fromisoformat(f"{month}-01")
    target.unlink()
    wm_file = config.RAW_DIR / "_watermark.json"
    wm = json.loads(wm_file.read_text())
    old = wm.get(CITY)
    wm[CITY] = (first_day - timedelta(days=1)).isoformat()  # akhir bulan sebelumnya
    wm_file.write_text(json.dumps(wm, indent=2))
    print(f"[PEMULIHAN] File rusak {target.relative_to(config.BASE_DIR)} dihapus.")
    print(f"            Watermark {CITY}: {old} -> {wm[CITY]}")
    print("            Jalankan ulang DAG: task ingest_api akan mengambil ulang bulan ini dari API.")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "corrupt":
        corrupt()
    elif mode == "recover":
        recover()
    else:
        sys.exit("Pakai: python -m scripts.simulate_failure [corrupt|recover]")
