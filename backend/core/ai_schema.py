"""Normalize LLM-produced field definitions into valid FieldSchema input.

`normalize_ai_field` is total: it never raises and always returns a dict that
`main.FieldSchema(**result)` accepts.
"""

import logging
import math

logger = logging.getLogger(__name__)

ALLOWED = set(
    (
        "int float name email city country phone address company job ip_address latitude longitude "
        "credit_card iban url choice datetime uuid timeseries"
    ).split()
)
ALIASES = {
    "integer": "int",
    "number": "float",
    "categorical": "choice",
    "enum": "choice",
    "string": "name",
    "text": "name",
    "timestamp": "datetime",
    "date": "datetime",
}
NUMERIC_TYPES = {"int", "float"}
TIMESERIES_KEYS = ("base_value", "trend_slope", "seasonal_amplitude", "seasonal_period", "noise_level")
MAX_OPTIONS = 100


def _num(v):
    """Finite float from a number or numeric string, else None (bools are not numbers)."""
    if isinstance(v, bool):
        return None
    try:
        if isinstance(v, str):
            v = v.strip()
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _default(index: int) -> dict:
    return {"name": f"field_{index}", "type": "name"}


def _normalize(raw: dict, index: int) -> dict:
    out = {}
    name = raw.get("name")
    out["name"] = name.strip() if isinstance(name, str) and name.strip() else f"field_{index}"

    t = raw.get("type")
    t = t.strip().lower() if isinstance(t, str) else ""
    options = raw.get("options")
    weights = raw.get("weights")
    mn, mx = _num(raw.get("min")), _num(raw.get("max"))
    if t in ("boolean", "bool"):
        t, options, weights = "choice", ["true", "false"], None
    t = ALIASES.get(t, t)
    if t not in ALLOWED:
        t = "float" if (mn is not None or mx is not None) else "name"

    if t == "choice":
        opts = []
        if isinstance(options, list):
            opts = [s for s in (str(o).strip() for o in options if isinstance(o, (str, int, float))) if s]
            opts = opts[:MAX_OPTIONS]
        if opts:
            out["options"] = opts
            w = [_num(x) for x in weights] if isinstance(weights, list) else None
            if (
                w
                and len(w) == len(options if isinstance(options, list) else [])
                and len(w) == len(opts)
                and all(x is not None and x >= 0 for x in w)
                and math.isfinite(sum(w))
                and sum(w) > 0
            ):
                out["weights"] = w
        else:
            t = "name"
    out["type"] = t

    if t in NUMERIC_TYPES:
        if mn is not None and mx is not None and mn > mx:
            mn = mx = None
        if mn is not None:
            out["min"] = mn
        if mx is not None:
            out["max"] = mx

    if t == "timeseries":
        for k in TIMESERIES_KEYS:
            v = _num(raw.get(k))
            if v is not None:
                out[k] = v

    npct = _num(raw.get("null_percentage"))
    if npct is not None and 0 <= npct <= 100:
        out["null_percentage"] = int(npct)
    return out


def normalize_ai_field(raw, index: int = 0) -> dict:
    try:
        if not isinstance(raw, dict):
            return _default(index)
        return _normalize(raw, index)
    except Exception:
        logger.warning("Could not normalize AI-generated field at index %s; using default", index)
        return _default(index)
