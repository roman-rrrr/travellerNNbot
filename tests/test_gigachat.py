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


def _api_key_mode(monkeypatch, key="KEY"):
    from travellernn import config
    monkeypatch.setattr(config, "GIGACHAT_API_KEY", key)
    monkeypatch.setattr(config, "GIGACHAT_VERIFY_SSL", "")
    monkeypatch.setattr(config, "GIGACHAT_CA_BUNDLE", "")
    monkeypatch.setattr(config, "GIGACHAT_API_URL", "https://api.aistudio.giga.chat/v1")


def test_api_key_mode_skips_oauth_and_verifies_tls(monkeypatch):
    _api_key_mode(monkeypatch)
    assert gigachat.get_gigachat_token() == "KEY"
    assert gigachat._verify() is True
    from travellernn import config
    monkeypatch.setattr(config, "GIGACHAT_VERIFY_SSL", "false")
    assert gigachat._verify() is False


def test_minimal_payload_retry_on_422_and_rate_limit(monkeypatch):
    import requests
    _api_key_mode(monkeypatch)
    monkeypatch.setattr(gigachat.time, "sleep", lambda s: None)
    sent = []

    class Resp:
        def __init__(self, code, js=None, headers=None):
            self.status_code, self._js, self.headers, self.text = code, js or {}, headers or {}, "err"
        def json(self): return self._js
        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(str(self.status_code))

    answers = iter([Resp(422), Resp(429, headers={"Retry-After": "1"}),
                    Resp(200, {"choices": [{"message": {"content": "ок"}}]})])

    def post(url, json=None, **kw):
        sent.append((url, json))
        return next(answers)

    monkeypatch.setattr(requests, "post", post)
    assert gigachat.call_gigachat("вопрос", system="роль", temperature=0.5) == "ок"
    assert sent[0][0] == "https://api.aistudio.giga.chat/v1/chat/completions"
    assert sent[0][1]["messages"][0]["role"] == "system" and sent[0][1]["temperature"] == 0.5
    assert sent[1][1]["messages"] == [{"role": "user", "content": "роль\n\nвопрос"}]
    assert "temperature" not in sent[1][1]
