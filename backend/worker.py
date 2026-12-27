import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import redis
from rq import Worker
from rq.timeouts import BaseTimeoutException

from config import Config, env_int
from core import quotas, state
from core.generator import generate_row
from core.heartbeat import Heartbeat, HeartbeatThread, retry_redis
from core.redaction import describe_error, tracebacks_enabled
from core.sinks import get_sink
from logging_setup import get_logger
from redis_client import get_redis
from security import secretbox

logger = get_logger("worker")

UNREADABLE = "?"  # status could not be read (Redis error)
GONE_AFTER_READS = 20  # consecutive missing/unreadable reads before a wait loop gives up
PROGRESS_SECONDS = 0.5
PROGRESS_ROWS = 10
QUOTA_CHECK_ROWS = 100  # re-check the owner's storage quota every N rows (and at the end)


def _r():
    return get_redis()


def _sleep(seconds):
    time.sleep(seconds)


def _read_status(sim_id):
    """Status string, None when the hash is missing, UNREADABLE on a Redis error."""
    try:
        return state.get_status(_r(), sim_id)
    except redis.RedisError as e:
        logger.warning("status read failed: %s", type(e).__name__)
        return UNREADABLE


def _wait_while_paused(sim_id, hb):
    """Block while paused, refreshing the heartbeat. Returns True if the run must stop."""
    bad_reads = 0
    while True:
        _sleep(0.5)
        status = _read_status(sim_id)
        if status in (None, UNREADABLE):
            bad_reads += 1
            if bad_reads > GONE_AFTER_READS:
                logger.warning("sim %s: status unavailable while paused, stopping", sim_id)
                return True
            continue
        bad_reads = 0
        hb.beat(force=True)
        if status == "running":
            return False
        if status != "paused":  # stopped, completed, error...
            return True


def _should_stop(sim_id, hb) -> bool:
    """One control check: handles pause (blocking) and reports whether to stop."""
    status = _read_status(sim_id)
    if status == UNREADABLE or status == "running":
        return False
    if status == "paused":
        return _wait_while_paused(sim_id, hb)
    return True  # stopped, terminal, or hash deleted


def smart_sleep(seconds, sim_id, hb):
    """Sleep `seconds` in 0.1s steps, reacting to stop/pause. Returns True if the run must stop."""
    waited = 0.0
    step = 0.1
    while waited < seconds:
        hb.beat()
        if _should_stop(sim_id, hb):
            return True
        _sleep(step)
        waited += step
    return False


@dataclass
class RunState:
    sent: int = 0
    errors: int = 0
    consecutive: int = 0
    last_error: str = ""
    failed: bool = False
    stopped: bool = False


def _fail_run(sim_id, config, start_time, total, schema, msg, from_states):
    """Terminal error before the loop: set status and still record history."""
    try:
        retry_redis(lambda: state.transition(_r(), sim_id, "error", from_states, last_error=msg), _sleep)
    except redis.RedisError:
        logger.error("sim %s: could not persist error state", sim_id)
    _write_history(sim_id, config, start_time, total, schema, RunState(errors=1, last_error=msg))


def _write_history(sim_id, config, start_time, total, schema, rs):
    try:
        final_status = retry_redis(lambda: state.get_status(_r(), sim_id), _sleep)
    except redis.RedisError:
        final_status = None
    final_status = final_status or ("error" if rs.failed else "stopped")
    end_time = datetime.now(timezone.utc)
    target = config.get("target_type", "file")
    entry = {
        "sim_id": sim_id,
        "owner_user": config.get("owner_user", ""),
        "name": config.get("simulation_name", "Unknown"),
        "status": final_status,
        "total_records": total,
        "completed_records": rs.sent,
        "errors": rs.errors,
        "last_error": rs.last_error,
        "target_type": target,
        "file_format": config.get("file_format", "json") if target == "file" else config.get("target_type", "unknown"),
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": round((end_time - start_time).total_seconds(), 2),
        "schema_field_count": len(schema),
    }
    payload = json.dumps(entry)

    def write():
        pipe = _r().pipeline()
        pipe.lpush("sim_history", payload)
        pipe.ltrim("sim_history", 0, 99)
        pipe.setex(f"sim_history:{sim_id}", 604800, payload)
        pipe.execute()

    try:
        retry_redis(write, _sleep)
    except redis.RedisError:
        logger.error("sim %s: could not write history", sim_id)


def _record_error(rs, exc, config, sim_id, limit):
    rs.errors += 1
    rs.consecutive += 1
    rs.last_error = describe_error(exc, config)
    logger.warning("sim %s: row failed (%d consecutive): %s", sim_id, rs.consecutive, rs.last_error)
    try:
        _r().hset(f"sim_status:{sim_id}", mapping={"errors": rs.errors, "last_error": rs.last_error})
    except redis.RedisError as e:
        logger.warning("error counter write failed: %s", type(e).__name__)
    if rs.consecutive >= limit:
        rs.failed = True


def _write_progress(status_key, current):
    try:
        _r().hset(status_key, "current", current)
    except redis.RedisError as e:
        logger.warning("progress write failed: %s", type(e).__name__)


def _storage_exceeded(config, sink, rs) -> bool:
    """File targets only: True (and marks the run failed) once the owner's quota is used up."""
    if config.get("target_type", "file") != "file":
        return False
    flush = getattr(getattr(sink, "file", None), "flush", None)
    try:
        if flush:
            flush()
        used = quotas.user_storage_bytes(config.get("owner_user") or "anon", Config.DATA_DIR)
    except (OSError, ValueError):
        return False
    limit_mb = env_int("SDF_MAX_USER_STORAGE_MB", 2048)
    if used < limit_mb * 1024 * 1024:
        return False
    rs.failed = True
    rs.errors += 1
    rs.last_error = f"storage quota exceeded ({limit_mb} MB)"
    logger.warning("sim %s: %s", config.get("simulation_name", ""), rs.last_error)
    return True


def _run_loop(sim_id, config, sink, rs, hb, limit):
    status_key = f"sim_status:{sim_id}"
    total = config.get("total_records", 100)
    delay = config.get("delay_seconds", 0)
    schema = config.get("schema_fields", [])
    device_count = config.get("device_count", 1)
    sensor_pool = []
    if device_count > 1:
        sensor_pool = [f"SENSOR_{str(i + 1).zfill(3)}_{str(uuid.uuid4())[:4]}" for i in range(device_count)]

    last_progress = time.monotonic()
    for i in range(total):
        hb.beat()
        if _should_stop(sim_id, hb):
            logger.info("sim %s: stop detected at row %d", sim_id, i)
            rs.stopped = True
            return
        try:
            sink.send(generate_row(schema, sensor_pool=sensor_pool, step=i))
            rs.sent += 1
            rs.consecutive = 0
        except BaseTimeoutException:
            raise  # job timeout must abort the run, not count as a row error
        except Exception as e:
            _record_error(rs, e, config, sim_id, limit)
            if rs.failed:
                return

        now = time.monotonic()
        if now - last_progress >= PROGRESS_SECONDS or (i + 1) % PROGRESS_ROWS == 0:
            _write_progress(status_key, i + 1)
            last_progress = now

        if (i + 1) % QUOTA_CHECK_ROWS == 0 and _storage_exceeded(config, sink, rs):
            return

        if delay > 0 and i < total - 1 and smart_sleep(delay, sim_id, hb):
            rs.stopped = True
            return

    _storage_exceeded(config, sink, rs)


def simulation_task(sim_id, config):
    logger.info("starting simulation %s", sim_id)
    start_time = datetime.now(timezone.utc)
    status_key = f"sim_status:{sim_id}"
    total = config.get("total_records", 100)
    schema = config.get("schema_fields", [])

    try:
        config = secretbox.decrypt_secrets(config)
    except Exception as e:
        logger.error("sim %s: credential decryption failed (%s)", sim_id, type(e).__name__)
        _fail_run(
            sim_id,
            config,
            start_time,
            total,
            schema,
            "Could not decrypt credentials",
            {"queued", "running", "paused", "stopping"},
        )
        return

    # queued -> running (abort if it was stopped while queued); hb set atomically with the status
    try:
        started = retry_redis(
            lambda: state.transition(_r(), sim_id, "running", {"queued"}, hb=time.time(), errors=0), _sleep
        )
    except redis.RedisError:
        logger.error("sim %s: Redis unavailable, cannot start", sim_id)
        return
    if not started:
        logger.info("sim %s is no longer queued; skipping", sim_id)
        return

    # keep `hb` fresh even while a blocking sink call (connect/send) runs
    with HeartbeatThread(_r, status_key):
        _execute(sim_id, config, start_time, total, schema)


def _execute(sim_id, config, start_time, total, schema):
    status_key = f"sim_status:{sim_id}"
    try:
        limit = env_int("SDF_MAX_CONSECUTIVE_ERRORS", 20)
    except ValueError:
        limit = 20
    limit = max(1, limit)

    try:
        sink = get_sink(config, sim_id, Config.DATA_DIR)
    except Exception as e:
        msg = "Could not configure output sink: " + describe_error(e, config)
        logger.error("sim %s: %s", sim_id, msg)
        _fail_run(sim_id, config, start_time, total, schema, msg, {"running", "paused", "stopping"})
        return

    try:
        _r().hset(status_key, mapping={"total": total, "current": 0})
    except redis.RedisError as e:
        logger.warning("progress init failed: %s", type(e).__name__)

    rs = RunState()
    hb = Heartbeat(_r, status_key)
    try:
        _run_loop(sim_id, config, sink, rs, hb, limit)
    except BaseTimeoutException:
        rs.failed = True
        rs.errors += 1
        rs.last_error = "job timeout"
        logger.error("sim %s: job timeout, aborting run", sim_id)
    except Exception as e:  # unexpected bug: record it, still finalize
        rs.failed = True
        rs.errors += 1
        rs.last_error = describe_error(e, config)
        logger.error("sim %s: unexpected failure in run loop: %s", sim_id, rs.last_error, exc_info=tracebacks_enabled())
    finally:
        try:
            sink.close()
        except Exception as e:
            logger.warning("sim %s: closing sink failed: %s", sim_id, type(e).__name__)
            if not rs.last_error:
                rs.last_error = describe_error(e, config)

    if not rs.failed and not rs.stopped and rs.sent == 0 and rs.errors > 0:
        rs.failed = True  # every row failed: not a success, even below the consecutive-error limit
        rs.last_error = rs.last_error or "All rows failed"

    extra = {"errors": rs.errors, "current": rs.sent}
    if rs.last_error:
        extra["last_error"] = rs.last_error
    try:
        if rs.failed:
            retry_redis(
                lambda: state.transition(_r(), sim_id, "error", {"running", "paused", "stopping"}, **extra), _sleep
            )
        else:
            done = retry_redis(
                lambda: state.transition(_r(), sim_id, "completed", {"running", "paused"}, **extra),
                _sleep,
            )
            if not done:  # stop requested: the sink is closed now, so the output is final
                retry_redis(lambda: state.transition(_r(), sim_id, "stopped", {"stopping"}, **extra), _sleep)
    except redis.RedisError:
        logger.error("sim %s: could not persist final state", sim_id)

    _write_history(sim_id, config, start_time, total, schema, rs)
    logger.info("simulation %s finished", sim_id)


if __name__ == "__main__":
    logger.info("starting worker")
    Worker(["default"], connection=_r()).work()
