import json

from travellernn import planner


def _item(name, lat, lon, **kw):
    return {"id": name, "name": name, "point": {"lat": lat, "lon": lon}, **kw}


START = (56.3269, 44.0059)


def test_clean_plan():
    assert planner._clean_plan({"queries": [" парк ", "парк", 5, "", "музей"]})["queries"] == ["парк", "музей"]
    assert planner._clean_plan({"queries": []}) is None
    assert planner._clean_plan([1, 2]) is None
    assert planner._clean_plan({"queries": "парк"}) is None
    assert len(planner._clean_plan({"queries": [f"запрос {i}" for i in range(20)]})["queries"]) == planner.MAX_QUERIES


def test_extract_places_sorts_by_distance_and_keeps_no_point():
    items = [_item("Дальнее", 56.40, 44.10), {"name": "Без точки"}, _item("Ближнее", 56.327, 44.006), {"name": ""}]
    places = planner.extract_places(items, *START)
    assert [p["name"] for p in places] == ["Ближнее", "Дальнее", "Без точки"]
    assert places[-1]["lat"] is None


def test_plan_walk_nearest_first_and_budget():
    items = [_item("Далеко", 56.34, 44.03), _item("Рядом", 56.3275, 44.0065), _item("Средне", 56.331, 44.012)]
    places = planner.extract_places(items, *START)
    stops = planner.plan_walk(places, *START, duration_hours=3)
    assert [s["name"] for s in stops][0] == "Рядом"
    total = sum(s["leg_min"] + s["visit_min"] for s in stops)
    assert total <= 3 * 60
    short = planner.plan_walk(places, *START, duration_hours=0.5)
    assert 1 <= len(short) < len(stops) or len(short) == 1


def test_plan_walk_returns_first_stop_even_if_over_budget_and_empty_without_points():
    far = planner.extract_places([_item("Далеко", 56.40, 44.10)], *START)
    assert len(planner.plan_walk(far, *START, duration_hours=0.25)) == 1
    assert planner.plan_walk(planner.extract_places([{"name": "X"}], *START), *START, 2) == []


def test_prompts_contain_data():
    places = planner.extract_places([_item("Кремль", 56.3287, 44.002, address_name="Кремль, 1",
                                           rubrics=[{"name": "Музеи"}])], *START)
    stops = planner.plan_walk(places, *START, 2)
    text = planner.build_route_prompt(*START, 2, "история", stops)
    assert "Кремль" in text and "Музеи" in text and "Итого" in text
    fb = planner.build_fallback_prompt(*START, 2, "история", places)
    assert "Кремль" in fb


def test_route_prompt_includes_facts_or_marks_missing():
    places = planner.extract_places([_item("Кремль", 56.3287, 44.002), _item("Сквер", 56.329, 44.003)], *START)
    stops = planner.plan_walk(places, *START, 3)
    stops[0]["facts"] = "Кремль построен в XVI веке."
    text = planner.build_route_prompt(*START, 3, "история", stops)
    assert "справка: Кремль построен в XVI веке." in text
    assert "справка: нет данных" in text
    assert "бери только из поля «справка»" in planner.ROUTE_SYSTEM_PROMPT


def _stops(n=2):
    items = [_item(f"Место {i}", 56.3270 + i * 0.001, 44.006, address_name=f"ул. {i}") for i in range(n)]
    return planner.plan_walk(planner.extract_places(items, *START), *START, 3)


def test_story_requires_local_quotes_and_rejects_unsupported_numbers(monkeypatch):
    stops = _stops(3)
    quote = "На диске изображён Вдовий дом."
    stops[0]["facts"] = quote
    stops[1]["facts"] = "Дом построили на средства купцов."
    calls = []

    def answer(prompt, **kwargs):
        calls.append(prompt)
        assert kwargs["temperature"] == 0.2
        return json.dumps({"tips": "У стены тише", "intro": "Любая обувь подойдёт.",
                           "stops": [
                               {"n": 1, "story": "Диск появился в 1900 году.", "evidence": quote},
                               {"n": 2, "story": "Здесь есть диск.", "evidence": quote},
                               {"n": 3, "story": "Здесь тихо.", "evidence": quote}]})

    monkeypatch.setattr(planner, "call_gigachat", answer)
    story = planner.generate_story(*START, 2, "история", stops)
    assert len(calls) == 2 and "Исправь остановки [1, 2]" in calls[1]
    assert not story["tips"] and not story["intro"]
    assert all(not item["story"] for item in story["stops"])
    assert "Дорога:" in planner.format_stop(1, stops[0], story["stops"][0])


def test_valid_story_preserves_verified_details(monkeypatch):
    stops = _stops(1)
    quote = "На диске изображён Вдовий дом."
    fact = "У памятника есть бронзовый диск."
    stops[0]["facts"] = quote + " " + fact
    item = {"n": 1, "story": "Найдите Вдовий дом на диске.", "evidence": quote, "fun_fact": fact}
    monkeypatch.setattr(planner, "call_gigachat", lambda *a, **k: json.dumps({"stops": [item]}))
    story = planner.generate_story(*START, 1, "история", stops)
    assert story["stops"][0] == {"story": item["story"], "fun_fact": fact}
    item["fun_fact"] = "У стены тише."
    assert planner.generate_story(*START, 1, "история", stops)["stops"][0]["fun_fact"] is None
    assert planner.parse_story('{"stops":[{"n":2,"story":"А"},{"n":1,"story":"Б"}]}', 2) is None


def test_parse_story_valid_and_invalid():
    ok = ('Вот JSON: {"title": "Т", "intro": "И", "tips": "С", "stops": ['
          '{"n": 1, "story": "а", "fun_fact": null}, {"n": 2, "story": "б", "fun_fact": "факт"}]}')
    story = planner.parse_story(ok, 2)
    assert story["title"] == "Т" and story["stops"][0]["fun_fact"] is None and story["stops"][1]["fun_fact"] == "факт"
    assert planner.parse_story(ok, 3) is None                       # неверное число остановок
    assert planner.parse_story('{"stops": [{"story": ""}]}', 1) is None
    assert planner.parse_story("не json", 1) is None
    assert planner.parse_story(None, 1) is None
    assert planner.parse_story('{"stops": [{"story": "а", "fun_fact": "null"}]}', 1)["stops"][0]["fun_fact"] is None


def test_full_reference_allows_year_and_paraphrase_but_not_table_debris():
    quote = "Здесь сохранились деревянные дома."
    stops = _stops(1)
    stops[0]["facts"] = quote + " Проект работает с 2019 года. В квартале есть церковь."
    item = {"story": "Проект стартовал в 2019 году.", "evidence": quote,
            "fun_fact": "На территории квартала расположена церковь."}
    story = {"title": "", "intro": "", "stops": [item]}
    assert not planner._check_story(story, stops)
    assert "2019" in item["story"] and "церковь" in item["fun_fact"]
    item.update(evidence=quote, fun_fact="Статус Объект культурного наследия народовРФ.")
    planner._check_story(story, stops)
    assert item["fun_fact"] is None


def test_format_stop_and_header_keep_code_numbers():
    stops = _stops(2)
    story = {"title": "", "intro": "", "tips": "", "stops": [{"story": "рассказ", "fun_fact": "факт"},
                                                             {"story": "второй", "fun_fact": None}]}
    first = planner.format_stop(1, stops[0], story["stops"][0])
    assert first.startswith("1. Место 0") and f"Дорога: {stops[0]['leg_min']} мин" in first
    assert "💡 Знаете ли вы? факт" in first
    assert "💡" not in planner.format_stop(2, stops[1], story["stops"][1])
    assert "Ваш маршрут" in planner.format_header(story, stops)
    assert "справка" in planner.build_story_prompt(*START, 2, "история", stops) and "ровно 2" in \
        planner.build_story_prompt(*START, 2, "история", stops)
