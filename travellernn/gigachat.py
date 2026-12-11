"""Клиент GigaChat API: получение токена и запросы к модели."""
import base64
import logging
import threading
import time
import uuid
from typing import Optional

import requests

from travellernn import config

logger = logging.getLogger(__name__)

_token: Optional[str] = None
_token_expiry: float = 0
_token_lock = threading.Lock()


def _auth_b64() -> str:
    auth_string = f"{config.GIGACHAT_CLIENT_ID}:{config.GIGACHAT_CLIENT_SECRET}"
    return base64.b64encode(auth_string.encode()).decode()


def get_gigachat_token() -> Optional[str]:
    global _token, _token_expiry
    with _token_lock:
        if _token and time.time() < _token_expiry:
            return _token

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
            'RqUID': str(uuid.uuid4()),
            'Authorization': f'Basic {_auth_b64()}'
        }
        data = {'scope': 'GIGACHAT_API_PERS'}

        try:
            resp = requests.post(
                'https://ngw.devices.sberbank.ru:9443/api/v2/oauth',
                headers=headers,
                data=data,
                timeout=config.REQUEST_TIMEOUT,
                verify=False
            )
            resp.raise_for_status()
            token_data = resp.json()
            _token = token_data.get('access_token')
            expires_in = token_data.get('expires_in', 1800)
            _token_expiry = time.time() + expires_in - 60
            return _token
        except Exception as e:
            logger.error("❌ Failed to get GigaChat token: %s", e)
            return None


def call_gigachat(prompt: str, max_tokens: int = 1500) -> Optional[str]:
    token = get_gigachat_token()
    if not token:
        return None
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    data = {
        "model": "GigaChat-2-Max",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens
    }
    try:
        resp = requests.post(
            "https://gigachat.devices.sberbank.ru/api/v1/chat/completions",
            json=data,
            headers=headers,
            timeout=config.GIGACHAT_TIMEOUT,
            verify=False
        )
        resp.raise_for_status()
        result = resp.json()
        return result.get("choices", [{}])[0].get("message", {}).get("content")
    except Exception as e:
        logger.error("❌ GigaChat API error: %s", e)
        return None
