# travellerNNbot (TouristNN)

Telegram-бот: строит пешеходный маршрут по Нижнему Новгороду.
Места берутся из 2GIS Places API, текст маршрута пишет GigaChat.

## Структура

```
main.py                  точка входа
travellernn/config.py    переменные окружения и константы
travellernn/gigachat.py  клиент GigaChat (токен, chat/completions)
travellernn/twogis.py    клиент 2GIS (поиск, фильтры)
travellernn/planner.py   промпты и генерация маршрута
travellernn/handlers.py  обработчики Telegram
travellernn/state.py     состояние диалогов
travellernn/utils.py     вспомогательные функции
tests/                   pytest
deploy/                  systemd-юнит для VM
```

## Запуск

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # заполнить ключи
python main.py
```

## Тесты

```
pip install -r requirements-dev.txt
python -m pytest
```

## Бесплатный хостинг (VM Oracle Cloud Always Free, long polling)

```
sudo mkdir -p /opt/travellernn && sudo chown ubuntu: /opt/travellernn
git clone https://github.com/roman-rrrr/travellerNNbot /opt/travellernn
cd /opt/travellernn && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env
sudo cp deploy/travellernn.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now travellernn
journalctl -u travellernn -f
```
