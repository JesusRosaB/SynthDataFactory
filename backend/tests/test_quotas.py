import pytest
from cryptography.fernet import Fernet

from config import env_int
from core import quotas, state
from security.paths import owner_key
from tests.conftest import auth_headers


@pytest.fixture
def env(client, tmp_path, monkeypatch, fake_redis):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main.Config, "SECRET_KEY", Fernet.generate_key().decode())
    for k in ("SDF_MAX_RECORDS", "SDF_MAX_DEVICES", "SDF_MAX_CONCURRENT_PER_USER", "SDF_MAX_USER_STORAGE_MB"):
        monkeypatch.delenv(k, raising=False)
    return client, auth_headers(client), tmp_path, fake_redis


def start(env, **over):
    client, h, _, _ = env
    b = {
        "simulation_name": "t",
        "total_records": 10,
        "target_type": "file",
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    b.update(over)
    return client.post("/api/simulation/start", json=b, headers=h)


def seed(redis, sid, owner, status):
    redis.hset(f"sim_status:{sid}", mapping={"owner": owner, "status": status})
    state.register_sim(redis, owner, sid)


def test_records_over_limit_422(env, monkeypatch):
    monkeypatch.setenv("SDF_MAX_RECORDS", "100")
    assert start(env, total_records=100).status_code == 200
    r = start(env, total_records=101)
    assert r.status_code == 422 and "total_records" in r.text


def test_devices_over_limit_422(env, monkeypatch):
    monkeypatch.setenv("SDF_MAX_DEVICES", "3")
    assert start(env, device_count=3).status_code == 200
    assert start(env, device_count=4).status_code == 422


def test_sixth_concurrent_429(env):
    redis = env[3]
    for i in range(4):
        seed(redis, f"s{i}", "alice", "running")
    assert start(env).status_code == 200  # 5th
    r = start(env)
    assert r.status_code == 429


def test_only_active_own_sims_count(env):
    redis = env[3]
    for i in range(5):
        seed(redis, f"d{i}", "alice", "done")
    for i in range(5):
        seed(redis, f"b{i}", "bob", "running")
    assert start(env).status_code == 200


def test_paused_and_queued_count(env, monkeypatch):
    redis = env[3]
    monkeypatch.setenv("SDF_MAX_CONCURRENT_PER_USER", "2")
    seed(redis, "p", "alice", "paused")
    seed(redis, "q", "alice", "queued")
    assert start(env).status_code == 429


def test_storage_over_quota_429(env, monkeypatch):
    tmp = env[2]
    monkeypatch.setenv("SDF_MAX_USER_STORAGE_MB", "1")
    (tmp / "alice__big_ab.json").write_bytes(b"x" * (1024 * 1024))
    assert start(env).status_code == 429


def test_storage_counts_only_exact_owner(tmp_path):
    (tmp_path / "alice__a.json").write_bytes(b"x" * 10)
    (tmp_path / "alice__b.csv").write_bytes(b"x" * 5)
    (tmp_path / "alice2__c.json").write_bytes(b"x" * 100)
    (tmp_path / "bob__d.json").write_bytes(b"x" * 100)
    (tmp_path / ".alice__hidden").write_bytes(b"x" * 100)
    (tmp_path / ".sdf_secret_key").write_bytes(b"x" * 100)
    assert quotas.user_storage_bytes("alice", str(tmp_path)) == 15
    assert quotas.user_storage_bytes("nobody", str(tmp_path)) == 0
    assert quotas.user_storage_bytes("alice", str(tmp_path / "missing")) == 0


def test_storage_non_normalized_username(tmp_path):
    u = "Al.ice"
    (tmp_path / f"{owner_key(u)}__a.json").write_bytes(b"x" * 7)
    assert quotas.user_storage_bytes(u, str(tmp_path)) == 7


def test_quota_error_attrs():
    e = quotas.QuotaError(429, "nope")
    assert e.status == 429 and e.message == "nope"


@pytest.mark.parametrize(
    "name,default",
    [
        ("SDF_MAX_RECORDS", 10_000_000),
        ("SDF_MAX_DEVICES", 10_000),
        ("SDF_MAX_CONCURRENT_PER_USER", 5),
        ("SDF_MAX_USER_STORAGE_MB", 2048),
        ("SDF_JOB_TIMEOUT_SECONDS", 86400),
    ],
)
def test_empty_env_uses_default(monkeypatch, name, default):
    monkeypatch.setenv(name, "")
    assert env_int(name, default) == default


def test_empty_env_does_not_break_start(env, monkeypatch):
    for k in (
        "SDF_MAX_RECORDS",
        "SDF_MAX_DEVICES",
        "SDF_MAX_CONCURRENT_PER_USER",
        "SDF_MAX_USER_STORAGE_MB",
        "SDF_JOB_TIMEOUT_SECONDS",
    ):
        monkeypatch.setenv(k, "")
    assert start(env).status_code == 200


def test_job_timeout_read_at_call_time(env, monkeypatch):
    import main

    seen = {}

    class FakeQ:
        def enqueue(self, *a, **kw):
            seen.update(kw)

    monkeypatch.setattr(main, "_q", lambda: FakeQ())
    monkeypatch.setenv("SDF_JOB_TIMEOUT_SECONDS", "123")
    assert start(env).status_code == 200
    assert seen["job_timeout"] == 123


def test_concurrency_count_uses_index_not_scan(env, monkeypatch):
    redis = env[3]
    for i in range(5):
        seed(redis, f"s{i}", "alice", "running")

    def boom(*a, **k):
        raise AssertionError("keyspace scan")

    monkeypatch.setattr(redis, "scan_iter", boom)
    monkeypatch.setattr(redis, "keys", boom)
    assert start(env).status_code == 429
