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
