"""Per-user quotas enforced when a simulation is started."""

import os

from config import Config, env_int
from security.paths import file_owner, owner_key

ACTIVE_STATUSES = {"queued", "running", "paused"}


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
                total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


def count_active_simulations(user: str, redis_conn) -> int:
    """Active (queued/running/paused) simulations of `user`. Single swap point for a per-user index."""
    count = 0
    for key in redis_conn.scan_iter(match="sim_status:*", count=500):
        owner, status = redis_conn.hmget(key, "owner", "status")
        owner = owner.decode("utf-8") if isinstance(owner, bytes) else owner
        status = status.decode("utf-8") if isinstance(status, bytes) else status
        if owner == user and status in ACTIVE_STATUSES:
            count += 1
    return count


def job_timeout_seconds() -> int:
    return env_int("SDF_JOB_TIMEOUT_SECONDS", 86400)


def check_start(user: str, config: dict, redis_conn, data_dir: str | None = None) -> None:
    max_records = env_int("SDF_MAX_RECORDS", 10_000_000)
    max_devices = env_int("SDF_MAX_DEVICES", 10_000)
    max_concurrent = env_int("SDF_MAX_CONCURRENT_PER_USER", 5)
    max_storage_mb = env_int("SDF_MAX_USER_STORAGE_MB", 2048)

    if int(config.get("total_records") or 0) > max_records:
        raise QuotaError(422, f"total_records exceeds the maximum of {max_records}")
    if int(config.get("device_count") or 1) > max_devices:
        raise QuotaError(422, f"device_count exceeds the maximum of {max_devices}")
    if count_active_simulations(user, redis_conn) >= max_concurrent:
        raise QuotaError(429, f"Too many concurrent simulations (limit {max_concurrent})")
    if user_storage_bytes(user, data_dir or Config.DATA_DIR) >= max_storage_mb * 1024 * 1024:
        raise QuotaError(429, f"Storage quota exceeded ({max_storage_mb} MB)")
