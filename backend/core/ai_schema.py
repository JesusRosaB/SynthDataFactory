"""Normalize LLM-produced field definitions into valid FieldSchema input."""

import math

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


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def normalize_ai_field(raw: dict) -> dict:
    f = dict(raw)
    t = str(f.get("type", "")).strip().lower()
    if t in ("boolean", "bool"):
        t = "choice"
        f["options"] = ["true", "false"]
        f.pop("weights", None)
    t = ALIASES.get(t, t)
    if t not in ALLOWED:
        t = "float" if _num(f.get("min")) or _num(f.get("max")) else "name"
    opts = f.get("options")
    if t == "choice" and not (isinstance(opts, list) and opts):
        t = "name"
    f["type"] = t
    if t == "choice":
        f["options"] = [str(o) for o in f["options"]]
    w = f.get("weights")
    if w is not None:
        ok = (
            t == "choice"
            and isinstance(w, list)
            and len(w) == len(f["options"])
            and all(_num(x) and x >= 0 for x in w)
            and sum(w) > 0
        )
        if not ok:
            f.pop("weights", None)
    if _num(f.get("min")) and _num(f.get("max")) and f["min"] > f["max"]:
        f.pop("min")
        f.pop("max")
    return f
