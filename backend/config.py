import logging
import os

_warned: set[str] = set()


def env_int(name: str, default: int) -> int:
    """Read an int env var; unset, empty (compose `${VAR:-}`) or non-numeric means default."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        if name not in _warned:
            _warned.add(name)
            logging.getLogger("sdf.config").warning("%s is not an integer; using default %s", name, default)
        return default


class Config:
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = env_int("REDIS_PORT", 6379)
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
    DATA_DIR = "/app/data_output"
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    SECRET_KEY = os.getenv("SDF_SECRET_KEY", "")
    SECRET_KEY_FILE = os.getenv("SDF_SECRET_KEY_FILE") or os.path.join(DATA_DIR, ".sdf_secret_key")
    AUTH_TOKEN_TTL_SECONDS = env_int("AUTH_TOKEN_TTL_SECONDS", 604800)
