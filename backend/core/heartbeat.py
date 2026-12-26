"""Worker liveness marker (`hb` field) and Redis-tolerant helpers."""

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
