from types import SimpleNamespace

from src.common import alerting


class FakeResponse:
    def raise_for_status(self):
        pass


def test_pesan_alert_berisi_detail_kegagalan():
    ti = SimpleNamespace(task_id="validate_data", dag_id="weather_pipeline", log_url="http://log")
    msg = alerting.build_message({"task_instance": ti, "run_id": "manual__1",
                                  "exception": ValueError("File Parquet rusak")})
    for kata in ["PIPELINE GAGAL", "weather_pipeline", "validate_data", "manual__1", "File Parquet rusak"]:
        assert kata in msg


def test_webhook_dikirim_jika_url_ada(monkeypatch):
    terkirim = {}

    def fake_post(url, json, timeout):
        terkirim.update(url=url, json=json)
        return FakeResponse()

    monkeypatch.setattr(alerting.requests, "post", fake_post)
    assert alerting.send_webhook("halo", url="https://contoh.webhook/abc") is True
    assert terkirim["json"] == {"content": "halo"}


def test_tanpa_url_tidak_error(monkeypatch):
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    assert alerting.send_webhook("halo") is False
