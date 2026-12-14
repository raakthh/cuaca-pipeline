"""DAG pipeline cuaca: ingest -> validasi -> transformasi -> warehouse -> cek kualitas -> model."""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

from src import pipeline as p
from src.common.alerting import notify_failure

default_args = {
    "owner": "cuaca-pipeline",
    "retries": 2,                          # coba ulang otomatis 2x
    "retry_delay": timedelta(minutes=1),
    "retry_exponential_backoff": True,
    "on_failure_callback": notify_failure,  # kirim alert jika task akhirnya gagal
}

with DAG(
    dag_id="weather_pipeline",
    description="Pipeline data cuaca Jawa Timur (Open-Meteo) ke warehouse DuckDB",
    start_date=datetime(2026, 12, 1),
    schedule="0 7 * * *",                  # terjadwal setiap hari pukul 07:00
    catchup=False,
    max_active_runs=1,                     # cegah dua run menulis DuckDB bersamaan
    default_args=default_args,
    tags=["final-project", "cuaca"],
) as dag:
    ingest_api = PythonOperator(task_id="ingest_api", python_callable=p.ingest_task)
    validate_data = PythonOperator(task_id="validate_data", python_callable=p.validate_task)
    transform_data = PythonOperator(task_id="transform_data", python_callable=p.transform_task)
    load_dimensions = PythonOperator(task_id="load_dimensions", python_callable=p.load_dimensions_task)
    load_fact = PythonOperator(task_id="load_fact", python_callable=p.load_fact_task)
    dq_checks = PythonOperator(task_id="dq_checks", python_callable=p.dq_task)
    train_model = PythonOperator(task_id="train_model", python_callable=p.train_task)

    ingest_api >> validate_data >> transform_data >> load_dimensions >> load_fact >> dq_checks >> train_model
