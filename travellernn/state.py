"""Состояние диалогов пользователей (в памяти процесса)."""
import threading
from typing import Any, Dict

user_data: Dict[int, Dict[str, Any]] = {}
user_lock = threading.Lock()
