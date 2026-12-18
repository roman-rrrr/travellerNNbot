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
    text = facts.lookup("Парк им. Свердлова")
    assert text.startswith("Парк в Нижнем Новгороде")


def test_lookup_rejects_generic_only_names_foreign_city_and_network_errors(monkeypatch):
    calls = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: calls.append(1) or Resp({}))
    assert facts.lookup("Парк, сквер") == ""
    assert calls == []  # по одним общим словам даже не ищем
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp({"1": _page("Двойное дно", "Музей в Москве.")}))
    assert facts.lookup("Двойное дно, музей") == ""

    def boom(*a, **k):
        raise requests.Timeout()
    monkeypatch.setattr(requests, "get", boom)
    assert facts.lookup("Двойное дно, музей") == ""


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
