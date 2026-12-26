import os


def env_int(name: str, default: int) -> int:
    """Read an int env var; unset or empty (e.g. compose `${VAR:-}`) means default."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


class Config:
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = env_int("REDIS_PORT", 6379)
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
    DATA_DIR = "/app/data_output"
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    SECRET_KEY = os.getenv("SDF_SECRET_KEY", "")
    SECRET_KEY_FILE = os.getenv("SDF_SECRET_KEY_FILE") or os.path.join(DATA_DIR, ".sdf_secret_key")
    AUTH_TOKEN_TTL_SECONDS = env_int("AUTH_TOKEN_TTL_SECONDS", 604800)
