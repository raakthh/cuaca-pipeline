"""Pengujian DAG Airflow. Dijalankan di dalam container (Airflow tidak terpasang di venv lokal)."""
from pathlib import Path

import pytest

pytest.importorskip("airflow", reason="Airflow tidak terpasang; jalankan test ini di container Docker")

from airflow.models import DagBag  # noqa: E402

DAG_FOLDER = Path(__file__).resolve().parents[2] / "dags"
DAG_ID = "weather_pipeline"
URUTAN = ["ingest_api", "validate_data", "transform_data", "load_dimensions", "load_fact", "dq_checks",
          "train_model"]


@pytest.fixture(scope="module")
def dagbag():
    return DagBag(dag_folder=str(DAG_FOLDER), include_examples=False)


def test_dag_terbaca_tanpa_error(dagbag):
    assert dagbag.import_errors == {}
    assert DAG_ID in dagbag.dags


def test_jumlah_dan_nama_task(dagbag):
    dag = dagbag.dags[DAG_ID]
    assert sorted(t.task_id for t in dag.tasks) == sorted(URUTAN)


def test_urutan_dependensi(dagbag):
    dag = dagbag.dags[DAG_ID]
    for hulu, hilir in zip(URUTAN, URUTAN[1:]):
        assert dag.get_task(hilir).upstream_task_ids == {hulu}


def test_jadwal_retry_dan_alert(dagbag):
    dag = dagbag.dags[DAG_ID]
    assert dag.schedule_interval == "0 7 * * *"
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    for task in dag.tasks:
        assert task.retries == 2
        assert task.on_failure_callback is not None

