from tests.conftest import auth_headers


def test_health_of_auth_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_register_then_me(client):
    headers = auth_headers(client, "alice")
    resp = client.get("/api/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"username": "alice"}
