import json
import time

import pytest
import redis
from cryptography.fernet import Fernet

import worker
from core import state
from core.redaction import redact
from tests.conftest import auth_headers

SID = "w1"
KEY = f"sim_status:{SID}"
FIELDS = [{"name": "v", "type": "integer", "min": 0, "max": 5}]


class StubSink:
    def __init__(self, fail_first=0, fail_all=False, on_send=None):
        self.sent = 0
        self.calls = 0
        self.closed = 0
        self.fail_first = fail_first
        self.fail_all = fail_all
        self.on_send = on_send

    def send(self, row):
        self.calls += 1
        if self.on_send:
            self.on_send(self)
        if self.fail_all or self.calls <= self.fail_first:
            raise RuntimeError("boom postgres://u:pw123@h/db")
        self.sent += 1

    def close(self):
        self.closed += 1


@pytest.fixture
def env(fake_redis, monkeypatch):
    monkeypatch.setattr(worker.Config, "SECRET_KEY", Fernet.generate_key().decode())
    sleeps = []
    monkeypatch.setattr(worker, "_sleep", lambda s: sleeps.append(s))
    fake_redis.hset(KEY, mapping={"owner": "alice", "name": "n", "status": "queued", "total": 0, "current": 0})
    state.register_sim(fake_redis, "alice", SID)
    return fake_redis, sleeps


def run(monkeypatch, sink, **cfg):
    monkeypatch.setattr(worker, "get_sink", lambda *a, **k: sink)
    config = {"total_records": 5, "schema_fields": FIELDS, "owner_user": "alice", "target_type": "file"}
    config.update(cfg)
    worker.simulation_task(SID, config)


def hist(r):
    return json.loads(r.get(f"sim_history:{SID}"))


def h(r):
    return {k.decode(): v.decode() for k, v in r.hgetall(KEY).items()}


def test_always_failing_sink_errors_after_limit(env, monkeypatch):
    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "4")
    sink = StubSink(fail_all=True)
    run(monkeypatch, sink, total_records=50)
    d = h(r)
    assert d["status"] == "error" and d["last_error"] and d["errors"] == "4"
    assert "pw123" not in d["last_error"]
    assert sink.closed == 1 and sink.calls == 4
    e = hist(r)
    assert e["status"] == "error" and e["completed_records"] == 0 and e["errors"] == 4


def test_empty_env_uses_default_limit(env, monkeypatch):
    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "")
    sink = StubSink(fail_all=True)
    run(monkeypatch, sink, total_records=100)
    assert sink.calls == 20 and h(r)["status"] == "error"


def test_recovering_sink_completes_with_error_count(env, monkeypatch):
    r, _ = env
    sink = StubSink(fail_first=3)
    run(monkeypatch, sink, total_records=10)
    d = h(r)
    assert d["status"] == "completed" and d["errors"] == "3" and d["current"] == "10"
    assert sink.sent == 7 and sink.closed == 1
    e = hist(r)
    assert e["status"] == "completed" and e["completed_records"] == 7 and e["errors"] == 3


def test_sink_construction_failure(env, monkeypatch):
    r, _ = env

    def bad(*a, **k):
        raise RuntimeError("cannot connect postgres://bob:hunter2@db/x")

    monkeypatch.setattr(worker, "get_sink", bad)
    worker.simulation_task(SID, {"total_records": 3, "schema_fields": FIELDS, "owner_user": "alice"})
    d = h(r)
    assert d["status"] == "error" and "RuntimeError" in d["last_error"]
    assert "hunter2" not in d["last_error"]
    e = hist(r)
    assert e["status"] == "error" and e["completed_records"] == 0


def test_decrypt_non_valueerror_sets_error(env, monkeypatch):
    r, _ = env

    def bad(cfg):
        raise KeyError("leaky-secret")

    monkeypatch.setattr(worker.secretbox, "decrypt_secrets", bad)
    monkeypatch.setattr(worker, "get_sink", lambda *a, **k: pytest.fail("sink"))
    worker.simulation_task(SID, {"total_records": 3})
    d = h(r)
    assert d["status"] == "error" and "leaky" not in d["last_error"]


def test_stopped_midrun_history_counts_sent(env, monkeypatch):
    r, _ = env

    def stopper(s):
        if s.calls == 3:
            state.transition(r, SID, "stopped")

    sink = StubSink(on_send=stopper)
    run(monkeypatch, sink, total_records=20)
    assert h(r)["status"] == "stopped" and sink.closed == 1
    e = hist(r)
    assert e["status"] == "stopped" and e["completed_records"] == sink.sent == 3


def test_single_record_with_delay_completes_no_trailing_sleep(env, monkeypatch):
    r, sleeps = env
    run(monkeypatch, StubSink(), total_records=1, delay_seconds=0.3)
    assert h(r)["status"] == "completed"
    assert not [s for s in sleeps if s != 0.5] or sleeps == []
    assert sleeps == []


def test_delay_applied_between_rows_only(env, monkeypatch):
    r, sleeps = env
    run(monkeypatch, StubSink(), total_records=2, delay_seconds=0.3)
    assert h(r)["status"] == "completed"
    assert len(sleeps) == 3  # 0.3s in 0.1s steps, once


def test_redis_error_once_does_not_abort(env, monkeypatch):
    r, _ = env
    real = r.hget
    fired = []

    def flaky(name, key):
        if key == "status" and not fired:
            fired.append(1)
            raise redis.ConnectionError("down")
        return real(name, key)

    monkeypatch.setattr(r, "hget", flaky)
    sink = StubSink()
    run(monkeypatch, sink, total_records=5)
    assert fired and sink.sent == 5 and h(r)["status"] == "completed"


def test_paused_sim_with_deleted_hash_exits(env, monkeypatch):
    r, sleeps = env

    def pauser(s):
        if s.calls == 2:
            state.transition(r, SID, "paused")

    # delete the hash as soon as the worker starts waiting
    def counting_sleep(sec):
        sleeps.append(sec)
        if len(sleeps) == 2:
            r.delete(KEY)
        assert len(sleeps) < 200, "pause loop hang"

    monkeypatch.setattr(worker, "_sleep", counting_sleep)
    sink = StubSink(on_send=pauser)
    run(monkeypatch, sink, total_records=10)
    assert sink.closed == 1 and sink.sent < 10


def test_paused_refreshes_heartbeat_and_resumes(env, monkeypatch):
    r, sleeps = env
    seen = []

    def pauser(s):
        if s.calls == 1:
            state.transition(r, SID, "paused")

    def sl(sec):
        sleeps.append(sec)
        seen.append(r.hget(KEY, "hb"))
        if len(sleeps) == 3:
            state.transition(r, SID, "running")

    monkeypatch.setattr(worker, "_sleep", sl)
    run(monkeypatch, StubSink(on_send=pauser), total_records=3)
    assert h(r)["status"] == "completed"
    assert all(x is not None for x in seen[:3])


def test_hb_set_on_start(env, monkeypatch):
    r, _ = env
    sink = StubSink()
    run(monkeypatch, sink, total_records=1)
    assert abs(float(h(r)["hb"]) - time.time()) < 30


def test_close_failure_does_not_mask_or_overwrite(env, monkeypatch):
    r, _ = env
    sink = StubSink(fail_all=True)

    def bad_close():
        raise OSError("close failed")

    sink.close = bad_close
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "2")
    run(monkeypatch, sink, total_records=5)
    d = h(r)
    assert d["status"] == "error" and "RuntimeError" in d["last_error"]


def test_close_failure_alone_sets_last_error(env, monkeypatch):
    r, _ = env
    sink = StubSink()

    def bad_close():
        raise OSError("close failed")

    sink.close = bad_close
    run(monkeypatch, sink, total_records=2)
    d = h(r)
    assert d["status"] == "completed" and "OSError" in d["last_error"]


def test_final_history_retries_on_redis_error(env, monkeypatch):
    r, sleeps = env
    real = r.pipeline
    fired = []

    def flaky_pipeline(*a, **k):
        p = real(*a, **k)
        if not fired and k.get("transaction", True) and not a:
            fired.append(1)
            raise redis.ConnectionError("down")
        return p

    # fail first history write only (history uses r.pipeline(); transitions use r.transaction)
    monkeypatch.setattr(r, "pipeline", flaky_pipeline)
    run(monkeypatch, StubSink(), total_records=2)
    assert fired and hist(r)["status"] == "completed"


# ---------- stale detection ----------


def _mk(r, sid, status, hb=None, owner="alice"):
    m = {"owner": owner, "status": status, "total": 10, "current": 0}
    if hb is not None:
        m["hb"] = hb
    r.hset(f"sim_status:{sid}", mapping=m)
    state.register_sim(r, owner, sid)


def test_stale_running_reported_and_persisted(client, fake_redis, monkeypatch):
    headers = auth_headers(client)
    monkeypatch.setenv("SDF_HEARTBEAT_STALE_SECONDS", "")
    _mk(fake_redis, "old", "running", hb=time.time() - 120)
    _mk(fake_redis, "fresh", "running", hb=time.time())
    _mk(fake_redis, "nohb", "running")
    _mk(fake_redis, "pa", "paused", hb=time.time() - 120)
    body = client.get("/api/simulation/all", headers=headers).json()
    assert body["old"]["status"] == "error" and body["old"]["last_error"] == "worker lost"
    assert body["fresh"]["status"] == "running"
    assert body["nohb"]["status"] == "running"
    assert body["pa"]["status"] == "paused"
    assert state.get_status(fake_redis, "old") == "error"
    assert fake_redis.hget("sim_status:old", "last_error") == b"worker lost"


# ---------- redaction ----------


def test_redact_url_creds():
    out = redact("fail mongodb://user:p@ss@host:27017/db and https://a:b@x.io/p")
    assert "p@ss" not in out and "user:" not in out and "a:b" not in out
    assert "host:27017" in out


def test_redact_known_secret_values_and_kv():
    cfg = {"postgres_password": "Sup3rS3cret", "api_token": "tok_123", "name": "keep"}
    out = redact("auth failed for Sup3rS3cret with tok_123 name keep password=abc", cfg)
    assert "Sup3rS3cret" not in out and "tok_123" not in out and "abc" not in out and "keep" in out


def test_redact_truncates():
    assert len(redact("x" * 1000)) == 300
