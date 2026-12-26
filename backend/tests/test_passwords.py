import hashlib

from security import passwords


def test_roundtrip():
    h = passwords.hash_password("secret-pass-1")
    assert h.startswith("$argon2id$")
    assert passwords.verify_password("secret-pass-1", h) == (True, False)
    assert passwords.verify_password("wrong-pass-1", h) == (False, False)


def test_legacy_sha256_verifies_and_requests_rehash():
    salt = "abc123"
    legacy = hashlib.sha256((salt + "secret-pass-1").encode()).hexdigest()
    assert passwords.verify_password("secret-pass-1", legacy, salt) == (True, True)
    assert passwords.verify_password("nope-nope-1", legacy, salt) == (False, False)


def test_malformed_argon2_hash_fails_closed():
    assert passwords.verify_password("x" * 8, "$argon2id$garbage") == (False, False)


def test_register_stores_no_salt(client, fake_redis):
    client.post("/api/auth/register", json={"username": "carol", "password": "password123"})
    data = fake_redis.hgetall("user:carol")
    assert b"salt" not in data
    assert data[b"password_hash"].startswith(b"$argon2")


def test_login_upgrades_legacy_hash(client, fake_redis):
    salt = "deadbeef"
    legacy = hashlib.sha256((salt + "password123").encode()).hexdigest()
    fake_redis.hset("user:bob", mapping={"username": "bob", "salt": salt, "password_hash": legacy})
    r = client.post("/api/auth/login", json={"username": "bob", "password": "password123"})
    assert r.status_code == 200
    data = fake_redis.hgetall("user:bob")
    assert data[b"password_hash"].startswith(b"$argon2")
    assert b"salt" not in data
    r = client.post("/api/auth/login", json={"username": "bob", "password": "password123"})
    assert r.status_code == 200
    r = client.post("/api/auth/login", json={"username": "bob", "password": "badpassword"})
    assert r.status_code == 401


def test_username_collisions_return_409(client):
    assert client.post("/api/auth/register", json={"username": "Ana", "password": "password123"}).status_code == 200
    assert client.post("/api/auth/register", json={"username": "ana", "password": "password123"}).status_code == 409
    assert client.post("/api/auth/register", json={"username": "a.na", "password": "password123"}).status_code == 409


def test_username_normalization_nfkc_and_ascii_only(client):
    # fullwidth letters fold to ascii under NFKC; non-ascii letters are dropped
    r = client.post("/api/auth/register", json={"username": "ＢＯＢ", "password": "password123"})
    assert r.status_code == 200 and r.json()["username"] == "bob"
    r = client.post("/api/auth/register", json={"username": "éñe-x", "password": "password123"})
    assert r.status_code == 200 and r.json()["username"] == "e-x"


def _seed_legacy(fake_redis, name, password="password123", argon=False):
    import hashlib as _h

    salt = "s4lt"
    if argon:
        stored = passwords.hash_password(password)
        fields = {"username": name, "password_hash": stored}
    else:
        stored = _h.sha256((salt + password).encode()).hexdigest()
        fields = {"username": name, "salt": salt, "password_hash": stored}
    fake_redis.hset(f"user:{name}", mapping=fields)


def test_legacy_non_ascii_user_can_still_login_and_is_upgraded(client, fake_redis):
    _seed_legacy(fake_redis, "josé")
    for typed in ("José", "josé"):
        r = client.post("/api/auth/login", json={"username": typed, "password": "password123"})
        assert r.status_code == 200, r.text
        assert r.json()["username"] == "josé"
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"})
        assert me.json()["username"] == "josé"
    data = fake_redis.hgetall("user:josé")
    assert data[b"password_hash"].startswith(b"$argon2")
    assert b"salt" not in data
    assert not fake_redis.exists("user:jos")


def test_legacy_non_ascii_user_with_argon_hash_logs_in(client, fake_redis):
    _seed_legacy(fake_redis, "用户x1", argon=True)
    r = client.post("/api/auth/login", json={"username": "用户x1", "password": "password123"})
    assert r.status_code == 200 and r.json()["username"] == "用户x1"


def test_legacy_non_ascii_wrong_password_401(client, fake_redis):
    _seed_legacy(fake_redis, "josé")
    r = client.post("/api/auth/login", json={"username": "josé", "password": "badpassword"})
    assert r.status_code == 401


def test_register_conflicting_with_legacy_non_ascii_key_409(client, fake_redis):
    _seed_legacy(fake_redis, "josé")
    r = client.post("/api/auth/register", json={"username": "josé", "password": "password123"})
    assert r.status_code == 409
    r = client.post("/api/auth/register", json={"username": "José", "password": "password123"})
    assert r.status_code == 409


def test_legacy_key_takes_precedence_over_stripped_collision(client, fake_redis):
    _seed_legacy(fake_redis, "josé", password="password-jose")
    _seed_legacy(fake_redis, "jos", password="password-jos")

    def login(name, pw):
        return client.post("/api/auth/login", json={"username": name, "password": pw})

    r = login("josé", "password-jose")
    assert r.status_code == 200 and r.json()["username"] == "josé"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"})
    assert me.json()["username"] == "josé"
    r = login("jos", "password-jos")
    assert r.status_code == 200 and r.json()["username"] == "jos"
    assert login("josé", "password-jos").status_code == 401
