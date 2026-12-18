"""Обработчики сообщений Telegram-бота."""
import logging
import re
from uuid import uuid4

import telebot
from telebot import types

from travellernn import config
from travellernn.audit import route_id, trace
from travellernn.facts import attach_facts
from travellernn.local_places import prepare_places
from travellernn.planner import (build_fallback_prompt, build_route_prompt, extract_places, format_header,
                                 format_stop, generate_route, generate_story, get_search_plan, interests,
                                 MAX_QUERIES, plan_walk)
from travellernn.state import user_data, user_lock
from travellernn.twogis import filter_items, search_places, unique_items, walk_url
from travellernn.utils import parse_duration, split_message

logger = logging.getLogger(__name__)

MAX_PROMPT_LEN = 200
CUSTOM_TIME_BUTTON = "ввести своё время"


def _with_facts(places, lat, lon, hours, topics):
    """Проверяем запасные места один раз, не оплачивая повторный поиск тех же названий."""
    stops = plan_walk(places, lat, lon, hours, topics)
    if not stops:
        return []
    attach_facts([s for s in stops if not s.get("facts")])
    known = {s["name"]: s.get("facts", "") for s in stops}
    if not all(known.values()):
        candidates = [p for p in places if known.get(p["name"], True)]
        alternative = plan_walk(candidates, lat, lon, hours, topics)
        new = [s for s in alternative if s["name"] not in known]
        if new:
            attach_facts([s for s in new if not s.get("facts")])
            known.update({s["name"]: s.get("facts", "") for s in new})
        # После удаления пустых точек заново считаем переходы от реального старта.
        verified = [s for s in stops + new if known.get(s["name"])]
        if verified:
            stops = plan_walk(verified, lat, lon, hours, topics)
            for stop in stops:
                stop["facts"] = known[stop["name"]]
    return stops


def register_handlers(bot: telebot.TeleBot) -> None:
    @bot.message_handler(commands=['start'])
    def start_cmd(message: types.Message):
        with user_lock:
            user_data.pop(message.chat.id, None)  # /start всегда начинает диалог заново
        bot.send_message(message.chat.id,
                         "Привет! Чем ты увлекаешься? (например: история, архитектура, парки, музеи, панорамы и т.д.)")

    @bot.message_handler(func=lambda m: m.chat.id not in user_data or 'prompt' not in user_data.get(m.chat.id, {}),
                         content_types=['text'])
    def receive_prompt(message: types.Message):
        chat_id = message.chat.id
        prompt = message.text.strip()[:MAX_PROMPT_LEN]
        if not prompt or prompt.startswith('/'):
            bot.send_message(chat_id, "Некорректный запрос. Попробуйте снова.")
            return

        with user_lock:
            user_data[chat_id] = {'prompt': prompt}

        markup = types.ReplyKeyboardMarkup(row_width=2, one_time_keyboard=True, resize_keyboard=True)
        markup.add(
            types.KeyboardButton("30 минут"),
            types.KeyboardButton("1 час"),
            types.KeyboardButton("2 часа"),
            types.KeyboardButton("3 часа"),
            types.KeyboardButton("Ввести своё время")
        )
        bot.send_message(chat_id, "Сколько времени вы планируете потратить на прогулку?", reply_markup=markup)

    @bot.message_handler(func=lambda m: m.chat.id in user_data and 'duration' not in user_data.get(m.chat.id, {}),
                         content_types=['text'])
    def receive_duration(message: types.Message):
        chat_id = message.chat.id
        text = message.text.strip().lower()

        if text == CUSTOM_TIME_BUTTON:
            bot.send_message(chat_id, "Напишите, сколько времени у вас есть, например: 1.5 часа или 45 минут",
                             reply_markup=types.ReplyKeyboardRemove())
            return

        duration_hours = parse_duration(text)
        if duration_hours is None:
            bot.send_message(chat_id, "Не удалось распознать время 🤔 Напишите числом, например: 1.5 часа или 45 минут")
            return

        with user_lock:
            user_data[chat_id]['duration'] = duration_hours

        bot.send_message(
            chat_id,
            f"Выделено {duration_hours:g} ч. Отправьте геопозицию 📍 или координаты старта, например 56.30816, 43.98533.",
            reply_markup=types.ReplyKeyboardRemove()
        )

    def _safe_delete(chat_id: int, message_id: int) -> None:
        try:
            bot.delete_message(chat_id, message_id)
        except Exception as e:  # сообщение уже удалено или нет прав: не критично
            logger.warning("⚠️ Cannot delete message: %s", e)

    def _send_story(chat_id: int, lat: float, lon: float, stops: list, story: dict) -> None:
        """Заголовок, по сообщению на остановку (с кнопкой 2ГИС для участка пути), советы."""
        bot.send_message(chat_id, format_header(story, stops))
        prev_lat, prev_lon = lat, lon
        for i, (stop, text) in enumerate(zip(stops, story["stops"]), 1):
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton(
                "🗺 Дорога в 2ГИС", url=walk_url(prev_lat, prev_lon, stop["lat"], stop["lon"])))
            if stop.get("source"):
                markup.add(types.InlineKeyboardButton("Источник", url=stop["source"]))
            bot.send_message(chat_id, format_stop(i, stop, text), reply_markup=markup)
            prev_lat, prev_lon = stop["lat"], stop["lon"]
        if story["tips"]:
            bot.send_message(chat_id, f"💬 {story['tips']}")

    @bot.message_handler(content_types=['location'])
    def receive_location(message: types.Message):
        make_route(message.chat.id, message.location.latitude, message.location.longitude)

    def make_route(chat_id, lat, lon):
        with user_lock:
            state = user_data.get(chat_id)

        if not state or 'prompt' not in state or 'duration' not in state:
            bot.send_message(chat_id, "Сначала отправьте интерес и время прогулки.")
            return

        prompt = state['prompt']
        duration_hours = state['duration']

        # 🕓 Сообщение о генерации маршрута
        generating_msg = bot.send_message(chat_id, "⏳ Идёт генерация маршрута, подождите немного...")

        token = route_id.set(uuid4().hex[:12])
        try:
            plan = get_search_plan(prompt)
            if not plan or not plan.get('queries'):
                queries = [word for word in prompt.split() if len(word) > 3] or [prompt]
                plan = {'radius': config.RADIUS, 'queries': queries}

            topics = interests(prompt)
            plan["queries"] = list(dict.fromkeys(topics + plan["queries"]))[:MAX_QUERIES]
            items = filter_items(search_places(lat, lon, plan))

            places = prepare_places(extract_places(unique_items(items), lat, lon), lat, lon, topics)
            if not places:
                bot.edit_message_text("😔 Не удалось найти подходящие туристические места рядом.", chat_id,
                                      generating_msg.message_id)
                return

            stops = _with_facts(places, lat, lon, duration_hours, topics)
            if stops:
                for i, stop in enumerate(stops, 1):
                    trace("GigaChat.input", n=i, place=stop["name"], source=stop.get("source"),
                          facts=stop.get("facts") or "нет данных")
                story = generate_story(lat, lon, duration_hours, prompt, stops)
                if story:
                    _safe_delete(chat_id, generating_msg.message_id)
                    _send_story(chat_id, lat, lon, stops, story)
                    return
                route_prompt = build_route_prompt(lat, lon, duration_hours, prompt, stops)
            else:
                route_prompt = build_fallback_prompt(lat, lon, duration_hours, prompt,
                                                     places[:config.MAX_GIGACHAT_PLACES])

            route = generate_route(route_prompt)

            # 🧹 Удаляем сообщение “идет генерация” после завершения
            _safe_delete(chat_id, generating_msg.message_id)

            if route:
                for part in split_message(route):
                    bot.send_message(chat_id, part)
            else:
                bot.send_message(chat_id, "❌ Не удалось составить маршрут. Попробуйте снова позже.")

        except Exception:
            logger.exception("❌ Route generation failed")
            _safe_delete(chat_id, generating_msg.message_id)
            bot.send_message(chat_id, "❌ Что-то пошло не так. Попробуйте ещё раз позже: /start")
        finally:
            route_id.reset(token)
            with user_lock:
                user_data.pop(chat_id, None)

    @bot.message_handler(func=lambda m: True, content_types=['text'])
    def waiting_for_location(message: types.Message):
        match = re.fullmatch(r"\s*(\d{1,2}\.\d+)\s*[,; ]\s*(\d{1,3}\.\d+)\s*", message.text)
        if match:
            lat, lon = map(float, match.groups())
            if 56.1 <= lat <= 56.5 and 43.5 <= lon <= 44.3:
                make_route(message.chat.id, lat, lon)
                return
        bot.send_message(message.chat.id,
                         "Жду геопозицию 📍 Нажмите скрепку → «Геопозиция». Чтобы начать заново: /start")
