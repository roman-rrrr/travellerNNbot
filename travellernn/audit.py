"""Сопоставление веб-выдачи и ответа модели без идентификаторов Telegram."""
import json
import logging
from contextvars import ContextVar

from travellernn import config

route_id = ContextVar("route_id", default="-")
logger = logging.getLogger(__name__)


def trace(stage: str, **fields) -> None:
    if not config.LOG_ROUTE_FACTS:
        return
    # Одна запись на строку даже для многострочных фрагментов чужих сайтов.
    logger.info("route=%s %s %s", route_id.get(), stage, json.dumps(fields, ensure_ascii=False))
