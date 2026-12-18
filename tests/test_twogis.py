import requests

from travellernn import config, twogis


def test_safe_radius():
    assert twogis.safe_radius("1500") == 1500
    assert twogis.safe_radius("99999") == twogis.MAX_RADIUS
    assert twogis.safe_radius("5") == twogis.MIN_RADIUS
    assert twogis.safe_radius("абв") == config.RADIUS
    assert twogis.safe_radius(None) == config.RADIUS


def test_filter_keeps_autozavodsky_park_and_drops_noise():
    items = [{"name": "Автозаводский парк культуры"}, {"name": "Салон красоты"},
             {"name": "Куб, квест"}, {"name": "Кубань, музей"}, {"name": "Автосервис"}, {}]
    names = [i.get("name") for i in twogis.filter_items(items)]
    assert names == ["Автозаводский парк культуры", "Кубань, музей", None]


def test_unique_by_id_keeps_same_named_objects():
    items = [{"id": "1", "name": "Памятник"}, {"id": "1", "name": "Памятник"}, {"id": "2", "name": "Памятник"}]
    assert [i["id"] for i in twogis.unique_items(items)] == ["1", "2"]


def test_search_stops_at_max_pages_and_falls_back_without_fields(monkeypatch):
    seen = []

    class Resp:
        def __init__(self, js): self._js = js
        def raise_for_status(self): pass
        def json(self): return self._js

    class Session:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def get(self, url, params=None, timeout=None):
            seen.append(dict(params))
            if "fields" in params:
                raise requests.HTTPError("400")
            return Resp({"result": {"items": [{"id": str(len(seen)), "name": "x"}] * twogis.PAGE_SIZE}})

    monkeypatch.setattr(requests, "Session", Session)
    monkeypatch.setattr(twogis.time, "sleep", lambda s: None)
    items = twogis.search_places(56.3, 44.0, {"radius": "99999", "queries": ["парк"]})
    assert len(items) == twogis.PAGE_SIZE * twogis.MAX_PAGES
    assert all("fields" not in p for p in seen[config.RETRY_ATTEMPTS:])
    assert seen[-1]["radius"] == twogis.MAX_RADIUS


def test_walk_url_uses_lon_lat_order():
    url = twogis.walk_url(56.1, 44.2, 56.3, 44.4)
    assert url == "https://2gis.ru/n_novgorod/routeSearch/rsType/pedestrian/from/44.2,56.1/to/44.4,56.3"
