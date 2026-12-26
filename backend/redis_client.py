"""Lazy Redis accessor. Importing this module never opens a connection."""

import redis

from config import Config

_conn = None


def get_redis() -> redis.Redis:
    global _conn
    if _conn is None:
        _conn = redis.Redis(host=Config.REDIS_HOST, port=Config.REDIS_PORT, password=Config.REDIS_PASSWORD)
    return _conn


def set_redis(conn) -> None:
    global _conn
    _conn = conn
