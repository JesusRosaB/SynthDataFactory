import json
import logging
import threading
import time

import pytest
import redis
from cryptography.fernet import Fernet

import worker
from core import state
from core import heartbeat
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
    assert d["status"] == "completed" and d["errors"] == "3" and d["current"] == "7"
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
        time.sleep(0.02)
        if state.get_status(r, SID) == "paused":
            seen.append(float(r.hget(KEY, "hb")))
        if len(sleeps) == 4:
            state.transition(r, SID, "running")

    monkeypatch.setattr(worker, "_sleep", sl)
    run(monkeypatch, StubSink(on_send=pauser), total_records=3)
    assert h(r)["status"] == "completed"
    assert len(seen) >= 3
    # each pause iteration refreshes hb: strictly advancing after the first observation
    assert seen[1] > seen[0] and seen[-1] > seen[1]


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


def test_redact_huge_input_fast():
    t = time.monotonic()
    out = redact("a" * 100_000 + "://" + "b" * 100_000)
    assert time.monotonic() - t < 0.5 and len(out) <= 300


# ---------- heartbeat thread ----------


def _hb_threads():
    return [t for t in threading.enumerate() if t.name == "sdf-heartbeat"]


class BlockingSink(StubSink):
    def __init__(self, gate):
        super().__init__()
        self.gate = gate
        self.entered = threading.Event()

    def send(self, row):
        self.entered.set()
        self.gate.wait(10)
        super().send(row)


def _blocked_run(env, monkeypatch, with_thread):
    r, _ = env
    monkeypatch.setenv("SDF_HEARTBEAT_STALE_SECONDS", "1")
    if with_thread:
        orig = heartbeat.HeartbeatThread
        monkeypatch.setattr(worker, "HeartbeatThread", lambda g, k: orig(g, k, interval=0.1))
    else:
        import contextlib

        monkeypatch.setattr(worker, "HeartbeatThread", lambda g, k: contextlib.nullcontext())
    gate = threading.Event()
    sink = BlockingSink(gate)
    t = threading.Thread(target=run, args=(monkeypatch, sink), kwargs={"total_records": 1})
    t.start()
    assert sink.entered.wait(5)
    time.sleep(2.3)  # longer than the stale threshold while the sink call is blocked
    return gate, t


def test_blocked_sink_not_marked_dead_with_heartbeat_thread(client, env, monkeypatch):
    r, _ = env
    headers = auth_headers(client)
    gate, t = _blocked_run(env, monkeypatch, True)
    try:
        body = client.get("/api/simulation/all", headers=headers).json()
        assert body[SID]["status"] == "running" and "last_error" not in body[SID]
    finally:
        gate.set()
        t.join(10)
    assert h(r)["status"] == "completed"
    assert _hb_threads() == []


def test_dead_worker_without_beats_still_detected(client, env, monkeypatch):
    r, _ = env
    headers = auth_headers(client)
    gate, t = _blocked_run(env, monkeypatch, False)
    try:
        body = client.get("/api/simulation/all", headers=headers).json()
        assert body[SID]["status"] == "error" and body[SID]["last_error"] == "worker lost"
        assert state.get_status(r, SID) == "error"
    finally:
        gate.set()
        t.join(10)


def test_heartbeat_thread_stops_on_error_and_construction_failure(env, monkeypatch):
    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "1")
    run(monkeypatch, StubSink(fail_all=True), total_records=3)
    assert h(r)["status"] == "error" and _hb_threads() == []
    r.hset(KEY, "status", "queued")

    def bad(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(worker, "get_sink", bad)
    worker.simulation_task(SID, {"total_records": 1})
    assert _hb_threads() == []


def test_heartbeat_thread_idempotent_and_no_resurrection(fake_redis):
    key = "sim_status:gone"
    ht = heartbeat.HeartbeatThread(lambda: fake_redis, key, interval=0.05)
    ht._beat()
    assert not fake_redis.exists(key)  # missing hash is not created
    fake_redis.hset(key, "status", "running")
    ht.start().start()
    time.sleep(0.2)
    assert fake_redis.hget(key, "hb") is not None
    fake_redis.delete(key)
    time.sleep(0.2)
    assert not fake_redis.exists(key)
    ht.stop()
    ht.stop()
    assert _hb_threads() == []


def test_logs_never_contain_raw_credentials(env, monkeypatch):
    r, _ = env
    records = []

    class H(logging.Handler):
        def emit(self, rec):
            records.append(rec.getMessage() + (str(rec.exc_info) if rec.exc_info else ""))

    lg = logging.getLogger("sdf")
    handler = H()
    lg.addHandler(handler)
    try:
        run(monkeypatch, StubSink(fail_all=True), total_records=3)
        r.hset(KEY, "status", "queued")
        monkeypatch.setattr(worker, "_should_stop", lambda *a: (_ for _ in ()).throw(RuntimeError(BOOM)))
        run(monkeypatch, StubSink(), total_records=3)
    finally:
        lg.removeHandler(handler)
    text = "\n".join(records)
    assert "unexpected failure" in text
    assert "secretpw" not in text and "u:secretpw" not in text


BOOM = "boom mongodb://u:secretpw@h/db"


def test_api_stop_midrun_is_stopped_only_after_sink_closed(env, monkeypatch, client):
    """Stop endpoint on a running sim -> `stopping`; `stopped` appears only once the sink is closed."""
    r, _ = env
    headers = auth_headers(client, "alice")
    seen = {}

    def stopper(s):
        if s.calls == 3:
            assert client.post(f"/api/simulation/stop/{SID}", headers=headers).status_code == 200
            seen["after_stop"] = state.get_status(r, SID)

    sink = StubSink(on_send=stopper)
    orig_close = sink.close

    def close():
        seen["at_close"] = state.get_status(r, SID)
        orig_close()

    sink.close = close
    run(monkeypatch, sink, total_records=20)
    assert seen == {"after_stop": "stopping", "at_close": "stopping"}
    assert h(r)["status"] == "stopped" and sink.closed == 1
    assert hist(r)["status"] == "stopped" and hist(r)["completed_records"] == 3


def test_stop_queued_goes_straight_to_stopped_and_stale_stopping_resolves(client, fake_redis):
    headers = auth_headers(client, "alice")
    fake_redis.hset(
        "sim_status:q1", mapping={"owner": "alice", "name": "n", "status": "queued", "total": 1, "current": 0}
    )
    state.register_sim(fake_redis, "alice", "q1")
    assert client.post("/api/simulation/stop/q1", headers=headers).status_code == 200
    assert state.get_status(fake_redis, "q1") == "stopped"
    # dead worker: a `stopping` sim with a stale heartbeat resolves to error, not stuck forever
    fake_redis.hset(
        "sim_status:s2",
        mapping={"owner": "alice", "name": "n", "status": "stopping", "hb": time.time() - 3600},
    )
    state.register_sim(fake_redis, "alice", "s2")
    assert client.get("/api/simulation/all", headers=headers).json()["s2"]["status"] == "error"


def test_dead_webhook_counts_errors_and_aborts(env, monkeypatch):
    import core.sinks as sinks

    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "3")
    calls = []

    def dead(url, **kw):
        calls.append(1)
        raise sinks.requests.ConnectionError("refused " + url)

    monkeypatch.setattr(sinks.requests, "post", dead)
    run(monkeypatch, sinks.HttpSink("http://127.0.0.1:9000/tok-secret"), total_records=50)
    d = h(r)
    assert d["status"] == "error" and d["errors"] == "3" and len(calls) == 3
    assert "tok-secret" not in d["last_error"] and "ConnectionError" in d["last_error"]


def test_http_500_counts_as_error_and_200_is_ok(env, monkeypatch):
    import core.sinks as sinks

    r, _ = env

    class Resp:
        def __init__(self, code):
            self.status_code = code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise sinks.requests.HTTPError("x")

    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: Resp(500))
    run(monkeypatch, sinks.HttpSink("http://127.0.0.1:9000/x"), total_records=4)
    assert h(r)["status"] == "error" and h(r)["errors"] == "4"

    r.delete(KEY)
    r.hset(KEY, mapping={"owner": "alice", "name": "n", "status": "queued", "total": 0, "current": 0})
    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: Resp(200))
    run(monkeypatch, sinks.HttpSink("http://127.0.0.1:9000/x"), total_records=4)
    assert h(r)["status"] == "completed" and h(r)["errors"] == "0"


def test_job_timeout_marks_error_and_finalizes(env, monkeypatch):
    from rq.timeouts import JobTimeoutException

    r, _ = env

    def on_send(s):
        raise JobTimeoutException("Task exceeded maximum timeout value (1 seconds)")

    sink = StubSink(on_send=on_send)
    run(monkeypatch, sink, total_records=10)
    d = h(r)
    assert d["status"] == "error" and d["last_error"] == "job timeout"
    assert sink.calls == 1 and sink.closed == 1
    e = hist(r)
    assert e["status"] == "error" and e["last_error"] == "job timeout"


# ---- release: all-rows-failed, final current, in-run storage quota ----


def test_all_rows_failed_below_limit_ends_error(env, monkeypatch):
    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "100")
    sink = StubSink(fail_all=True)
    run(monkeypatch, sink, total_records=5)
    d = h(r)
    assert d["status"] == "error"
    assert d["errors"] == "5" and d["current"] == "0"
    assert d["last_error"] and "pw123" not in d["last_error"]
    e = hist(r)
    assert e["status"] == "error" and e["completed_records"] == 0 and e["errors"] == 5 and e["last_error"]


def test_partial_failures_still_complete_with_current_sent(env, monkeypatch):
    r, _ = env
    monkeypatch.setenv("SDF_MAX_CONSECUTIVE_ERRORS", "100")
    sink = StubSink(fail_first=2)
    run(monkeypatch, sink, total_records=5)
    d = h(r)
    assert d["status"] == "completed" and d["errors"] == "2"
    assert d["current"] == "3"  # rows actually sent, not total
    assert hist(r)["completed_records"] == 3


def test_storage_quota_enforced_during_run(env, monkeypatch, tmp_path):
    r, _ = env
    monkeypatch.setattr(worker.Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(worker, "QUOTA_CHECK_ROWS", 10)
    monkeypatch.setenv("SDF_MAX_USER_STORAGE_MB", "1")
    big = "x" * 20000
    fields = [{"name": "c", "type": "choice", "options": [big]}]
    config = {
        "total_records": 500,
        "schema_fields": fields,
        "owner_user": "alice",
        "target_type": "file",
        "file_format": "json",
        "simulation_name": "q",
    }
    worker.simulation_task(SID, config)
    d = h(r)
    assert d["status"] == "error"
    assert "storage quota exceeded" in d["last_error"]
    assert int(d["current"]) < 500
    assert hist(r)["status"] == "error"
    # the output file is closed and still valid JSON
    f = next(tmp_path.glob("*.json"))
    json.loads(f.read_text(encoding="utf-8"))


def test_storage_quota_not_triggered_under_limit(env, monkeypatch, tmp_path):
    r, _ = env
    monkeypatch.setattr(worker.Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(worker, "QUOTA_CHECK_ROWS", 10)
    config = {
        "total_records": 30,
        "schema_fields": [{"name": "a", "type": "int"}],
        "owner_user": "alice",
        "target_type": "file",
        "file_format": "csv",
        "simulation_name": "ok",
    }
    worker.simulation_task(SID, config)
    assert h(r)["status"] == "completed"
