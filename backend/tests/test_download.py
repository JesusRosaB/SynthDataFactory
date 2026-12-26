from urllib.parse import quote

import pytest

from tests.conftest import auth_headers

NAME = "Sensores café 1_ab12.json"


@pytest.fixture
def env(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    h = auth_headers(client)
    (tmp_path / f"alice__{NAME}").write_text('{"ok": 1}')
    (tmp_path / "alice__other.json").write_text("[]")
    return client, h, tmp_path


def _tok(client, h, name=NAME):
    r = client.post(f"/api/files/download-token/{quote(name)}", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["expires_in"] == 60
    return r.json()["token"]


def test_token_for_missing_file_404(env):
    client, h, _ = env
    assert client.post("/api/files/download-token/nope.json", headers=h).status_code == 404


def test_token_requires_auth(env):
    client, _, _ = env
    assert client.post(f"/api/files/download-token/{quote(NAME)}").status_code == 401


def test_token_downloads_once_unicode_and_space(env):
    client, h, _ = env
    tok = _tok(client, h)
    r = client.get(f"/api/files/download/{quote(NAME)}?dl={tok}")
    assert r.status_code == 200
    assert r.json() == {"ok": 1}
    cd = r.headers["content-disposition"]
    assert quote(NAME) in cd or "caf%C3%A9" in cd
    assert client.get(f"/api/files/download/{quote(NAME)}?dl={tok}").status_code == 401


def test_token_stored_with_ttl(env, fake_redis):
    client, h, _ = env
    tok = _tok(client, h)
    assert 0 < fake_redis.ttl(f"dl_token:{tok}") <= 60


def test_token_bound_to_filename(env):
    client, h, _ = env
    tok = _tok(client, h)
    assert client.get(f"/api/files/download/other.json?dl={tok}").status_code == 401


def test_token_other_user_cannot_get_token(env):
    client, _, _ = env
    hb = auth_headers(client, "bob")
    assert client.post(f"/api/files/download-token/{quote(NAME)}", headers=hb).status_code == 404


def test_auth_token_in_query_rejected(env):
    client, h, _ = env
    auth = h["Authorization"].split(" ")[1]
    assert client.get(f"/api/files/download/other.json?token={auth}").status_code == 401
    assert client.get(f"/api/files?token={auth}").status_code == 401


def test_bearer_header_still_works(env):
    client, h, _ = env
    assert client.get("/api/files/download/other.json", headers=h).status_code == 200


def test_invalid_dl_token_401(env):
    client, _, _ = env
    assert client.get("/api/files/download/other.json?dl=bogus").status_code == 401


def test_consume_is_atomic_single_use(fake_redis):
    import main

    fake_redis.setex("dl_token:t", 60, '{"user": "alice", "filename": "f"}')
    assert main._consume_download_token("t") == {"user": "alice", "filename": "f"}
    assert main._consume_download_token("t") is None


def test_token_issuance_rate_limited(env, monkeypatch):
    client, h, _ = env
    monkeypatch.setenv("SDF_DOWNLOAD_TOKEN_RATE_LIMIT", "2")
    codes = [client.post("/api/files/download-token/other.json", headers=h) for _ in range(3)]
    assert [c.status_code for c in codes] == [200, 200, 429]
    assert "Retry-After" in codes[2].headers
