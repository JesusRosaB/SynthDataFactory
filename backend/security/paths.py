import os
import re

_INVALID = re.compile(r"[^A-Za-z0-9._-]+")
_DOTS = re.compile(r"\.{2,}")
_UNDERSCORES = re.compile(r"_{2,}")


def safe_name(value: str, fallback: str = "simulation", max_len: int = 64) -> str:
    """Reduce arbitrary text to a safe file-name component ([A-Za-z0-9._-])."""
    text = _INVALID.sub("_", str(value or ""))
    text = _DOTS.sub("_", text)
    text = _UNDERSCORES.sub("_", text)
    text = text.strip("._")[:max_len].strip("._")
    return text or fallback


def resolve_inside(base_dir: str, filename: str) -> str:
    """Join filename to base_dir and ensure the real path stays inside base_dir."""
    if "\x00" in filename or "\x00" in base_dir:
        raise ValueError("Invalid path")
    if os.path.isabs(filename) or filename.startswith(("/", "\\")):
        raise ValueError("Absolute paths are not allowed")
    base = os.path.realpath(base_dir)
    target = os.path.realpath(os.path.join(base, filename))
    if os.path.commonpath([base, target]) != base or target == base:
        raise ValueError("Path escapes base directory")
    return target
