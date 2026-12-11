"""Небольшие вспомогательные функции без внешних зависимостей."""
import math

from travellernn import config

EARTH_RADIUS_M = 6371000.0
WALK_SPEED_M_PER_MIN = 75.0  # ~4.5 км/ч
DETOUR_FACTOR = 1.3          # дороги длиннее прямой линии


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


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние по прямой между двумя точками, метры."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def walk_minutes(distance_m: float) -> int:
    """Оценка времени пешего перехода по прямому расстоянию, минуты (минимум 1)."""
    return max(1, round(distance_m * DETOUR_FACTOR / WALK_SPEED_M_PER_MIN))
