"""Ingestion data cuaca per jam dari Open-Meteo Historical Weather API.

- Diambil per kota per bulan (chunking, berfungsi seperti pagination)
- Retry dengan exponential backoff untuk timeout / error jaringan / HTTP 429
- Watermark per kota: run berikutnya hanya mengambil data baru
- Partisi ditulis overwrite per bulan -> idempotent (aman dijalankan ulang)
"""
import argparse
import json
import logging
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import yaml

log = logging.getLogger(__name__)
API = "https://archive-api.open-meteo.com/v1/archive"


SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "cuaca-pipeline/1.0 (tugas kuliah)"})


def fetch_with_retry(params: dict, retries: int = 6, timeout: int = 30) -> dict:
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.get(API, params=params, timeout=timeout)
            if r.status_code == 429:
                raise requests.HTTPError("429 rate limited")
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            wait = min(2 ** attempt, 60)
            log.warning("Gagal (%s) percobaan %d/%d, tunggu %ds", e, attempt, retries, wait)
            time.sleep(wait)
    raise RuntimeError(f"API gagal setelah {retries} percobaan")


def month_chunks(start: date, end: date):
    """Pecah rentang tanggal menjadi potongan per bulan."""
    cur = start.replace(day=1)
    while cur <= end:
        nxt = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield max(cur, start), min(nxt - timedelta(days=1), end)
        cur = nxt


def ingest(cfg_path: str = "config/locations.yaml", raw_dir: str = "data/raw",
           end: date | None = None) -> list[str]:
    cfg = yaml.safe_load(Path(cfg_path).read_text())
    raw = Path(raw_dir)
    raw.mkdir(parents=True, exist_ok=True)
    wm_file = raw / "_watermark.json"
    wm = json.loads(wm_file.read_text()) if wm_file.exists() else {}
    end = end or date.today() - timedelta(days=6)  # data arsip tertunda beberapa hari

    written = []
    for loc in cfg["locations"]:
        last = wm.get(loc["name"])
        if last:
            if date.fromisoformat(last) >= end:
                log.info("%s sudah up to date (watermark %s), skip", loc["name"], last)
                continue
            # mulai dari awal bulan watermark, supaya partisi bulan itu ditulis ulang utuh
            start = (date.fromisoformat(last) + timedelta(days=1)).replace(day=1)
        else:
            start = date.fromisoformat(cfg["start_date"])

        for s, e in month_chunks(start, end):
            data = fetch_with_retry({
                "latitude": loc["lat"], "longitude": loc["lon"],
                "start_date": s.isoformat(), "end_date": e.isoformat(),
                "hourly": ",".join(cfg["hourly_vars"]),
                "timezone": "Asia/Jakarta",
            })
            df = pd.DataFrame(data["hourly"])
            df["location_id"] = loc["id"]
            df["ingested_at"] = pd.Timestamp.now(tz="UTC")

            out = raw / f"location={loc['name']}" / f"month={s:%Y-%m}.parquet"
            out.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(out, index=False)  # overwrite = idempotent
            written.append(str(out))
            log.info("Tulis %s (%d baris)", out, len(df))

            wm[loc["name"]] = e.isoformat()
            wm_file.write_text(json.dumps(wm, indent=2))  # simpan tiap chunk
            time.sleep(1.5)  # jeda agar tidak membebani API

    log.info("Selesai, %d file baru/diperbarui", len(written))
    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", help="tanggal akhir YYYY-MM-DD (opsional)")
    args = ap.parse_args()
    ingest(end=date.fromisoformat(args.end) if args.end else None)