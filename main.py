"""Точка входа: python main.py"""
import logging
import time

import telebot

from travellernn import config
from travellernn.handlers import register_handlers

logger = logging.getLogger(__name__)


def main() -> None:
    config.validate_config()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logger.info("🤖 TravelerNN bot started. Waiting for commands...")

    bot = telebot.TeleBot(config.BOT_TOKEN)
    register_handlers(bot)

    bot.remove_webhook()  # очистить webhook перед polling
    time.sleep(1)
    bot.infinity_polling()


if __name__ == "__main__":
    main()
