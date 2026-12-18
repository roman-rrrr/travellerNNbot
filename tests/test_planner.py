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
