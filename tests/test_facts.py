import requests

from travellernn import facts


class Resp:
    def __init__(self, pages): self._pages = pages
    def raise_for_status(self): pass
    def json(self): return {"query": {"pages": self._pages}}


def _page(title, extract, index=1):
    return {"title": title, "extract": extract, "index": index}


def test_lookup_returns_matching_local_article(monkeypatch):
    pages = {"1": _page("Другой парк", "Парк в Казани.", 1),
             "2": _page("Парк имени Свердлова", "Парк в Нижнем Новгороде. " * 5, 2)}
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(pages))
    text = facts.wiki_lookup("Парк им. Свердлова")
    assert text.startswith("Парк в Нижнем Новгороде")


def test_lookup_rejects_generic_only_names_foreign_city_and_network_errors(monkeypatch):
    calls = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: calls.append(1) or Resp({}))
    assert facts.wiki_lookup("Парк, сквер") == ""
    assert calls == []  # по одним общим словам даже не ищем
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp({"1": _page("Двойное дно", "Музей в Москве.")}))
    assert facts.wiki_lookup("Двойное дно, музей") == ""

    def boom(*a, **k):
        raise requests.Timeout()
    monkeypatch.setattr(requests, "get", boom)
    assert facts.wiki_lookup("Двойное дно, музей") == ""


def test_attach_facts_sets_field_even_on_failure(monkeypatch):
    monkeypatch.setattr(facts, "lookup", lambda name: "справка" if name == "А" else "")
    stops = [{"name": "А"}, {"name": "Б"}]
    facts.attach_facts(stops)
    assert [s["facts"] for s in stops] == ["справка", ""]


def test_trim_cuts_at_sentence():
    text = ("Предложение номер один. " * 60).strip()
    out = facts._trim(text)
    assert len(out) <= facts.MAX_CHARS and out.endswith(".")


def test_http_headers_are_latin1_safe():
    for value in facts.HEADERS.values():
        value.encode("latin-1")  # иначе requests падает на каждом запросе: 'latin-1' codec can't encode


def _tavily(monkeypatch, results, key="tvly-test"):
    from travellernn import config
    monkeypatch.setattr(config, "TAVILY_API_KEY", key)
    sent = []

    class R:
        def raise_for_status(self): pass
        def json(self): return {"results": results}

    def post(url, json=None, headers=None, timeout=None):
        sent.append((url, json, headers))
        return R()

    monkeypatch.setattr(requests, "post", post)
    return sent


def test_tavily_used_only_when_wikipedia_has_nothing(monkeypatch):
    results = [{"title": "Музей Двойное дно в Нижнем Новгороде", "content": "Музей посвящён фальшивомонетничеству."},
               {"title": "Другой город", "content": "Двойное дно в Москве."}]
    sent = _tavily(monkeypatch, results)
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp({}))
    text = facts.lookup("Двойное дно, музей")
    assert text == "Музей посвящён фальшивомонетничеству."
    url, body, headers = sent[0]
    assert url == "https://api.tavily.com/search" and headers["Authorization"] == "Bearer tvly-test"
    assert body["search_depth"] == "basic" and body["include_answer"] is False
    sent.clear()
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp({"1": _page("Двойное дно", "Музей в Нижнем Новгороде.")}))
    assert facts.lookup("Двойное дно, музей") == "Музей в Нижнем Новгороде."
    assert sent == []  # Википедия нашла статью: платный поиск не вызываем


def test_tavily_disabled_without_key_and_safe_on_errors(monkeypatch):
    sent = _tavily(monkeypatch, [], key="")
    assert facts.tavily_lookup("Двойное дно, музей") == "" and sent == []
    _tavily(monkeypatch, [], key="tvly-test")

    def boom(*a, **k):
        raise requests.Timeout()
    monkeypatch.setattr(requests, "post", boom)
    assert facts.tavily_lookup("Двойное дно, музей") == ""
