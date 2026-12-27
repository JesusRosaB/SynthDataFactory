"""Per-user quotas enforced when a simulation is started."""

import os

from config import Config, env_int
from core import state
from security.paths import file_owner, owner_key

ACTIVE_STATUSES = {"queued", "running", "paused", "stopping"}


class QuotaError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def user_storage_bytes(user: str, data_dir: str) -> int:
    """Total size of the files in data_dir owned by `user` (dotfiles ignored)."""
    owner = owner_key(user)
    total = 0
    try:
        entries = list(os.scandir(data_dir))
    except FileNotFoundError:
        return 0
    for entry in entries:
        if entry.name.startswith(".") or file_owner(entry.name) != owner:
            continue
        try:
            if entry.is_file(follow_symlinks=False):
                total += os.lstat(entry.path).st_size  # fresh size (DirEntry.stat can lag on Windows)
        except OSError:
            continue
    return total


def count_active_simulations(user: str, redis_conn) -> int:
    """Active (queued/running/paused) simulations of `user`, read from the per-user index."""
    sims = state.list_user_sims(redis_conn, user)
    return sum(1 for d in sims.values() if d.get("status") in ACTIVE_STATUSES)


def job_timeout_seconds() -> int:
    return env_int("SDF_JOB_TIMEOUT_SECONDS", 86400)


def check_start(user: str, config: dict, redis_conn, data_dir: str | None = None) -> None:
    max_records = env_int("SDF_MAX_RECORDS", 10_000_000)
    max_devices = env_int("SDF_MAX_DEVICES", 10_000)
    max_concurrent = env_int("SDF_MAX_CONCURRENT_PER_USER", 5)
    max_storage_mb = env_int("SDF_MAX_USER_STORAGE_MB", 2048)

    if int(config.get("total_records") or 0) > max_records:
        raise QuotaError(422, f"total_records exceeds the maximum of {max_records}")
    duration = float(config.get("total_records") or 0) * float(config.get("delay_seconds") or 0)
    job_timeout = job_timeout_seconds()
    if duration > job_timeout:
        raise QuotaError(
            422,
            f"total_records * delay_seconds ({duration:.0f} s) exceeds the job timeout of {job_timeout} s; "
            "reduce the records or the delay",
        )
    if int(config.get("device_count") or 1) > max_devices:
        raise QuotaError(422, f"device_count exceeds the maximum of {max_devices}")
    if count_active_simulations(user, redis_conn) >= max_concurrent:
        raise QuotaError(429, f"Too many concurrent simulations (limit {max_concurrent})")
    if user_storage_bytes(user, data_dir or Config.DATA_DIR) >= max_storage_mb * 1024 * 1024:
        raise QuotaError(429, f"Storage quota exceeded ({max_storage_mb} MB)")
