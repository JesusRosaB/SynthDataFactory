import threading

import pytest
from cryptography.fernet import Fernet

import worker
from core import state
from tests.conftest import auth_headers

LEGAL = [
    ("queued", "running"),
    ("queued", "stopped"),
    ("running", "paused"),
    ("paused", "running"),
    ("running", "stopped"),
    ("paused", "stopped"),
    ("running", "completed"),
    ("queued", "error"),
    ("running", "error"),
    ("paused", "error"),
]
ILLEGAL = [
    ("completed", "running"),
    ("stopped", "completed"),
    ("error", "stopped"),
    ("running", "queued"),
    ("paused", "completed"),
]


def mk(r, sid="s1", status="queued", owner="alice"):
    r.hset(f"sim_status:{sid}", mapping={"owner": owner, "status": status, "total": 10, "current": 0})
    state.register_sim(r, owner, sid)


@pytest.mark.parametrize("src,dst", LEGAL)
def test_legal_transitions(fake_redis, src, dst):
    mk(fake_redis, status=src)
    assert state.transition(fake_redis, "s1", dst) is True
    assert state.get_status(fake_redis, "s1") == dst


@pytest.mark.parametrize("src,dst", ILLEGAL)
def test_illegal_transitions(fake_redis, src, dst):
    mk(fake_redis, status=src)
    assert state.transition(fake_redis, "s1", dst, current=99) is False
    assert state.get_status(fake_redis, "s1") == src
    assert fake_redis.hget("sim_status:s1", "current") == b"0"


def test_missing_and_extra_and_allowed_from(fake_redis):
    assert state.transition(fake_redis, "nope", "stopped") is False
    assert state.get_status(fake_redis, "nope") is None
    mk(fake_redis, status="running")
    assert state.transition(fake_redis, "s1", "completed", {"paused"}) is False
    assert state.transition(fake_redis, "s1", "completed", {"running"}, current=10, last_error="x")
    h = fake_redis.hgetall("sim_status:s1")
    assert h[b"current"] == b"10" and h[b"last_error"] == b"x"


def test_concurrent_write_forces_retry(fake_redis, monkeypatch):
    """A write between WATCH and EXEC must not be overwritten."""
    mk(fake_redis, status="running")
    real_multi = None
    fired = []

    from redis.client import Pipeline

    real_multi = Pipeline.multi

    def hooked(self):
        if not fired:
            fired.append(1)
            fake_redis.hset("sim_status:s1", "status", "stopped")  # races in after the read
        return real_multi(self)

    monkeypatch.setattr(Pipeline, "multi", hooked)
    assert state.transition(fake_redis, "s1", "completed") is False  # retry sees stopped
    assert state.get_status(fake_redis, "s1") == "stopped"


def test_stop_vs_complete_race_single_winner(fake_redis):
    for n in range(20):
        sid = f"r{n}"
        mk(fake_redis, sid=sid, status="running")
        barrier = threading.Barrier(2)
        res = {}

        def go(name, to):
            barrier.wait()
            res[name] = state.transition(fake_redis, sid, to)

        ts = [
            threading.Thread(target=go, args=("stop", "stopped")),
            threading.Thread(target=go, args=("done", "completed")),
        ]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert sorted(res.values()) == [False, True]
        final = state.get_status(fake_redis, sid)
        assert final == ("stopped" if res["stop"] else "completed")


def test_list_user_sims_isolation_and_pruning(fake_redis):
    mk(fake_redis, "a1", owner="alice")
    mk(fake_redis, "b1", owner="bob")
    state.register_sim(fake_redis, "alice", "ghost")
    out = state.list_user_sims(fake_redis, "alice")
    assert set(out) == {"a1"} and "owner" not in out["a1"] and out["a1"]["status"] == "queued"
    assert fake_redis.sismember("user_sims:alice", "ghost") == 0


def test_worker_skips_stopped_queued_sim(fake_redis, monkeypatch, tmp_path):
    mk(fake_redis, status="queued")
    assert state.transition(fake_redis, "s1", "stopped")
    monkeypatch.setattr(worker.Config, "SECRET_KEY", Fernet.generate_key().decode())

    def boom(*a, **k):
        raise AssertionError("get_sink called")

    monkeypatch.setattr(worker, "get_sink", boom)
    worker.simulation_task("s1", {"total_records": 5, "schema_fields": []})
    assert state.get_status(fake_redis, "s1") == "stopped"


@pytest.fixture
def api(client, fake_redis):
    return client, auth_headers(client), auth_headers(client, "bob")


def test_endpoints_409_404_403(api, fake_redis):
    client, ha, hb = api
    mk(fake_redis, "x1", status="queued", owner="alice")
    assert client.post("/api/simulation/pause/x1", headers=ha).status_code == 409
    assert client.post("/api/simulation/resume/x1", headers=ha).status_code == 409
    assert client.post("/api/simulation/stop/x1", headers=hb).status_code == 403
    assert client.post("/api/simulation/stop/zzz", headers=ha).status_code == 404
    assert client.post("/api/simulation/stop/x1", headers=ha).status_code == 200
    r = client.post("/api/simulation/stop/x1", headers=ha)
    assert r.status_code == 409 and "already finished" in r.text
    mk(fake_redis, "x2", status="running", owner="alice")
    assert client.post("/api/simulation/pause/x2", headers=ha).status_code == 200
    assert client.post("/api/simulation/resume/x2", headers=ha).status_code == 200


def test_all_uses_index_per_user_no_keys(api, fake_redis, monkeypatch):
    client, ha, hb = api
    mk(fake_redis, "a1", owner="alice")
    mk(fake_redis, "b1", owner="bob")

    def boom(*a, **k):
        raise AssertionError("keyspace scan")

    monkeypatch.setattr(fake_redis, "keys", boom)
    monkeypatch.setattr(fake_redis, "scan_iter", boom)
    monkeypatch.setattr(fake_redis, "scan", boom)
    ra = client.get("/api/simulation/all", headers=ha).json()
    rb = client.get("/api/simulation/all", headers=hb).json()
    assert set(ra) == {"a1"} and set(rb) == {"b1"}
