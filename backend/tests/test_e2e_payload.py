"""API payload -> RQ job args -> worker -> output file (fakeredis, no Docker)."""

import csv
import json

import pytest
import rq.job
from cryptography.fernet import Fernet
from rq import Queue

import worker
from tests.conftest import auth_headers


@pytest.fixture
def env(client, fake_redis, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main.Config, "SECRET_KEY", Fernet.generate_key().decode())
    return client, auth_headers(client), fake_redis, tmp_path


def run_via_api(env, fields, total=20, **extra):
    client, h, r, out = env
    body = {
        "simulation_name": "e2e",
        "total_records": total,
        "target_type": "file",
        "file_format": "csv",
        "schema_fields": fields,
        **extra,
    }
    resp = client.post("/api/simulation/start", json=body, headers=h)
    assert resp.status_code == 200, resp.text
    sim_id = resp.json()["sim_id"]
    job = rq.job.Job.fetch(Queue(connection=r).job_ids[0], connection=r)
    worker.simulation_task(*job.args)
    status = {k.decode(): v.decode() for k, v in r.hgetall(f"sim_status:{sim_id}").items()}
    files = list(out.glob(f"*{sim_id}.csv"))
    return status, files


def test_blank_timeseries_int_float_params_complete(env):
    fields = [
        {"name": "ts", "type": "timeseries", "base_value": "", "noise_level": None},
        {"name": "i", "type": "int", "min": "", "max": ""},
        {"name": "f", "type": "float"},
    ]
    status, files = run_via_api(env, fields, total=20)
    assert status["status"] == "completed", status
    assert status["errors"] == "0"
    rows = list(csv.DictReader(files[0].open(encoding="utf-8")))
    assert len(rows) == 20
    assert all(float(r["ts"]) == 50.0 for r in rows)
    assert all(0 <= int(r["i"]) <= 100 and 0 <= float(r["f"]) <= 100 for r in rows)


def test_timeseries_explicit_params_still_applied(env):
    fields = [{"name": "ts", "type": "timeseries", "base_value": 10, "trend_slope": 1}]
    status, files = run_via_api(env, fields, total=5)
    assert status["status"] == "completed"
    rows = list(csv.DictReader(files[0].open(encoding="utf-8")))
    assert [float(r["ts"]) for r in rows] == [10, 11, 12, 13, 14]


def test_json_output_for_blank_params(env):
    client, h, r, out = env
    fields = [{"name": "ts", "type": "timeseries", "seasonal_period": ""}]
    status, _ = run_via_api(env, fields, total=3, file_format="json")
    assert status["status"] == "completed"
    f = next(out.glob("*.json"))
    assert len(json.loads(f.read_text(encoding="utf-8"))) == 3
