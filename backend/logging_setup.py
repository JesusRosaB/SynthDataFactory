import logging
import os
import sys

_configured = False


def get_logger(name: str) -> logging.Logger:
    global _configured
    if not _configured:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root = logging.getLogger("sdf")
        root.addHandler(handler)
        # SDF_LOG_LEVEL: unset/empty/unknown -> INFO
        level = logging.getLevelName((os.getenv("SDF_LOG_LEVEL") or "").strip().upper() or "INFO")
        root.setLevel(level if isinstance(level, int) else logging.INFO)
        root.propagate = False
        _configured = True
    return logging.getLogger(f"sdf.{name}")
