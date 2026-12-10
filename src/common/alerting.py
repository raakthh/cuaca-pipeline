"""Notifikasi kegagalan pipeline: log ERROR + webhook (Discord / Slack / dsb)."""
import logging
import os

import requests

log = logging.getLogger(__name__)


def build_message(context: dict) -> str:
    ti = context.get("task_instance")
    task_id = getattr(ti, "task_id", "?")
    dag_id = getattr(ti, "dag_id", "?")
    log_url = getattr(ti, "log_url", "-")
    return (
        ":red_circle: **PIPELINE GAGAL**\n"
        f"DAG     : {dag_id}\n"
        f"Task    : {task_id}\n"
        f"Run     : {context.get('run_id', '?')}\n"
        f"Error   : {str(context.get('exception', '-'))[:300]}\n"
        f"Log     : {log_url}"
    )


def send_webhook(message: str, url: str | None = None) -> bool:
    url = url or os.getenv("ALERT_WEBHOOK_URL")
    if not url:
        log.warning("ALERT_WEBHOOK_URL kosong, alert hanya dicatat di log")
        return False
    try:
        r = requests.post(url, json={"content": message}, timeout=10)  # format Discord
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        log.error("Gagal mengirim webhook: %s", e)
        return False


def notify_failure(context: dict) -> None:
    """Dipanggil Airflow (on_failure_callback) saat sebuah task gagal."""
    message = build_message(context)
    log.error(message)
    send_webhook(message)
