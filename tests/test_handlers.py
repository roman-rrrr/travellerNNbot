import types

import pytest

from travellernn import handlers
from travellernn.state import user_data


class FakeBot:
    def __init__(self):
        self.handlers, self.sent = [], []

    def message_handler(self, commands=None, func=None, content_types=None):
        def deco(f):
            self.handlers.append((commands, func, content_types or ["text"], f))
            return f
        return deco

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return types.SimpleNamespace(message_id=len(self.sent))

    def edit_message_text(self, text, chat_id, message_id):
        self.sent.append(text)

    def delete_message(self, chat_id, message_id):
        raise RuntimeError("already deleted")

    def dispatch(self, msg):
        for commands, func, cts, f in self.handlers:
            if msg.content_type not in cts:
                continue
            if commands:
                if msg.content_type == "text" and any(msg.text.startswith("/" + c) for c in commands):
                    return f(msg)
                continue
            if func is None or func(msg):
                return f(msg)


def text(t):
    return types.SimpleNamespace(content_type="text", text=t, chat=types.SimpleNamespace(id=1))


def loc():
    return types.SimpleNamespace(content_type="location", chat=types.SimpleNamespace(id=1),
                                 location=types.SimpleNamespace(latitude=56.3269, longitude=44.0059))


@pytest.fixture
def bot():
    user_data.clear()
    b = FakeBot()
    handlers.register_handlers(b)
    yield b
    user_data.clear()


def test_custom_time_flow_and_start_reset(bot):
    for m in ["парки", "Ввести своё время", "45 минут"]:
        bot.dispatch(text(m))
    assert user_data[1]["duration"] == 0.75
    bot.dispatch(text("что-то ещё"))
    assert "геопозицию" in bot.sent[-1]
    bot.dispatch(text("/start"))
    assert user_data == {}


def test_bad_duration_does_not_set_state(bot):
    bot.dispatch(text("парки"))
    bot.dispatch(text("."))
    assert "duration" not in user_data[1]


def test_route_flow_and_failure_still_answers_and_cleans_state(bot, monkeypatch):
    items = [{"id": "1", "name": "Кремль", "point": {"lat": 56.3287, "lon": 44.002}}]
    monkeypatch.setattr(handlers, "attach_facts", lambda stops: None)
    monkeypatch.setattr(handlers, "get_search_plan", lambda p: None)
    monkeypatch.setattr(handlers, "search_places", lambda lat, lon, plan: items)
    monkeypatch.setattr(handlers, "generate_route", lambda prompt: "МАРШРУТ")
    for m in ["история", "1 час"]:
        bot.dispatch(text(m))
    bot.dispatch(loc())
    assert bot.sent[-1] == "МАРШРУТ" and user_data == {}

    def boom(*a, **k):
        raise ValueError("network down")
    monkeypatch.setattr(handlers, "search_places", boom)
    for m in ["история", "1 час"]:
        bot.dispatch(text(m))
    bot.dispatch(loc())
    assert "Что-то пошло не так" in bot.sent[-1] and user_data == {}
