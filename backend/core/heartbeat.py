"""Worker liveness marker (`hb` field) and Redis-tolerant helpers."""

import threading
import time

import redis

from logging_setup import get_logger

logger = get_logger("heartbeat")


class Heartbeat:
    """Writes epoch seconds to the `hb` field at most every `interval` seconds (unless forced)."""

    def __init__(self, get_redis, key: str, interval: float = 1.0):
        self._get_redis = get_redis
        self._key = key
        self._interval = interval
        self._last = None

    def beat(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and self._last is not None and now - self._last < self._interval:
            return
        self._last = now
        try:
            self._get_redis().hset(self._key, "hb", time.time())
        except redis.RedisError as e:
            logger.warning("heartbeat write failed: %s", type(e).__name__)


def retry_redis(fn, sleep, delays=(0.2, 0.5, 1.0)):
    """Run `fn` up to len(delays) times, sleeping between attempts; re-raises the last RedisError."""
    for attempt, delay in enumerate(delays):
        try:
            return fn()
        except redis.RedisError as e:
            logger.warning("redis call failed (attempt %d/%d): %s", attempt + 1, len(delays), type(e).__name__)
            if attempt == len(delays) - 1:
                raise
            sleep(delay)


class HeartbeatThread:
    """Daemon thread refreshing `hb` every `interval` s, independent of blocking sink calls.

    Each beat is a WATCH/MULTI write that only happens if the status hash still exists, so a
    deleted simulation is never resurrected. If the process dies the beats stop (stale detection).
    """

    def __init__(self, get_redis, key: str, interval: float = 1.5):
        self._get_redis = get_redis
        self._key = key
        self._interval = interval
        self._stop = threading.Event()
        self._thread = None

    def _beat(self) -> None:
        key = self._key

        def fn(pipe):
            if not pipe.exists(key):
                return
            pipe.multi()
            pipe.hset(key, "hb", time.time())

        try:
            self._get_redis().transaction(fn, key)
        except redis.RedisError as e:
            logger.warning("heartbeat thread write failed: %s", type(e).__name__)
        except Exception as e:  # never let the beat thread die
            logger.warning("heartbeat thread error: %s", type(e).__name__)

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            self._beat()

    def start(self):
        if self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="sdf-heartbeat", daemon=True)
            self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None and t is not threading.current_thread():
            t.join(timeout=5)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False
