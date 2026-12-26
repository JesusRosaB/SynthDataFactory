"""Symmetric encryption of credentials embedded in queued job payloads."""

import logging
import os
import tempfile

from cryptography.fernet import Fernet, InvalidToken

from config import Config

logger = logging.getLogger(__name__)

SECRET_KEYS = {"postgres_password", "mysql_password", "mongodb_uri", "http_url"}
_PREFIX = "enc:"


def _is_secret_key(key) -> bool:
    return isinstance(key, str) and (key in SECRET_KEYS or key.endswith(("_password", "_token")))


def _read_key(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read().strip()


def _load_or_create_key_file(path: str) -> bytes:
    if os.path.exists(path):
        return _read_key(path)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    key = Fernet.generate_key()
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".sdf_key_")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(key)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        try:
            # os.link fails if the target exists, so a racing process never
            # overwrites a key another process already published.
            os.link(tmp, path)
        except FileExistsError:
            return _read_key(path)
        except OSError:
            if os.path.exists(path):
                return _read_key(path)
            os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    logger.warning(
        "SDF_SECRET_KEY is not set: generated a new secret key and stored it at %s. "
        "Set SDF_SECRET_KEY explicitly in production and keep this key private.",
        path,
    )
    return key


def get_fernet() -> Fernet:
    key = Config.SECRET_KEY
    if key:
        key_bytes = key.encode() if isinstance(key, str) else key
    else:
        key_bytes = _load_or_create_key_file(Config.SECRET_KEY_FILE)
    try:
        return Fernet(key_bytes)
    except (ValueError, TypeError) as e:
        raise ValueError(f"Invalid secret key (must be a urlsafe base64 Fernet key): {e}") from None


def encrypt_secrets(config: dict) -> dict:
    out = dict(config)
    f = None
    for k, v in config.items():
        if not _is_secret_key(k) or not isinstance(v, str) or not v or v.startswith(_PREFIX):
            continue
        f = f or get_fernet()
        out[k] = _PREFIX + f.encrypt(v.encode()).decode()
    return out


def decrypt_secrets(config: dict) -> dict:
    out = dict(config)
    f = None
    for k, v in config.items():
        if not _is_secret_key(k) or not isinstance(v, str) or not v.startswith(_PREFIX):
            continue
        f = f or get_fernet()
        try:
            out[k] = f.decrypt(v[len(_PREFIX) :].encode()).decode()
        except InvalidToken:
            raise ValueError(f"Cannot decrypt secret field {k!r}: wrong SDF_SECRET_KEY or corrupt token") from None
    return out
