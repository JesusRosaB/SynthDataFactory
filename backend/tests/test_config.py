import importlib

import pytest

import config
import redis_client


@pytest.fixture
def reload_config(monkeypatch):
    def _reload(**env):
        for k in ("REDIS_HOST", "REDIS_PASSWORD", "AUTH_TOKEN_TTL_SECONDS"):
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        importlib.reload(config)
        redis_client.set_redis(None)
        return config.Config

    yield _reload
    monkeypatch.undo()
    importlib.reload(config)
    redis_client.set_redis(None)


def test_redis_client_uses_password(reload_config):
    reload_config(REDIS_PASSWORD="s3cret", REDIS_HOST="redis")
    # Reload rebinds config.Config; redis_client holds the old class, so patch it too.
    redis_client.Config = config.Config
    kwargs = redis_client.get_redis().connection_pool.connection_kwargs
    assert kwargs["password"] == "s3cret"
    assert kwargs["host"] == "redis"
    assert kwargs["port"] == 6379


def test_redis_client_without_password_passes_none(reload_config):
    reload_config(REDIS_PASSWORD="")
    redis_client.Config = config.Config
    kwargs = redis_client.get_redis().connection_pool.connection_kwargs
    assert kwargs.get("password") is None


def test_empty_int_env_falls_back_to_default(reload_config):
    cfg = reload_config(AUTH_TOKEN_TTL_SECONDS="")
    assert cfg.AUTH_TOKEN_TTL_SECONDS == 604800


def test_int_env_is_parsed(reload_config):
    cfg = reload_config(AUTH_TOKEN_TTL_SECONDS="120")
    assert cfg.AUTH_TOKEN_TTL_SECONDS == 120


def test_empty_env_vars_from_compose_fall_back(monkeypatch):
    """compose passes unset SDF_* vars as empty strings; every parser must treat that as default."""
    import logging

    import logging_setup
    from config import env_int
    from core import redaction

    for name in ("SDF_LOGIN_RATE_LIMIT", "SDF_REGISTER_RATE_LIMIT", "SDF_DOWNLOAD_TOKEN_RATE_LIMIT"):
        monkeypatch.setenv(name, "")
        assert env_int(name, 7) == 7
    monkeypatch.setenv("SDF_LOG_TRACEBACKS", "")
    assert redaction.tracebacks_enabled() is False
    monkeypatch.setenv("SDF_SECRET_KEY_FILE", "")
    importlib.reload(config)
    try:
        assert config.Config.SECRET_KEY_FILE.endswith(".sdf_secret_key")
    finally:
        monkeypatch.undo()
        importlib.reload(config)

    for raw, expected in (("", logging.INFO), ("debug", logging.DEBUG), ("nonsense", logging.INFO)):
        monkeypatch.setenv("SDF_LOG_LEVEL", raw)
        monkeypatch.setattr(logging_setup, "_configured", False)
        logging_setup.get_logger("t")
        assert logging.getLogger("sdf").level == expected
        logging.getLogger("sdf").handlers.clear()
    monkeypatch.undo()
