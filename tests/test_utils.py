from travellernn import config
from travellernn.utils import split_message


def test_split_message_short():
    assert split_message("abc") == ["abc"]


def test_split_message_respects_limit_and_keeps_text():
    text = "\n".join(["строка " * 20] * 100)
    parts = split_message(text)
    assert len(parts) > 1
    assert all(len(p) <= config.TG_MSG_LIMIT for p in parts)
    assert "".join(parts) == text


def test_haversine_and_walk_minutes():
    from travellernn.utils import haversine_m, walk_minutes
    assert haversine_m(56.3, 44.0, 56.3, 44.0) == 0
    d = haversine_m(56.3287, 44.0020, 56.3300, 44.0100)  # кремль -> Чкаловская лестница, ~0.5 км
    assert 400 < d < 600
    assert walk_minutes(0) == 1
    assert walk_minutes(750) == 13  # 750 * 1.3 / 75


def test_parse_duration():
    from travellernn.utils import parse_duration
    assert parse_duration("30 минут") == 0.5
    assert parse_duration("1 час") == 1
    assert parse_duration("3 часа") == 3
    assert parse_duration("1,5 часа") == 1.5
    assert parse_duration("45 минут") == 0.75   # раньше превращалось в 45 часов
    assert parse_duration("100") == 8           # ограничение сверху
    assert parse_duration("0") == 0.25          # ограничение снизу
    assert parse_duration(".") is None          # раньше падало с ValueError
    assert parse_duration("ввести своё время") is None
    assert parse_duration("") is None
