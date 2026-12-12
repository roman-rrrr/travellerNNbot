"""Клиент GigaChat API: получение токена и запросы к модели."""
import base64
import logging
import os
import threading
import time
import uuid
from typing import Optional, Union

import requests
import urllib3

from travellernn import config

logger = logging.getLogger(__name__)

_token: Optional[str] = None
_token_expiry: float = 0
_token_lock = threading.Lock()


def _verify() -> Union[bool, str]:
    """Путь к сертификату Минцифры, если он задан и существует, иначе False (как было раньше)."""
    if config.GIGACHAT_CA_BUNDLE and os.path.isfile(config.GIGACHAT_CA_BUNDLE):
        return config.GIGACHAT_CA_BUNDLE
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    return False


def _auth_key() -> str:
    """Authorization Key: готовый из .env или собранный из client_id:client_secret."""
    if config.GIGACHAT_AUTH_KEY:
        return config.GIGACHAT_AUTH_KEY
    auth_string = f"{config.GIGACHAT_CLIENT_ID}:{config.GIGACHAT_CLIENT_SECRET}"
    return base64.b64encode(auth_string.encode()).decode()


def _expiry_from(token_data: dict) -> float:
    """expires_at приходит в миллисекундах (иногда в секундах); запасной вариант: 30 минут."""
    now = time.time()
    try:
        expires_at = float(token_data.get("expires_at"))
        if expires_at > 1e11:
            expires_at /= 1000.0
        if expires_at - 60 > now:
            return expires_at - 60
    except (TypeError, ValueError):
        pass
    try:
        return now + float(token_data.get("expires_in", 1800)) - 60
    except (TypeError, ValueError):
        return now + 1500


def _reset_token() -> None:
    global _token, _token_expiry
    with _token_lock:
        _token, _token_expiry = None, 0


def get_gigachat_token() -> Optional[str]:
    global _token, _token_expiry
    with _token_lock:
        if _token and time.time() < _token_expiry:
            return _token

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
            'RqUID': str(uuid.uuid4()),
            'Authorization': f'Basic {_auth_key()}'
        }
        data = {'scope': config.GIGACHAT_SCOPE}

        try:
            resp = requests.post(
                config.GIGACHAT_AUTH_URL,
                headers=headers,
                data=data,
                timeout=config.REQUEST_TIMEOUT,
                verify=_verify()
            )
            resp.raise_for_status()
            token_data = resp.json()
            _token = token_data.get('access_token')
            _token_expiry = _expiry_from(token_data)
            return _token
        except Exception as e:
            logger.error("❌ Failed to get GigaChat token: %s", e)
            return None


def call_gigachat(prompt: str, max_tokens: int = 1500, system: Optional[str] = None,
                  temperature: Optional[float] = None) -> Optional[str]:
    for attempt in range(2):
        token = get_gigachat_token()
        if not token:
            return None
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        messages = [{"role": "user", "content": prompt}]
        if system:
            messages.insert(0, {"role": "system", "content": system})
        data = {
            "model": config.GIGACHAT_MODEL,
            "messages": messages,
            "max_tokens": max_tokens
        }
        if temperature is not None:
            data["temperature"] = temperature
        try:
            resp = requests.post(
                f"{config.GIGACHAT_API_URL}/chat/completions",
                json=data,
                headers=headers,
                timeout=config.GIGACHAT_TIMEOUT,
                verify=_verify()
            )
            if resp.status_code == 401 and attempt == 0:
                logger.warning("⚠️ GigaChat token rejected, refreshing")
                _reset_token()
                continue
            resp.raise_for_status()
            result = resp.json()
            return result.get("choices", [{}])[0].get("message", {}).get("content")
        except Exception as e:
            logger.error("❌ GigaChat API error: %s", e)
            return None
    return None
