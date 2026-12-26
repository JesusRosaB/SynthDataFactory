import fakeredis
import pytest
from fastapi.testclient import TestClient

import redis_client


@pytest.fixture
def fake_redis():
    conn = fakeredis.FakeRedis()
    redis_client.set_redis(conn)
    yield conn
    redis_client.set_redis(None)


@pytest.fixture
def client(fake_redis):
    import main

    return TestClient(main.app)


def auth_headers(client, username="alice", password="password123"):
    resp = client.post("/api/auth/register", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}
