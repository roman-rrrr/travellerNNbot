import time

from travellernn import gigachat


def test_expiry_from_milliseconds():
    now = time.time()
    exp = gigachat._expiry_from({"expires_at": int((now + 1800) * 1000)})
    assert now + 1700 < exp < now + 1800


def test_expiry_from_seconds_and_fallbacks():
    now = time.time()
    assert now + 1700 < gigachat._expiry_from({"expires_at": int(now + 1800)}) < now + 1800
    assert now + 1700 < gigachat._expiry_from({}) < now + 1800
    assert now + 1700 < gigachat._expiry_from({"expires_at": "мусор"}) < now + 1800
    assert now + 1700 < gigachat._expiry_from({"expires_at": 1}) < now + 1800


def test_auth_key_prefers_ready_key_and_falls_back_to_id_secret(monkeypatch):
    import base64
    from travellernn import config
    monkeypatch.setattr(config, "GIGACHAT_AUTH_KEY", "READYKEY")
    assert gigachat._auth_key() == "READYKEY"
    monkeypatch.setattr(config, "GIGACHAT_AUTH_KEY", "")
    monkeypatch.setattr(config, "GIGACHAT_CLIENT_ID", "id")
    monkeypatch.setattr(config, "GIGACHAT_CLIENT_SECRET", "secret")
    assert base64.b64decode(gigachat._auth_key()).decode() == "id:secret"
