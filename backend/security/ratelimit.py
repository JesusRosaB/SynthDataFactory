"""Fixed-window rate limiter backed by Redis (`rl:{key}` counters)."""

import logging

import redis

from redis_client import get_redis

log = logging.getLogger(__name__)


def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Count one attempt; True when allowed. limit <= 0 disables. Fails open on Redis errors."""
    if limit <= 0:
        return True
    rkey = f"rl:{key}"
    try:
        r = get_redis()
        pipe = r.pipeline()
        pipe.incr(rkey)
        pipe.ttl(rkey)
        count, ttl = pipe.execute()
        if count == 1 or ttl == -1:  # new window, or repair a key orphaned without TTL
            r.expire(rkey, window_seconds)
        return int(count) <= limit
    except redis.RedisError as exc:
        log.warning("rate limiter unavailable, allowing request: %s", exc)
        return True


def retry_after(key: str, window_seconds: int) -> int:
    """Seconds left in the window (at least 1)."""
    try:
        ttl = int(get_redis().ttl(f"rl:{key}"))
    except redis.RedisError:
        return window_seconds
    return max(ttl, 1)


def reset(key: str) -> None:
    try:
        get_redis().delete(f"rl:{key}")
    except redis.RedisError as exc:
        log.warning("rate limiter reset failed: %s", exc)
