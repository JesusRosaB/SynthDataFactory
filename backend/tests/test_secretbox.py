import json
import os
import threading

import pytest
import rq
from cryptography.fernet import Fernet

from config import Config
from security import secretbox
from tests.conftest import auth_headers

SIM = {
    "target_type": "postgres",
    "postgres_host": "db",
    "postgres_user": "u",
    "postgres_password": "hunter2",
    "mysql_password": "mypw",
    "mongodb_uri": "mongodb://user:s3cret@host:27017",
    "api_token": "tok123",
    "total_records": 5,
}


@pytest.fixture(autouse=True)
def key_env(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "SECRET_KEY", "")
    monkeypatch.setattr(Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(Config, "SECRET_KEY_FILE", str(tmp_path / ".sdf_secret_key"))
    return tmp_path


def test_roundtrip_and_no_plaintext():
    enc = secretbox.encrypt_secrets(SIM)
    dumped = json.dumps(enc)
    for plain in ("hunter2", "mypw", "s3cret", "tok123"):
        assert plain not in dumped
    assert enc["postgres_host"] == "db" and enc["total_records"] == 5
    assert enc["postgres_password"].startswith("enc:")
    assert SIM["postgres_password"] == "hunter2"  # input not mutated
    assert secretbox.decrypt_secrets(enc) == SIM


def test_empty_and_none_untouched():
    cfg = {"postgres_password": None, "mysql_password": "", "mongodb_uri": None}
    assert secretbox.encrypt_secrets(cfg) == cfg


def test_idempotent_encrypt_and_plain_decrypt():
    once = secretbox.encrypt_secrets(SIM)
    assert secretbox.encrypt_secrets(once) == once
    assert secretbox.decrypt_secrets(SIM) == SIM


def test_wrong_key_raises_value_error(monkeypatch):
    enc = secretbox.encrypt_secrets(SIM)
    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    with pytest.raises(ValueError, match="decrypt"):
        secretbox.decrypt_secrets(enc)


def test_corrupt_token_raises_value_error():
    with pytest.raises(ValueError):
        secretbox.decrypt_secrets({"postgres_password": "enc:garbage"})


def test_env_key_used(monkeypatch, key_env):
    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    secretbox.encrypt_secrets(SIM)
    assert not (key_env / ".sdf_secret_key").exists()


def test_key_file_generated_persisted_and_warned(key_env, caplog):
    with caplog.at_level("WARNING"):
        enc = secretbox.encrypt_secrets(SIM)
    path = key_env / ".sdf_secret_key"
    assert path.exists()
    assert any("SDF_SECRET_KEY" in r.getMessage() for r in caplog.records)
    if os.name != "nt":
        assert (path.stat().st_mode & 0o777) == 0o600
    # second call reuses same key
    assert secretbox.decrypt_secrets(enc) == SIM
    assert [p.name for p in key_env.iterdir()] == [".sdf_secret_key"]


def test_existing_key_file_never_overwritten(key_env):
    key = Fernet.generate_key()
    (key_env / ".sdf_secret_key").write_bytes(key)
    secretbox.get_fernet()
    assert (key_env / ".sdf_secret_key").read_bytes() == key


def test_concurrent_generation_converges(key_env):
    results = []

    def run():
        results.append(secretbox.encrypt_secrets({"postgres_password": "x"})["postgres_password"])

    threads = [threading.Thread(target=run) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    for token in results:
        assert secretbox.decrypt_secrets({"postgres_password": token}) == {"postgres_password": "x"}


def _start_payload(**extra):
    p = {
        "simulation_name": "s",
        "target_type": "postgres",
        "total_records": 3,
        "postgres_host": "db",
        "postgres_db": "d",
        "postgres_user": "u",
        "postgres_password": "hunter2",
        "mongodb_uri": "mongodb://user:s3cret@host:27017",
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    p.update(extra)
    return p


def test_start_enqueues_encrypted_and_worker_decrypts(client, fake_redis, monkeypatch):
    headers = auth_headers(client)
    r = client.post("/api/simulation/start", json=_start_payload(), headers=headers)
    assert r.status_code == 200, r.text
    jobs = rq.Queue(connection=fake_redis).jobs
    assert len(jobs) == 1
    blob = repr(jobs[0].args)
    assert "hunter2" not in blob and "s3cret" not in blob
    assert "enc:" in blob

    import worker

    seen = {}

    def stub_get_sink(config, sim_id, data_dir):
        seen.update(config)
        raise RuntimeError("stop here")

    monkeypatch.setattr(worker, "get_sink", stub_get_sink)
    worker.simulation_task(*jobs[0].args)
    assert seen["postgres_password"] == "hunter2"
    assert seen["mongodb_uri"] == "mongodb://user:s3cret@host:27017"


def test_worker_decrypt_failure_sets_error(fake_redis, monkeypatch):
    import worker

    enc = secretbox.encrypt_secrets({"postgres_password": "x", "target_type": "file"})
    monkeypatch.setattr(Config, "SECRET_KEY", Fernet.generate_key().decode())
    called = []
    fake_redis.hset("sim_status:abc12345", mapping={"owner": "alice", "status": "queued"})
    monkeypatch.setattr(worker, "get_sink", lambda *a, **k: called.append(1))
    worker.simulation_task("abc12345", enc)
    assert fake_redis.hget("sim_status:abc12345", "status") == b"error"
    assert not called


def test_all_endpoint_exposes_no_config_values(client, fake_redis):
    headers = auth_headers(client)
    client.post("/api/simulation/start", json=_start_payload(), headers=headers)
    body = client.get("/api/simulation/all", headers=headers).text
    for secret in ("hunter2", "s3cret", "enc:", "postgres_password", "mongodb_uri"):
        assert secret not in body


def test_key_file_not_listed_or_downloadable(client, key_env):
    headers = auth_headers(client)
    secretbox.get_fernet()
    assert (key_env / ".sdf_secret_key").exists()
    assert client.get("/api/files", headers=headers).json() == {"files": []}
    for name in (".sdf_secret_key", "%2Esdf_secret_key", "..%2F.sdf_secret_key"):
        assert client.get(f"/api/files/download/{name}", headers=headers).status_code == 404
