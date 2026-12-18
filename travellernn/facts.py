"""Справки о местах из Tavily Search с резервным поиском в русской Википедии."""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import Dict, List

import requests

from travellernn import config
from travellernn.audit import trace

logger = logging.getLogger(__name__)

API_URL = "https://ru.wikipedia.org/w/api.php"
TAVILY_URL = "https://api.tavily.com/search"
# Заголовки HTTP кодируются в latin-1, поэтому только ASCII (кириллица здесь ломала каждый запрос)
HEADERS = {"User-Agent": "travellerNNbot/1.0 (educational Telegram bot)"}
CITY = "Нижний Новгород"
TIMEOUT = 5
TAVILY_TIMEOUT = 10
MAX_CHARS = 2000
WORKERS = 4
# Общие слова (первые 5 букв): по ним статью не сопоставляем, иначе «Парк Победы» подойдёт к любому парку
GENERIC = {"парк", "сквер", "музей", "храм", "площа", "памят", "улица", "имени", "собор", "церко", "набер",
           "отдел", "бульв", "театр", "галер", "центр", "усадь", "аллея", "лестн"}


def _stems(text: str) -> set:
    return {w[:5] for w in re.findall(r"[а-яёa-z0-9]+", text.lower().replace("ё", "е")) if len(w) >= 4}


def _terms(main: str) -> set:
    words = _stems(main) - GENERIC
    if not words and len(re.findall(r"\b[а-яёa-z]{2,3}\b", main.lower())) >= 2:
        return {main.lower()}
    return words


def clean_excerpt(text: str) -> str:
    """Убираем рекламу и склеенные поля карточек, сохраняя связные абзацы."""
    text = re.sub(r"<[^>]+>|\[\.\.\.\]|#{1,6}\s*", " ", text)
    text = re.sub(r"\b\d{1,2}°[^\n]{0,90}?в\.\s*д\.(?:HGЯO)?", " ", text)
    text = re.sub(r"(?:Статус Объект культурного|Рег\. №)[^\n]*", " ", text)
    text = re.sub(r"\b(Тип|Город)(?=[А-ЯЁ])", r"\1 ", text)
    text = re.sub(r"(\d)(?=годы\b)", r"\1 ", text)
    lines = []
    for line in text.splitlines():
        if re.search(r"написать менеджеру|купить кроссовки|добавить в корзину|заказать экскурсию|политика конфиденциальности", line, re.I):
            continue
        line = " ".join(line.split())
        if line and line not in lines:
            lines.append(line)
    return " ".join(lines)


def _trim(text: str, limit: int = MAX_CHARS) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 200 else cut.rstrip() + "…"


def wiki_lookup(name: str) -> str:
    """Вводная часть статьи Википедии о месте или пустая строка, если надёжной статьи нет."""
    main = name.split(",")[0].strip()
    wanted = _terms(main)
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
            if not extract or not (_stems(title) & wanted or main.lower() in title.lower()):
                continue
            if not re.search(r"нижн|нижегород", f"{title} {extract}".lower()):
                continue  # одноимённый объект в другом городе
            text = _trim(extract)
            trace("Wikipedia", place=name, title=title, text=text)
            return text
    except Exception as e:
        logger.warning("⚠️ Wikipedia lookup failed for %r: %s", name, e)
    return ""


def _matches(main, wanted, text, museum):
    normalized = text.lower().replace("ё", "е")
    if not re.search(r"нижн\w*\s+новгород|нижегород", normalized):
        return False
    if museum and not re.search(r"музе|экспозиц|выставочн|усадьб", normalized):
        return False
    hits = wanted & _stems(text)
    return main.lower().replace("ё", "е") in normalized or len(hits) >= min(2, len(wanted))


def tavily_lookup(name: str, stop=None) -> str:
    """Выдержки из веб-поиска Tavily (нужен TAVILY_API_KEY). Берём только страницы, где есть название места."""
    if not config.TAVILY_API_KEY:
        trace("Tavily", place=name, status="no_key")
        return ""
    main = name.split(",")[0].strip()
    wanted = _terms(main)
    if not wanted:
        trace("Tavily", place=name, status="generic_name")
        return ""
    address = (stop or {}).get("address", "")
    museum = "музе" in (name + " " + (stop or {}).get("rubric", "")).lower()
    subject = "музей экспозиция" if museum else "история достопримечательности"
    payload = {"query": f'"{main}" {CITY} {address} {subject}'[:390], "search_depth": "basic",
               "max_results": 5, "include_answer": False}
    try:
        resp = requests.post(TAVILY_URL, json=payload, timeout=TAVILY_TIMEOUT,
                             headers={"Authorization": f"Bearer {config.TAVILY_API_KEY}"})
        resp.raise_for_status()
        snippets = []
        results = (resp.json().get("results") or [])[:5]
        for item in results:
            raw = (item.get("content") or "").strip()
            content = clean_excerpt(raw)
            haystack = f"{item.get('title') or ''} {content}"
            match = bool(content and _matches(main, wanted, haystack, museum))
            url = (item.get("url") or "").split("#")[0]
            trace("Tavily.result", place=name, title=item.get("title"),
                  url=(item.get("url") or "").split("?")[0].split("#")[0],
                  matched=match, excerpt=_trim(raw))
            if match and content not in snippets:
                snippets.append(content)
                if len(snippets) == 1 and stop is not None and re.fullmatch(r"https://[^\s]+", url):
                    stop["source"] = url
        if len(snippets) >= 2:
            reserve = min(len(snippets[1]), MAX_CHARS // 2)
            first = _trim(snippets[0], MAX_CHARS - reserve - 1)
            text = first + " " + _trim(snippets[1], MAX_CHARS - len(first) - 1)
        else:
            text = _trim(snippets[0]) if snippets else ""
        trace("Tavily", place=name, results=len(results), text=text)
        return text
    except Exception as e:
        trace("Tavily", place=name, status="error", error=type(e).__name__)
        logger.warning("⚠️ Tavily lookup failed for %r: %s", name, e)
    return ""


def lookup(name: str, stop=None) -> str:
    """Если нет ключа или подходящей справки Tavily, проверяем Википедию."""
    result = tavily_lookup(name, stop)
    if result:
        return result
    wiki = wiki_lookup(name)
    if wiki and "музе" in name.lower() and not re.search(r"музе|экспозиц|усадьб", wiki.lower()):
        return ""
    return wiki


def fetch_facts(names: List[str], cards=None) -> Dict[str, str]:
    unique = list(dict.fromkeys(names))
    if not unique:
        return {}
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            jobs = {}
            for name in unique:
                card = (cards or {}).get(name)
                args = (name, card) if card and "address" in card else (name,)
                jobs[name] = pool.submit(copy_context().run, lookup, *args)
            return {name: job.result() for name, job in jobs.items()}
    except Exception:
        logger.exception("❌ Facts lookup failed")
        return {}


def attach_facts(stops: List[dict]) -> None:
    """Кладёт справку в каждую остановку (поле facts, может быть пустым)."""
    facts = fetch_facts([s["name"] for s in stops], {s["name"]: s for s in stops})
    for s in stops:
        s["facts"] = facts.get(s["name"], "")
