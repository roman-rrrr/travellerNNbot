"""Обработчики сообщений Telegram-бота."""
import re

import telebot
from telebot import types

from travellernn import config
from travellernn.planner import (build_fallback_prompt, build_route_prompt, extract_places, generate_route,
                                 get_search_plan, plan_walk)
from travellernn.state import user_data, user_lock
from travellernn.twogis import filter_items, search_places, unique_items
from travellernn.utils import split_message


def register_handlers(bot: telebot.TeleBot) -> None:
    @bot.message_handler(commands=['start'])
    def start_cmd(message: types.Message):
        bot.send_message(message.chat.id,
                         "Привет! Чем ты увлекаешься? (например: история, архитектура, парки, музеи, панорамы и т.д.)")

    @bot.message_handler(func=lambda m: m.chat.id not in user_data or 'prompt' not in user_data.get(m.chat.id, {}),
                         content_types=['text'])
    def receive_prompt(message: types.Message):
        chat_id = message.chat.id
        prompt = message.text.strip()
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

        predefined_times = {"30 минут": 0.5, "1 час": 1, "2 часа": 2, "3 часа": 3}

        if text in predefined_times:
            duration_hours = predefined_times[text]
        else:
            match = re.search(r"[\d,.]+", text)
            if match:
                duration_hours = float(match.group().replace(',', '.'))
            else:
                duration_hours = 1

        with user_lock:
            user_data[chat_id]['duration'] = duration_hours

        bot.send_message(
            chat_id,
            f"Отлично! Выделено {duration_hours} ч. Теперь отправьте геопозицию 📍",
            reply_markup=types.ReplyKeyboardRemove()
        )

    @bot.message_handler(content_types=['location'])
    def receive_location(message: types.Message):
        chat_id = message.chat.id
        lat = message.location.latitude
        lon = message.location.longitude

        with user_lock:
            state = user_data.get(chat_id)

        if not state or 'prompt' not in state or 'duration' not in state:
            bot.send_message(chat_id, "Сначала отправьте интерес и время прогулки.")
            return

        prompt = state['prompt']
        duration_hours = state['duration']

        # 🕓 Сообщение о генерации маршрута
        generating_msg = bot.send_message(chat_id, "⏳ Идёт генерация маршрута, подождите немного...")

        try:
            plan = get_search_plan(prompt)
            if not plan or not plan.get('queries'):
                queries = [word for word in prompt.split() if len(word) > 3] or [prompt]
                plan = {'radius': config.RADIUS, 'queries': queries}

            items = filter_items(search_places(lat, lon, plan))

            if not items:
                bot.edit_message_text("😔 Не удалось найти подходящие туристические места рядом.", chat_id,
                                      generating_msg.message_id)
                return

            places = extract_places(unique_items(items), lat, lon)
            stops = plan_walk(places, lat, lon, duration_hours)
            if stops:
                route_prompt = build_route_prompt(lat, lon, duration_hours, prompt, stops)
            else:
                route_prompt = build_fallback_prompt(lat, lon, duration_hours, prompt,
                                                     places[:config.MAX_GIGACHAT_PLACES])

            route = generate_route(route_prompt)

            # 🧹 Удаляем сообщение “идет генерация” после завершения
            bot.delete_message(chat_id, generating_msg.message_id)

            if route:
                for part in split_message(route):
                    bot.send_message(chat_id, part)
            else:
                bot.send_message(chat_id, "❌ Не удалось составить маршрут. Попробуйте снова позже.")

        finally:
            with user_lock:
                user_data.pop(chat_id, None)
