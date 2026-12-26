"""Atomic simulation state machine and per-user simulation index (Redis)."""

TERMINAL = {"completed", "stopped", "error"}

ALLOWED = {
    "queued": {"running", "stopped", "error"},
    "running": {"paused", "stopping", "stopped", "completed", "error"},
    "paused": {"running", "stopping", "stopped", "error"},
    # stop requested: the worker moves it to `stopped` only after the sink is flushed and closed
    "stopping": {"stopped", "error"},
}


def _key(sim_id: str) -> str:
    return f"sim_status:{sim_id}"


def _dec(v):
    return v.decode("utf-8") if isinstance(v, bytes) else v


def _default_allowed_from(to: str) -> set[str]:
    return {src for src, dests in ALLOWED.items() if to in dests}


def get_status(r, sim_id: str) -> str | None:
    return _dec(r.hget(_key(sim_id), "status"))


def transition(r, sim_id: str, to: str, allowed_from: set[str] | None = None, **extra) -> bool:
    """Atomically move a simulation to `to` (WATCH/MULTI/EXEC, retried on conflict).

    Returns False, without writing, when the key is missing or the current status is not
    allowed (explicit `allowed_from` is intersected with the transition table).
    """
    key = _key(sim_id)
    legal = _default_allowed_from(to)
    allowed = legal if allowed_from is None else (set(allowed_from) & legal)
    mapping = {"status": to}
    mapping.update({k: str(v) for k, v in extra.items()})

    def fn(pipe):
        current = _dec(pipe.hget(key, "status"))
        if current is None or current not in allowed:
            return False
        pipe.multi()
        pipe.hset(key, mapping=mapping)
        return True

    result = r.transaction(fn, key, value_from_callable=True)
    return bool(result)


def register_sim(r, user: str, sim_id: str) -> None:
    r.sadd(f"user_sims:{user}", sim_id)


def list_user_sims(r, user: str) -> dict[str, dict[str, str]]:
    """Decoded status hashes (without `owner`) for the user's sims; prunes dangling index entries."""
    index = f"user_sims:{user}"
    results: dict[str, dict[str, str]] = {}
    for raw in r.smembers(index):
        sid = _dec(raw)
        data = r.hgetall(_key(sid))
        if not data:
            r.srem(index, sid)
            continue
        results[sid] = {_dec(k): _dec(v) for k, v in data.items() if _dec(k) != "owner"}
    return results
