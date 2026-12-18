"""Локальные уточнения для Нижнего Новгорода. Проверены 18.12.2026."""
from datetime import date

from travellernn.utils import haversine_m


def prepare_places(places, lat, lon, topics):
    result = []
    for place in places:
        name = place["name"].lower().replace("ё", "е")
        # https://ngiamz.ru/en/node/947 — мастерская работает, основная экспозиция закрыта.
        if ("музей истории художественных промыслов" in name
                and date.today() < date(2027, 2, 1)):
            continue
        if "листая времени страницы" in name and "грузинск" in place["address"].lower():
            place.update(
                source="https://hesedsara.ru/muzej/",
                facts="Музей «Листая времени страницы» посвящён истории евреев Нижнего Новгорода. "
                      "Его открыли 15 декабря 2013 года в еврейском центре «Хэсэд Сара». "
                      "В витринах представлены предметы быта нижегородцев. На стендах собраны фотографии и документы.",
            )
        if "колокольня спасо-преображенского собора" in name and "кремл" in place["address"].lower():
            place.update(
                source="https://kremlnn.ru/churchs/kolokolnya-spasso-preobrazhenskogo-sobora",
                facts="Прежняя колокольня стояла к западу от Спасо-Преображенского собора в кремле. "
                      "К 1929 году её разобрали. Воссозданную колокольню заложили 4 ноября 2020 года "
                      "и открыли 12 июня 2021 года.",
            )
        result.append(place)

    # Панораму можно увидеть и с набережной, даже если у неё нет рубрики смотровой площадки.
    if "смотровая площадка" in topics:
        point = (56.3258817, 43.9862757)
        distance = haversine_m(lat, lon, *point)
        if distance <= 3000:
            result = [p for p in result if "набережная федоровского" not in p["name"].lower().replace("ё", "е")]
            result.append(dict(name="Набережная Фёдоровского", address="Набережная Фёдоровского",
                               rubric="Смотровая площадка", lat=point[0], lon=point[1], dist_m=distance,
                               source="https://www.tourister.ru/world/europe/russia/city/nizhniy_novgorod/placeofinterest/36856",
                               facts="С набережной Фёдоровского видны Ока и Стрелка, где Ока впадает в Волгу. "
                                     "На противоположном берегу Оки можно найти собор Александра Невского. "
                                     "По склону спускаются прогулочные террасы."))
    return result
