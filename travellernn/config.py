"""Конфигурация: переменные окружения и константы."""
import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DGIS_API_KEY = os.getenv("DGIS_API_KEY")
# API-ключ AI Studio (aistudio.giga.chat/api-keys): постоянный ключ, OAuth не нужен
GIGACHAT_API_KEY = os.getenv("GIGACHAT_API_KEY", "").strip()
# Authorization Key из кабинета GigaChat API (base64 от client_id:client_secret)
GIGACHAT_AUTH_KEY = os.getenv("GIGACHAT_AUTH_KEY", "").strip()
# Старый OAuth-способ (ИП/юрлица), нужен только если нет GIGACHAT_API_KEY. Если нет GIGACHAT_AUTH_KEY,
# ключ собирается из client_id и client_secret
GIGACHAT_CLIENT_ID = os.getenv("GIGACHAT_CLIENT_ID")
GIGACHAT_CLIENT_SECRET = os.getenv("GIGACHAT_CLIENT_SECRET")
RADIUS = int(os.getenv("RADIUS", "1500"))
# Необязательно: поиск через Tavily перед обращением к Википедии
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
LOG_ROUTE_FACTS = os.getenv("LOG_ROUTE_FACTS", "1").strip().lower() in {"1", "true", "yes"}
# Адрес API: AI Studio (ключ API) или api.giga.chat (OAuth; старый gigachat.devices.sberbank.ru отключается 25.12.2026)
GIGACHAT_API_URL = os.getenv(
    "GIGACHAT_API_URL",
    "https://api.aistudio.giga.chat/v1" if GIGACHAT_API_KEY else "https://api.giga.chat/v1").rstrip("/")
GIGACHAT_AUTH_URL = os.getenv("GIGACHAT_AUTH_URL", "https://ngw.devices.sberbank.ru:9443/api/v2/oauth")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
# Модели AI Studio: GigaChat-4-37B-A4B (быстрее), GigaChat-4-708B-A41B (сильнее), GigaChat-3.5-Omni-435B-A28B
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-4-708B-A41B" if GIGACHAT_API_KEY else "GigaChat-2-Max")
# Путь к корневому сертификату НУЦ Минцифры (.pem), если сервер им подписан
GIGACHAT_CA_BUNDLE = os.getenv("GIGACHAT_CA_BUNDLE", "")
# Проверка TLS: true/false. Пусто = true для ключа API, false для старого OAuth-варианта (как было раньше)
GIGACHAT_VERIFY_SSL = os.getenv("GIGACHAT_VERIFY_SSL", "").strip().lower()
REQUEST_TIMEOUT = 10
GIGACHAT_TIMEOUT = 30
MAX_RESULTS = 50
MAX_GIGACHAT_PLACES = 20
RETRY_ATTEMPTS = 3
BACKOFF_FACTOR = 0.5
TG_MSG_LIMIT = 3000


def validate_config() -> None:
    has_gigachat_key = GIGACHAT_API_KEY or GIGACHAT_AUTH_KEY or (GIGACHAT_CLIENT_ID and GIGACHAT_CLIENT_SECRET)
    if not BOT_TOKEN or not DGIS_API_KEY or not has_gigachat_key:
        raise SystemExit(
            "Missing environment variables: set BOT_TOKEN, DGIS_API_KEY "
            "and GIGACHAT_API_KEY (or the old GIGACHAT_AUTH_KEY / GIGACHAT_CLIENT_ID + GIGACHAT_CLIENT_SECRET)")
