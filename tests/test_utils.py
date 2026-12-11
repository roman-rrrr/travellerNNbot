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
