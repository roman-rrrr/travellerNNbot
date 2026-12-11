"""Небольшие вспомогательные функции без внешних зависимостей."""
from travellernn import config


def split_message(msg: str) -> list:
    parts = []
    while len(msg) > config.TG_MSG_LIMIT:
        split_idx = msg.rfind("\n", 0, config.TG_MSG_LIMIT)
        if split_idx == -1:
            split_idx = config.TG_MSG_LIMIT
        parts.append(msg[:split_idx])
        msg = msg[split_idx:]
    if msg:
        parts.append(msg)
    return parts
