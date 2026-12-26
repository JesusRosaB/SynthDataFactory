"""Strip credentials from text that may end up in logs, Redis or API responses."""

import os
import re

from security.secretbox import _is_secret_key

_URL_CREDS = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*://)[^/\s]*@")
_MAX_INPUT = 4096
_KV_SECRET = re.compile(r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key)(\s*[=:]\s*)\S+")


def secret_values(config: dict | None) -> list[str]:
    if not config:
        return []
    vals = [v for k, v in config.items() if _is_secret_key(k) and isinstance(v, str) and v]
    return sorted(set(vals), key=len, reverse=True)


def redact(text, config: dict | None = None, limit: int = 300) -> str:
    out = str(text)[:_MAX_INPUT]
    for val in secret_values(config):
        out = out.replace(val, "***")
    out = _URL_CREDS.sub(r"\1***@", out)
    out = _KV_SECRET.sub(r"\1\2***", out)
    return out[:limit]


def describe_error(exc: BaseException, config: dict | None = None, limit: int = 300) -> str:
    """`TypeName: redacted message`, truncated."""
    return redact(f"{type(exc).__name__}: {exc}", config, limit)


def tracebacks_enabled() -> bool:
    """Tracebacks carry raw driver text; only logged when SDF_LOG_TRACEBACKS is truthy."""
    return os.getenv("SDF_LOG_TRACEBACKS", "").strip().lower() in ("1", "true", "yes", "on")
