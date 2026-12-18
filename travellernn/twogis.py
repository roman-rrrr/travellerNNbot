"""Клиент 2GIS Places API: поиск и фильтрация мест."""
import logging
import re
import time
from typing import Optional

import requests

from travellernn import config

logger = logging.getLogger(__name__)

CATALOG_URL = "https://catalog.api.2gis.com/3.0/items"

# Подстроки в названии, по которым место считается нетуристическим.
# Было "авто" (вырезало Автозаводский парк) и "куб" (вырезало "Кубань...") -> теперь точнее.
SKIP_KEYWORDS = [
    "школа", "дворец бракосочетания", "автомобиль", "автосалон", "автосервис", "автомойк", "автозапчаст",
    "автошкол", "автоцентр", "магазин", "комиссионный", "пианино", "офис", "банк", "салон",
    "аптека", "аптек", "ремонт", "ритуал", "похорон", "гроб", "надгроб", "кладбищ", "кремаци",
    "услуги", "агентств", "нотариус", "юрист", "страхов", "строй", "ветеринар",
    "тату", "медицин", "клиник", "аренда", "оптика",
    "фастфуд", "атракцион", "лабиринт", "музей иллюзий", "побег из тюрьмы",
    "экскурсия", "экскурсии", "мастер-класс", "квест", "турагентство"
]
SKIP_WORDS_RE = re.compile(r"\bкуб\b")
RETAIL = re.compile(r"магазин|торговый центр|бутик|кроссово?к|обув[ьи]|продажа|одежд[аы]|шоурум|салон красоты")
SIGHTS = re.compile(r"музе|картинн|выставочн|достопримечательн|памятник|смотров")

PAGE_SIZE = 10  # демо-ключ 2GIS: максимум 10; платный ключ: до 50
MAX_PAGES = 3   # демо-ключ 2GIS: максимум 5 страниц
MIN_RADIUS, MAX_RADIUS = 200, 5000
FIELDS = "items.point,items.rubrics"


def walk_url(from_lat: float, from_lon: float, to_lat: float, to_lon: float) -> str:
    """Ссылка 2ГИС: пеший маршрут между двумя точками (формат lon,lat из документации 2ГИС)."""
    return (f"https://2gis.ru/n_novgorod/routeSearch/rsType/pedestrian/"
            f"from/{from_lon},{from_lat}/to/{to_lon},{to_lat}")


def fetch_with_retries(session: requests.Session, url: str, params: dict) -> Optional[dict]:
    for attempt in range(1, config.RETRY_ATTEMPTS + 1):
        try:
            resp = session.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except requests.Timeout:
            logger.warning("2GIS timeout on attempt %s", attempt)
        except requests.RequestException as e:
            logger.warning("2GIS request failed on attempt %s: %s", attempt, type(e).__name__)
        time.sleep(config.BACKOFF_FACTOR * attempt)
    return None


def safe_radius(value) -> int:
    """Радиус от модели не доверяем: число в разумных пределах, иначе RADIUS из настроек."""
    try:
        radius = int(float(value))
    except (TypeError, ValueError):
        return config.RADIUS
    return max(MIN_RADIUS, min(MAX_RADIUS, radius))


def search_places(lat: float, lon: float, plan: dict) -> list:
    batches = []
    base_params = {
        "point": f"{lon},{lat}",
        "radius": safe_radius(plan.get('radius')),
        "key": config.DGIS_API_KEY,
        "fields": FIELDS,
        "page_size": PAGE_SIZE,
    }

    with requests.Session() as session:
        for query in plan['queries']:
            batch = []
            batches.append(batch)
            params = base_params.copy()
            params["q"] = query
            params["page"] = 1
            while params["page"] <= MAX_PAGES:
                data = fetch_with_retries(session, CATALOG_URL, params)
                if data is None and "fields" in params:
                    # на случай, если ключу недоступны доп. поля: повторяем без них
                    base_params.pop("fields", None)
                    params.pop("fields", None)
                    data = fetch_with_retries(session, CATALOG_URL, params)
                if not data:
                    break
                items = (data.get("result") or {}).get("items") or []
                if not items:
                    break
                batch.extend(items)
                if len(items) < PAGE_SIZE:
                    break
                params["page"] += 1
    # До отсечения MAX_RESULTS даём шанс каждой теме, включая последнюю.
    return [batch[i] for i in range(max(map(len, batches), default=0))
            for batch in batches if i < len(batch)]


def filter_items(items: list) -> list:
    result = []
    for item in items:
        name = (item.get("name") or "").lower()
        rubrics = " ".join(r.get("name") or "" for r in item.get("rubrics") or [] if isinstance(r, dict)).lower()
        if RETAIL.search(name + " " + rubrics) and not SIGHTS.search(rubrics):
            continue
        if any(skip in name for skip in SKIP_KEYWORDS) or SKIP_WORDS_RE.search(name):
            continue
        result.append(item)
    return result


def unique_items(items: list) -> list:
    """Убираем дубли по id объекта (одно место приходит по нескольким запросам)."""
    seen = set()
    unique = []
    for i in items:
        key = i.get("id") or i.get("name", "")
        if key not in seen:
            seen.add(key)
            unique.append(i)
        if len(unique) >= config.MAX_RESULTS:
            break
    return unique
