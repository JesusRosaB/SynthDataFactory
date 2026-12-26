import os


class Config:
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = 6379
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
    DATA_DIR = "/app/data_output"
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    SECRET_KEY = os.getenv("SDF_SECRET_KEY", "")
    SECRET_KEY_FILE = os.getenv("SDF_SECRET_KEY_FILE") or os.path.join(DATA_DIR, ".sdf_secret_key")
    AUTH_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "604800"))
