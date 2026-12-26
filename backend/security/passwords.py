"""Password hashing: argon2id with transparent migration from legacy salted SHA-256."""

import hashlib
import hmac
from typing import Optional, Tuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored: str, salt: Optional[str] = None) -> Tuple[bool, bool]:
    """Return (ok, needs_rehash)."""
    if stored.startswith("$argon2"):
        try:
            _hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False, False
        return True, _hasher.check_needs_rehash(stored)

    legacy = hashlib.sha256(((salt or "") + password).encode("utf-8")).hexdigest()
    if hmac.compare_digest(legacy, stored):
        return True, True
    return False, False
