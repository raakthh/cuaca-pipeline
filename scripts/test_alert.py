"""Kirim pesan uji ke webhook untuk memastikan alert berfungsi."""
from dotenv import load_dotenv

from src.common.alerting import send_webhook

load_dotenv()
ok = send_webhook(":white_check_mark: Tes alert dari cuaca-pipeline berhasil terkirim.")
print("Terkirim ke webhook" if ok else "Gagal kirim / ALERT_WEBHOOK_URL kosong")
