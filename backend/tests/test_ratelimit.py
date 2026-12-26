import pytest

from security import ratelimit


def test_hit_allows_limit_then_denies(fake_redis):
    assert [ratelimit.hit("k", 3, 60) for _ in range(5)] == [True, True, True, False, False]
    assert 0 < fake_redis.ttl("rl:k") <= 60


def test_hit_allows_again_after_window(fake_redis):
    for _ in range(3):
        ratelimit.hit("k", 3, 60)
    assert ratelimit.hit("k", 3, 60) is False
    fake_redis.delete("rl:k")  # window elapsed
    assert ratelimit.hit("k", 3, 60) is True


def test_hit_repairs_missing_ttl(fake_redis):
    fake_redis.set("rl:k", 1)  # crash between INCR and EXPIRE
    ratelimit.hit("k", 3, 60)
    assert fake_redis.ttl("rl:k") > 0


def test_limit_zero_disables(fake_redis):
    assert all(ratelimit.hit("k", 0, 60) for _ in range(10))


def test_retry_after_at_least_one(fake_redis):
    assert ratelimit.retry_after("missing", 60) >= 1
    ratelimit.hit("k", 1, 60)
    assert 1 <= ratelimit.retry_after("k", 60) <= 60


def test_redis_error_allows(monkeypatch, fake_redis):
    import redis

    def boom():
        raise redis.RedisError("down")

    monkeypatch.setattr(ratelimit, "get_redis", boom)
    assert ratelimit.hit("k", 1, 60) is True
    assert ratelimit.retry_after("k", 60) == 60


def _login(client, user="alice", pw="wrongpass1", ip=None):
    headers = {"X-Real-IP": ip} if ip else {}
    return client.post("/api/auth/login", json={"username": user, "password": pw}, headers=headers)


def test_login_sixth_attempt_429(client):
    for _ in range(5):
        assert _login(client).status_code == 401
    resp = _login(client)
    assert resp.status_code == 429
    assert int(resp.headers["Retry-After"]) >= 1


def test_login_other_user_not_limited(client):
    for _ in range(6):
        _login(client)
    assert _login(client, user="bobby").status_code == 401


def test_successful_login_resets_counter(client):
    client.post("/api/auth/register", json={"username": "alice", "password": "password123"})
    for _ in range(4):
        assert _login(client).status_code == 401
    assert _login(client, pw="password123").status_code == 200
    for _ in range(5):
        assert _login(client).status_code == 401
    assert _login(client).status_code == 429


def test_login_limit_env_override(client, monkeypatch):
    monkeypatch.setenv("SDF_LOGIN_RATE_LIMIT", "2")
    assert [_login(client).status_code for _ in range(3)] == [401, 401, 429]


def test_login_limit_zero_disables(client, monkeypatch):
    monkeypatch.setenv("SDF_LOGIN_RATE_LIMIT", "0")
    assert all(_login(client).status_code == 401 for _ in range(10))


def test_login_limit_empty_env_uses_default(client, monkeypatch):
    monkeypatch.setenv("SDF_LOGIN_RATE_LIMIT", "")
    assert [_login(client).status_code for _ in range(6)][-1] == 429


def test_long_username_key_is_capped():
    import main

    assert main._rl_username("a" * 5000) != "a" * 5000
    assert len(main._rl_username("a" * 5000)) == 64
    assert main._rl_username("alice") == "alice"


def test_register_limit_per_ip(client):
    codes = [
        client.post("/api/auth/register", json={"username": f"user{i}", "password": "password123"}).status_code
        for i in range(11)
    ]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


def test_register_limit_env_override(client, monkeypatch):
    monkeypatch.setenv("SDF_REGISTER_RATE_LIMIT", "1")
    codes = [
        client.post("/api/auth/register", json={"username": f"user{i}", "password": "password123"}).status_code
        for i in range(2)
    ]
    assert codes == [200, 429]


def _fake_peer(monkeypatch, host):
    import main

    monkeypatch.setattr(main, "_peer_host", lambda request: host)


def test_spoofed_x_real_ip_from_public_peer_ignored(client, monkeypatch):
    _fake_peer(monkeypatch, "8.8.8.8")
    codes = [_login(client, ip=f"10.9.9.{i}").status_code for i in range(6)]
    assert codes[-1] == 429  # rotating header did not evade the limit


def test_x_real_ip_honoured_from_private_peer(client, monkeypatch):
    _fake_peer(monkeypatch, "172.18.0.5")
    for _ in range(5):
        _login(client, ip="198.51.100.1")
    assert _login(client, ip="198.51.100.1").status_code == 429
    assert _login(client, ip="198.51.100.2").status_code == 401  # different client behind proxy


@pytest.mark.parametrize("host", ["testclient", None])
def test_non_ip_peer_does_not_crash(client, monkeypatch, host):
    _fake_peer(monkeypatch, host)
    assert _login(client, ip="1.2.3.4").status_code == 401


CIRCLED = "\u24d0\u24d1\u24d2\u24d3\u24d4\u24d5"


def test_spelling_variants_of_existing_account_share_one_counter(client):
    client.post("/api/auth/register", json={"username": "joe", "password": "password123"})
    codes = [_login(client, user="joe" + c).status_code for c in CIRCLED]
    assert codes == [401] * 5 + [429]


def test_spelling_variants_of_legacy_account_share_one_counter(client, fake_redis):
    fake_redis.hset("user:josé", mapping={"username": "josé", "password_hash": "x"})
    variants = ["jo" + c + "sé" for c in CIRCLED]
    codes = [_login(client, user=v).status_code for v in variants]
    assert codes == [401] * 5 + [429]


def test_unknown_username_limited_per_normalized_form(client):
    codes = [_login(client, user="ghost" + c).status_code for c in CIRCLED]
    assert 429 not in codes  # different normalized forms: separate counters
    assert [_login(client, user="nobody").status_code for _ in range(6)][-1] == 429
    assert _login(client, user="NOBODY").status_code == 429  # same normalized form


def test_success_resets_resolved_account_counter(client):
    client.post("/api/auth/register", json={"username": "joe", "password": "password123"})
    for c in CIRCLED[:4]:
        assert _login(client, user="joe" + c).status_code == 401
    assert _login(client, user="joe" + CIRCLED[4], pw="password123").status_code == 200
    for c in CIRCLED[:5]:
        assert _login(client, user="joe" + c).status_code == 401
    assert _login(client, user="joe").status_code == 429
