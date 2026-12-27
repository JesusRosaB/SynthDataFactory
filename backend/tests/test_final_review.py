import json
import logging

import pytest
from cryptography.fernet import Fernet

import config
from config import Config
from security import secretbox
from tests.conftest import auth_headers

URL = "https://hooks.example.com/services/T000/B000/s3cr3tpath?key=abc"


def reg(client, name):
    return client.post("/api/auth/register", json={"username": name, "password": "password123"})


# ---- I4 reserved owner_key-looking usernames
@pytest.mark.parametrize("name", ["jess-bf777ada", "bob-1234abcd", "x_y-00000000"])
def test_register_rejects_owner_key_shaped_names(client, name):
    r = reg(client, name)
    assert r.status_code == 400
    assert "8 hex" in r.json()["detail"]


def test_register_allows_normal_dashed_names_and_login_unaffected(client, fake_redis):
    assert reg(client, "alice-2").status_code == 200
    assert reg(client, "bob-1234abc").status_code == 200  # 7 hex chars
    assert reg(client, "carol-1234abcg").status_code == 200  # not all hex
    assert client.post("/api/auth/login", json={"username": "alice-2", "password": "password123"}).status_code == 200


def test_login_existing_user_matching_pattern(client, fake_redis):
    from security import passwords

    fake_redis.hset(
        "user:old-0123abcd",
        mapping={"username": "old-0123abcd", "password_hash": passwords.hash_password("password123")},
    )
    r = client.post("/api/auth/login", json={"username": "old-0123abcd", "password": "password123"})
    assert r.status_code == 200


# ---- I5 http_url encrypted
def test_http_url_is_secret_key_roundtrip(monkeypatch):
    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    cfg = {"target_type": "http", "http_url": URL}
    enc = secretbox.encrypt_secrets(cfg)
    assert enc["http_url"].startswith("enc:") and "s3cr3tpath" not in enc["http_url"]
    assert secretbox.decrypt_secrets(enc) == cfg


def test_start_stores_encrypted_http_url_in_job_hash(client, monkeypatch, fake_redis):
    import socket

    import main

    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
    )
    from rq import Queue

    q = Queue(connection=fake_redis)
    monkeypatch.setattr(main, "_q", lambda: q)
    body = {
        "simulation_name": "s",
        "total_records": 5,
        "target_type": "http",
        "http_url": URL,
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    r = client.post("/api/simulation/start", json=body, headers=auth_headers(client))
    assert r.status_code == 200, r.text
    stored = q.jobs[0].args[1]["http_url"]
    assert stored.startswith("enc:") and "s3cr3tpath" not in stored
    assert secretbox.decrypt_secrets({"http_url": stored})["http_url"] == URL


def test_http_url_redacted_in_error_text():
    from core.redaction import redact

    assert "s3cr3tpath" not in redact(f"failed posting to {URL}", {"http_url": URL})


# ---- M2 stop idempotent on stopping
def test_stop_on_stopping_is_idempotent_200(client, fake_redis):
    h = auth_headers(client)
    fake_redis.hset("sim_status:s1", mapping={"owner": "alice", "name": "n", "status": "stopping"})
    r = client.post("/api/simulation/stop/s1", headers=h)
    assert r.status_code == 200 and "stop already requested" in r.json()["message"]
    fake_redis.hset("sim_status:s2", mapping={"owner": "alice", "name": "n", "status": "completed"})
    assert client.post("/api/simulation/stop/s2", headers=h).status_code == 409


# ---- M3 env_int garbage
def test_env_int_garbage_falls_back_and_warns_once(monkeypatch, caplog):
    monkeypatch.setattr(config, "_warned", set())
    monkeypatch.setenv("SDF_MAX_RECORDS", "abc")
    with caplog.at_level(logging.WARNING):
        assert config.env_int("SDF_MAX_RECORDS", 7) == 7
        assert config.env_int("SDF_MAX_RECORDS", 7) == 7
    assert len([r for r in caplog.records if "SDF_MAX_RECORDS" in r.getMessage()]) == 1


def test_start_survives_garbage_quota_env(client, monkeypatch, fake_redis):
    from rq import Queue

    import main

    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(main, "_q", lambda: Queue(connection=fake_redis))
    monkeypatch.setenv("SDF_MAX_RECORDS", "abc")
    body = {
        "simulation_name": "s",
        "total_records": 5,
        "target_type": "file",
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    assert client.post("/api/simulation/start", json=body, headers=auth_headers(client)).status_code == 200


# ---- M4/M5 AI endpoint
def _ai(client, monkeypatch, payload=None, exc=None, headers=None):
    import main

    class Msg:
        content = payload if isinstance(payload, str) else json.dumps(payload)

    class Choice:
        message = Msg()

    class Client:
        def __init__(self, **kw):
            self.chat = self
            self.completions = self

        def create(self, **kw):
            if exc:
                raise exc
            return type("R", (), {"choices": [Choice()]})()

    monkeypatch.setattr(main, "Groq", Client)
    monkeypatch.setattr(main.Config, "GROQ_API_KEY", "k")
    return client.post("/api/ai/generate-schema", json={"description": "d"}, headers=headers or auth_headers(client))


def test_ai_rate_limited_per_user(client, monkeypatch):
    monkeypatch.setenv("SDF_AI_RATE_LIMIT", "2")
    ha = auth_headers(client, "alice")
    hb = auth_headers(client, "bob")
    ok = {"schema_fields": []}
    assert _ai(client, monkeypatch, ok, headers=ha).status_code == 200
    assert _ai(client, monkeypatch, ok, headers=ha).status_code == 200
    r = _ai(client, monkeypatch, ok, headers=ha)
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert _ai(client, monkeypatch, ok, headers=hb).status_code == 200


@pytest.mark.parametrize(
    "extra,records,name",
    [
        ({"suggested_records": "lots", "simulation_name": None}, 100, "AI_Generated_Simulation"),
        ({"suggested_records": None, "simulation_name": 5}, 100, "AI_Generated_Simulation"),
        ({"suggested_records": 250.0, "simulation_name": "ok"}, 250, "ok"),
        ({"suggested_records": "300", "simulation_name": " x "}, 300, "x"),
        ({"suggested_records": True}, 100, "AI_Generated_Simulation"),
    ],
)
def test_ai_coerces_bad_scalars(client, monkeypatch, extra, records, name):
    r = _ai(client, monkeypatch, {"schema_fields": [], **extra})
    assert r.status_code == 200, r.text
    assert r.json()["suggested_records"] == records and r.json()["simulation_name"] == name


def test_ai_errors_are_generic(client, monkeypatch):
    h = auth_headers(client)
    r = _ai(client, monkeypatch, exc=RuntimeError("secret gsk_KEY leak"), headers=h)
    assert r.status_code == 500 and "gsk_KEY" not in r.text
    r = _ai(client, monkeypatch, "not json gsk_KEY", headers=h)
    assert r.status_code == 500 and "gsk_KEY" not in r.text
    r = _ai(client, monkeypatch, {"no_fields": 1}, headers=h)
    assert r.status_code == 500 and "no_fields" not in r.text


def test_ai_model_default_override_and_blank(client, monkeypatch):
    import main

    seen = []

    class Client:
        def __init__(self, **kw):
            self.chat = self
            self.completions = self

        def create(self, **kw):
            seen.append(kw["model"])
            msg = type("M", (), {"content": json.dumps({"schema_fields": []})})()
            return type("R", (), {"choices": [type("C", (), {"message": msg})()]})()

    monkeypatch.setattr(main, "Groq", Client)
    monkeypatch.setattr(main.Config, "GROQ_API_KEY", "k")
    h = auth_headers(client)
    for env, expected in [
        (None, "openai/gpt-oss-120b"),
        ("", "openai/gpt-oss-120b"),
        ("  ", "openai/gpt-oss-120b"),
        ("my/model", "my/model"),
    ]:
        if env is None:
            monkeypatch.delenv("GROQ_MODEL", raising=False)
        else:
            monkeypatch.setenv("GROQ_MODEL", env)
        assert client.post("/api/ai/generate-schema", json={"description": "d"}, headers=h).status_code == 200
        assert seen[-1] == expected
