"""Работа с промптами: план поисковых запросов и генерация маршрута."""
import json
import logging
import time
from typing import Any, Dict, List, Optional

from travellernn import config
from travellernn.gigachat import call_gigachat

logger = logging.getLogger(__name__)


def get_search_plan(prompt: str) -> Optional[Dict[str, Any]]:
    plan_prompt = f"""
Проанализируй запрос пользователя: '{prompt}'.
Составь список поисковых запросов для 2GIS API, подходящих для туристической прогулки.
Выбирай только интересные туристические места: парки, музеи, площади, театры, исторические и архитектурные достопримечательности.
Не включай школы, офисы, магазины, автомобили, мемориальные доски без туристического интереса.
Верни JSON: {{"radius": "{config.RADIUS}", "queries": ["запрос1","запрос2"]}}
"""
    response = call_gigachat(plan_prompt)
    if response:
        try:
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            if json_start != -1 and json_end != 0:
                return json.loads(response[json_start:json_end])
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("⚠️ Failed to parse GigaChat response: %s, error: %s", response, e)
    return None


def build_route_prompt(lat: float, lon: float, duration_hours: float, prompt: str, names: List[str]) -> str:
    return f"""
        Ты — эксперт по пешеходным маршрутам по Нижнему Новгороду.
        Пользователь хочет прогулку по туристическим местам города.
        Он находится на координатах {lat},{lon}, приехал из другого города и хочет провести прогулку длительностью {duration_hours} часов.
        Его запрос: '{prompt}'
        Найденные места для маршрута: {', '.join(names)}

        Твоя задача — составить подробный, логичный и интересный пешеходный маршрут.

        ОБЯЗАТЕЛЬНЫЕ УСЛОВИЯ:
        - Если среди найденных мест встречаются разные категории (например, музеи, парки, театры, памятники, храмы и т.п.), маршрут обязан содержать минимум по одному месту из каждой категории.
          Например, если пользователь указал «музеи и парки», маршрут должен включать и музеи, и парки, а не что-то одно.
        - Используй только те объекты, которые реально существуют и указаны в списке найденных мест.
        - Не выдумывай названия, описания или объекты.
        - Исключай неинтересные, ритуальные или закрытые места.

        ТРЕБОВАНИЯ К СТРУКТУРЕ МАРШРУТА:
        1. Определи оптимальный порядок посещения всех выбранных мест — чтобы переходы были логичными и маршрут выглядел естественно.
        2. Укажи:
           - время перехода между точками (учитывай спокойный темп прогулки),
           - время пребывания на каждом месте,
           - краткое описание,
           - почему это место может быть интересно пользователю.
        3. Делай текст живым и приятным: создавай ощущение увлекательной прогулки.
        Ответ дай на русском языке.
        """


def generate_route(route_prompt: str) -> Optional[str]:
    route = None
    for _ in range(3):
        route = call_gigachat(route_prompt, max_tokens=2500)
        if route:
            break
        time.sleep(2)
    return route
