"""Fungsi task pipeline: dipanggil oleh DAG Airflow, juga bisa dijalankan lokal.

Setiap task mencatat status, jumlah baris, dan durasinya ke tabel audit.pipeline_runs.
"""
import functools
import logging
import re
from datetime import datetime, timezone

import pandas as pd

from src.analytics.train_model import run_training
from src.common import config
from src.ingestion.fetch_weather import ingest
from src.modeling import load_warehouse as wh
from src.transformation.transform import run_transform
from src.validation.validate import run_validation

log = logging.getLogger(__name__)


def _run_id(context: dict) -> str:
    raw = context.get("run_id") or datetime.now(timezone.utc).strftime("manual_%Y%m%dT%H%M%S")
    return re.sub(r"[^A-Za-z0-9_.-]", "_", raw)


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def audited(task_name: str):
    """Decorator: catat setiap eksekusi task ke audit.pipeline_runs (berhasil maupun gagal)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(**context):
            run_id, started = _run_id(context), _now()
            context = {k: v for k, v in context.items() if k != "run_id"}
            try:
                rows_in, rows_out, msg = fn(run_id=run_id, **context)
                status = "success"
                return {"rows_in": rows_in, "rows_out": rows_out, "message": msg}
            except Exception as e:
                rows_in, rows_out, msg, status = None, None, str(e)[:500], "failed"
                raise
            finally:
                try:
                    con = wh.connect()
                    wh.create_schema(con)
                    wh.log_run(con, run_id, task_name, started, rows_in, rows_out, status, msg)
                    con.close()
                except Exception as audit_err:  # audit tidak boleh menutupi error utama
                    log.warning("Gagal menulis audit: %s", audit_err)
        return wrapper
    return deco


@audited("ingest_api")
def ingest_task(run_id: str, **context):
    # path absolut agar benar walau dijalankan dari folder kerja Airflow
    written = ingest(cfg_path=str(config.CONFIG_PATH), raw_dir=str(config.RAW_DIR))
    return None, len(written), f"{len(written)} file Parquet baru/diperbarui"


@audited("validate_data")
def validate_task(run_id: str, **context):
    s = run_validation(run_id=run_id)
    return s["rows_in"], s["rows_valid"], f"{s['rows_quarantined']} baris dikarantina"


@audited("transform_data")
def transform_task(run_id: str, **context):
    r = run_transform()
    return None, r["rows_clean"], f"{r['rows_daily']} baris agregat harian"


def _clean() -> pd.DataFrame:
    return pd.read_parquet(config.STAGING_DIR / "weather_clean.parquet")


@audited("load_dimensions")
def load_dimensions_task(run_id: str, **context):
    clean = _clean()
    con = wh.connect()
    try:
        wh.create_schema(con)
        counts = wh.load_dimensions(con, clean)
    finally:
        con.close()
    return len(clean), sum(counts.values()), str(counts)


@audited("load_fact")
def load_fact_task(run_id: str, **context):
    clean = _clean()
    con = wh.connect()
    try:
        total = wh.load_fact(con, clean, run_id)
        daily = wh.build_daily_aggregate(con)
    finally:
        con.close()
    return len(clean), total, f"{daily} baris agregat harian"


@audited("dq_checks")
def dq_task(run_id: str, **context):
    con = wh.connect()
    try:
        results = wh.run_dq_checks(con)
    finally:
        con.close()
    return len(results), sum(1 for v in results.values() if v == 0), "semua DQ check lolos"


@audited("train_model")
def train_task(run_id: str, **context):
    r = run_training(run_id=run_id)
    return (r["rows"]["train"], r["rows"]["test"],
            f"F1 model {r['model']['f1']} vs baseline {r['baseline_persistence']['f1']}")


TASKS = [ingest_task, validate_task, transform_task, load_dimensions_task, load_fact_task, dq_task,
         train_task]


def run_all():
    """Jalankan seluruh pipeline secara berurutan tanpa Airflow (untuk debugging)."""
    run_id = datetime.now(timezone.utc).strftime("manual_%Y%m%dT%H%M%S")
    for task in TASKS:
        log.info(">>> %s", task.__name__)
        log.info("    %s", task(run_id=run_id))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(message)s")
    run_all()
