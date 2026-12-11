"""Конфигурация: переменные окружения и константы."""
import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DGIS_API_KEY = os.getenv("DGIS_API_KEY")
GIGACHAT_CLIENT_ID = os.getenv("GIGACHAT_CLIENT_ID")
GIGACHAT_CLIENT_SECRET = os.getenv("GIGACHAT_CLIENT_SECRET")
RADIUS = int(os.getenv("RADIUS", "1500"))
# GigaChat: целевой адрес API с 17.07.2026 (старый gigachat.devices.sberbank.ru отключается 25.12.2026)
GIGACHAT_API_URL = os.getenv("GIGACHAT_API_URL", "https://api.giga.chat/v1").rstrip("/")
GIGACHAT_AUTH_URL = os.getenv("GIGACHAT_AUTH_URL", "https://ngw.devices.sberbank.ru:9443/api/v2/oauth")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-2-Max")
# Путь к корневому сертификату НУЦ Минцифры (.pem). Если не задан, проверка TLS отключена, как раньше.
GIGACHAT_CA_BUNDLE = os.getenv("GIGACHAT_CA_BUNDLE", "")
REQUEST_TIMEOUT = 10
GIGACHAT_TIMEOUT = 30
MAX_RESULTS = 50
MAX_GIGACHAT_PLACES = 20
RETRY_ATTEMPTS = 3
BACKOFF_FACTOR = 0.5
TG_MSG_LIMIT = 3000


def validate_config() -> None:
    if not BOT_TOKEN or not DGIS_API_KEY or not GIGACHAT_CLIENT_ID or not GIGACHAT_CLIENT_SECRET:
        raise SystemExit(
            "Missing environment variables: set BOT_TOKEN, DGIS_API_KEY, "
            "GIGACHAT_CLIENT_ID, and GIGACHAT_CLIENT_SECRET")
