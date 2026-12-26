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
