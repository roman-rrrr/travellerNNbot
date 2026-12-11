"""Клиент 2GIS Places API: поиск и фильтрация мест."""
import logging
import time
from typing import Optional

import requests

from travellernn import config

logger = logging.getLogger(__name__)

CATALOG_URL = "https://catalog.api.2gis.com/3.0/items"

SKIP_KEYWORDS = [
    "школа", "дворец бракосочетания", "автомобиль", "магазин",
    "комиссионный", "пианино", "куб", "офис", "банк", "салон",
    "аптека", "ремонт", "ритуал", "похорон", "гроб", "надгроб", "кладбищ", "кремаци",
    "офис", "магазин", "услуги", "салон", "агентств", "нотариус", "юрист", "страхов", "строй", "ветеринар",
    "аптек", "тату", "медицин", "клиник", "авто", "аренда", "оптика",
    "фастфуд", "строй", "атракцион", "лабиринт", "музей иллюзий", "побег из тюрьмы"
]


def fetch_with_retries(session: requests.Session, url: str, params: dict) -> Optional[dict]:
    for attempt in range(1, config.RETRY_ATTEMPTS + 1):
        try:
            resp = session.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except requests.Timeout:
            logger.warning("⏱ Timeout on attempt %s for params=%s", attempt, params)
        except requests.RequestException as e:
            logger.warning("⚠️ HTTP error on attempt %s: %s", attempt, e)
        time.sleep(config.BACKOFF_FACTOR * attempt)
    return None


def search_places(lat: float, lon: float, plan: dict) -> list:
    all_items = []
    base_params = {"point": f"{lon},{lat}", "radius": plan['radius'], "key": config.DGIS_API_KEY}

    with requests.Session() as session:
        for query in plan['queries']:
            params = base_params.copy()
            params["q"] = query
            params["page_size"] = 10
            params["page"] = 1
            while True:
                data = fetch_with_retries(session, CATALOG_URL, params)
                if not data:
                    break
                items = data.get("result", {}).get("items", [])
                if not items:
                    break
                all_items.extend(items)
                if len(items) < 10:
                    break
                params["page"] += 1
    return all_items


def filter_items(items: list) -> list:
    return [item for item in items
            if not any(skip in item.get("name", "").lower() for skip in SKIP_KEYWORDS)]


def unique_items(items: list) -> list:
    seen = set()
    unique = []
    for i in items:
        name = i.get("name", "")
        if name not in seen:
            seen.add(name)
            unique.append(i)
        if len(unique) >= config.MAX_RESULTS:
            break
    return unique
