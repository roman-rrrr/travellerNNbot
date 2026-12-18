"""Справка о местах из русской Википедии: проверяемые факты для промпта.

Бесплатно, ключ не нужен. Любая ошибка сети даёт пустую справку, бот продолжает работать без неё.
"""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List

import requests

from travellernn import config

logger = logging.getLogger(__name__)

API_URL = "https://ru.wikipedia.org/w/api.php"
TAVILY_URL = "https://api.tavily.com/search"
# Заголовки HTTP кодируются в latin-1, поэтому только ASCII (кириллица здесь ломала каждый запрос)
HEADERS = {"User-Agent": "travellerNNbot/1.0 (educational Telegram bot)"}
CITY = "Нижний Новгород"
TIMEOUT = 5
TAVILY_TIMEOUT = 10
MAX_CHARS = 700
WORKERS = 4
# Общие слова (первые 5 букв): по ним статью не сопоставляем, иначе «Парк Победы» подойдёт к любому парку
GENERIC = {"парк", "сквер", "музей", "храм", "площа", "памят", "улица", "имени", "собор", "церко", "набер",
           "отдел", "бульв", "театр", "галер", "центр", "усадь", "аллея", "лестн"}


def _stems(text: str) -> set:
    return {w[:5] for w in re.findall(r"[а-яёa-z0-9]+", text.lower()) if len(w) >= 4}


def _trim(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= MAX_CHARS:
        return text
    cut = text[:MAX_CHARS]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 200 else cut.rstrip() + "…"


def wiki_lookup(name: str) -> str:
    """Вводная часть статьи Википедии о месте или пустая строка, если надёжной статьи нет."""
    main = name.split(",")[0].strip()
    wanted = _stems(main) - GENERIC
    if not wanted:
        return ""
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{main} {CITY}",
        "gsrlimit": 3, "prop": "extracts", "exintro": 1, "explaintext": 1, "exchars": MAX_CHARS + 300,
        "redirects": 1,
    }
    try:
        resp = requests.get(API_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        pages = (resp.json().get("query") or {}).get("pages") or {}
        for page in sorted(pages.values(), key=lambda p: p.get("index", 99)):
            title = page.get("title") or ""
            extract = page.get("extract") or ""
            if not extract or not (_stems(title) & wanted):
                continue
            if not re.search(r"нижн|нижегород", f"{title} {extract}".lower()):
                continue  # одноимённый объект в другом городе
            return _trim(extract)
    except Exception as e:
        logger.warning("⚠️ Wikipedia lookup failed for %r: %s", name, e)
    return ""


def tavily_lookup(name: str) -> str:
    """Выдержки из веб-поиска Tavily (нужен TAVILY_API_KEY). Берём только страницы, где есть название места."""
    if not config.TAVILY_API_KEY:
        return ""
    main = name.split(",")[0].strip()
    wanted = _stems(main) - GENERIC
    if not wanted:
        return ""
    payload = {"query": f"{main} {CITY} что это за место, история", "search_depth": "basic",
               "max_results": 3, "include_answer": False}
    try:
        resp = requests.post(TAVILY_URL, json=payload, timeout=TAVILY_TIMEOUT,
                             headers={"Authorization": f"Bearer {config.TAVILY_API_KEY}"})
        resp.raise_for_status()
        snippets = []
        for item in (resp.json().get("results") or [])[:3]:
            content = (item.get("content") or "").strip()
            haystack = f"{item.get('title') or ''} {content}"
            if content and _stems(haystack) & wanted and re.search(r"нижн|нижегород", haystack.lower()):
                snippets.append(content)
        return _trim(" ".join(snippets[:2]))
    except Exception as e:
        logger.warning("⚠️ Tavily lookup failed for %r: %s", name, e)
    return ""


def lookup(name: str) -> str:
    """Сначала Википедия, при её отсутствии веб-поиск (если задан ключ)."""
    return wiki_lookup(name) or tavily_lookup(name)


def fetch_facts(names: List[str]) -> Dict[str, str]:
    unique = list(dict.fromkeys(names))
    if not unique:
        return {}
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return dict(zip(unique, pool.map(lookup, unique)))
    except Exception:
        logger.exception("❌ Facts lookup failed")
        return {}


def attach_facts(stops: List[dict]) -> None:
    """Кладёт справку в каждую остановку (поле facts, может быть пустым)."""
    facts = fetch_facts([s["name"] for s in stops])
    for s in stops:
        s["facts"] = facts.get(s["name"], "")
