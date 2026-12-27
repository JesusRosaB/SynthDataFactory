import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from tests.conftest import auth_headers

UI_TYPES = (
    "int float name email city country phone address company job ip_address latitude longitude "
    "credit_card iban url choice datetime uuid timeseries"
).split()


def body(**over):
    b = {
        "simulation_name": "t",
        "total_records": 10,
        "target_type": "file",
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    b.update(over)
    return b


@pytest.fixture
def env(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main.Config, "SECRET_KEY", Fernet.generate_key().decode())
    return client, auth_headers(client)


def post(env, **over):
    client, h = env
    return client.post("/api/simulation/start", json=body(**over), headers=h)


def test_valid_file_config_accepted(env):
    assert post(env).status_code == 200


@pytest.mark.parametrize("t", UI_TYPES)
def test_every_ui_field_type_accepted(env, t):
    f = {"name": "a", "type": t}
    if t == "choice":
        f["options"] = ["x", "y"]
    assert post(env, schema_fields=[f]).status_code == 200


def test_ui_field_types_match_html_select():
    import re
    from pathlib import Path

    import main

    html = (Path(__file__).resolve().parents[2] / "frontend/src/index.html").read_text(encoding="utf-8")
    ui = set(re.findall(r'<option value="(\w+)">\{\{ txt\.types\.', html))
    assert ui and ui == set(main.ALLOWED_FIELD_TYPES) == set(UI_TYPES)


def test_unknown_field_type_422(env):
    r = post(env, schema_fields=[{"name": "a", "type": "integer"}])
    assert r.status_code == 422


def test_unknown_target_422(env):
    assert post(env, target_type="ftp").status_code == 422


def test_bad_file_format_422(env):
    assert post(env, file_format="yaml").status_code == 422


@pytest.mark.parametrize(
    "target,missing",
    [
        ("mqtt", ["mqtt_host", "mqtt_topic"]),
        ("kafka", ["kafka_bootstrap", "kafka_topic"]),
        ("http", ["http_url"]),
        ("rabbitmq", ["rabbitmq_host", "rabbitmq_queue"]),
        ("postgres", ["postgres_host", "postgres_db", "postgres_user", "postgres_password"]),
        ("mongodb", ["mongodb_db"]),
        ("mysql", ["mysql_host", "mysql_db", "mysql_user", "mysql_password"]),
    ],
)
def test_missing_target_fields_named(env, target, missing):
    r = post(env, target_type=target)
    assert r.status_code == 422
    text = r.text
    for m in missing:
        assert m in text


def test_kafka_missing_bootstrap_only(env):
    r = post(env, target_type="kafka", kafka_topic="t")
    assert r.status_code == 422
    assert "requires: kafka_bootstrap" in r.json()["detail"][0]["msg"]


def test_blank_required_field_rejected(env):
    r = post(env, target_type="kafka", kafka_bootstrap="  ", kafka_topic="t")
    assert r.status_code == 422


def test_choice_requires_options(env):
    assert post(env, schema_fields=[{"name": "c", "type": "choice"}]).status_code == 422
    assert post(env, schema_fields=[{"name": "c", "type": "choice", "options": []}]).status_code == 422


def test_weights_length_mismatch(env):
    f = {"name": "c", "type": "choice", "options": ["a", "b"], "weights": [1]}
    assert post(env, schema_fields=[f]).status_code == 422


@pytest.mark.parametrize("w", [[-1, 2], [0, 0]])
def test_weights_negative_or_zero_sum(env, w):
    f = {"name": "c", "type": "choice", "options": ["a", "b"], "weights": w}
    assert post(env, schema_fields=[f]).status_code == 422


def test_min_greater_than_max(env):
    f = {"name": "a", "type": "int", "min": 5, "max": 1}
    assert post(env, schema_fields=[f]).status_code == 422


@pytest.mark.parametrize("extra", [{"max": -4}, {"max": -1, "min": None}, {"max": -4, "min": ""}])
def test_int_max_below_default_min_rejected(env, extra):
    f = {"name": "a", "type": "int", **extra}
    assert post(env, schema_fields=[f]).status_code == 422


def test_int_negative_range_and_float_negative_max_ok(env):
    assert post(env, schema_fields=[{"name": "a", "type": "int", "min": -10, "max": -4}]).status_code == 200
    assert post(env, schema_fields=[{"name": "a", "type": "int", "max": 0}]).status_code == 200
    assert post(env, schema_fields=[{"name": "a", "type": "float", "max": -4}]).status_code == 200


def test_valid_choice_with_weights(env):
    f = {"name": "c", "type": "choice", "options": ["a", "b"], "weights": [1, 3]}
    assert post(env, schema_fields=[f]).status_code == 200


def test_timeseries_params_survive_dict():
    import main

    cfg = main.SimConfig(
        **body(
            schema_fields=[
                {
                    "name": "t",
                    "type": "timeseries",
                    "base_value": 20.5,
                    "trend_slope": 0.1,
                    "seasonal_amplitude": 3,
                    "seasonal_period": 24,
                    "noise_level": 0.5,
                }
            ]
        )
    )
    f = cfg.dict()["schema_fields"][0]
    assert (f["base_value"], f["trend_slope"], f["seasonal_amplitude"]) == (20.5, 0.1, 3.0)
    assert (f["seasonal_period"], f["noise_level"]) == (24.0, 0.5)


def test_config_dict_enums_are_plain_strings():
    import main

    d = main.SimConfig(**body(file_format="csv")).dict()
    assert type(d["target_type"]) is str and type(d["file_format"]) is str


def test_error_names_field_in_model(monkeypatch):
    import main

    with pytest.raises(ValidationError, match="kafka_bootstrap"):
        main.SimConfig(**body(target_type="kafka"))


def test_encrypt_failure_leaves_no_ghost_sim(env, monkeypatch, fake_redis):
    from security import secretbox

    def boom(_):
        raise RuntimeError("no key")

    monkeypatch.setattr(secretbox, "encrypt_secrets", boom)
    r = post(env)
    assert r.status_code >= 400
    assert "detail" in r.json()
    assert fake_redis.keys("sim_status:*") == []


def test_empty_weights_treated_as_absent(env):
    f = {"name": "c", "type": "choice", "options": ["a", "b"], "weights": []}
    assert post(env, schema_fields=[f]).status_code == 200


def test_non_finite_weights_rejected():
    import main

    with pytest.raises(ValidationError, match="finite"):
        main.FieldSchema(name="c", type="choice", options=["a", "b"], weights=[float("inf"), 1])


# ---- release hardening: blanks, non-finite, caps, null defaults ----

TS = ("base_value", "trend_slope", "seasonal_amplitude", "seasonal_period", "noise_level")


def test_blank_numeric_params_coerced_not_422(env):
    f = {"name": "t", "type": "timeseries", **{k: "" for k in TS}, "min": "", "max": " "}
    assert post(env, schema_fields=[f]).status_code == 200


def test_payload_drops_none_values(env):
    client, h = env
    from rq import Queue

    f = {"name": "t", "type": "timeseries", "base_value": None}
    assert post(env, schema_fields=[f]).status_code == 200
    import main
    import rq.job

    ids = Queue(connection=main._r()).job_ids
    job = rq.job.Job.fetch(ids[0], connection=main._r())
    cfg = job.args[1]
    assert all(v is not None for v in cfg.values())
    assert all(v is not None for fld in cfg["schema_fields"] for v in fld.values())


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_floats_rejected(env, bad):
    client, h = env
    import json

    for payload in (
        body(delay_seconds=bad),
        body(schema_fields=[{"name": "a", "type": "float", "min": bad}]),
        body(schema_fields=[{"name": "a", "type": "timeseries", "noise_level": bad}]),
    ):
        raw = json.dumps(payload)  # emits Infinity / NaN tokens
        r = client.post("/api/simulation/start", content=raw, headers={**h, "Content-Type": "application/json"})
        assert r.status_code == 422, raw


def test_delay_cap(env):
    assert post(env, delay_seconds=3601).status_code == 422
    assert post(env, delay_seconds=3600, total_records=1).status_code == 200


def test_delay_times_records_over_job_timeout_rejected(env, monkeypatch):
    monkeypatch.setenv("SDF_JOB_TIMEOUT_SECONDS", "100")
    r = post(env, delay_seconds=2, total_records=100)
    assert r.status_code == 422
    assert "job timeout" in r.json()["detail"]
    assert post(env, delay_seconds=1, total_records=100).status_code == 200


def test_size_caps(env):
    import limits

    field = {"name": "a", "type": "int"}
    assert post(env, schema_fields=[field] * limits.MAX_SCHEMA_FIELDS).status_code == 200
    assert post(env, schema_fields=[field] * (limits.MAX_SCHEMA_FIELDS + 1)).status_code == 422
    assert post(env, schema_fields=[{"name": "x" * (limits.MAX_FIELD_NAME_LEN + 1), "type": "int"}]).status_code == 422
    ok_opts = {"name": "c", "type": "choice", "options": ["o"] * limits.MAX_OPTIONS}
    assert post(env, schema_fields=[ok_opts]).status_code == 200
    too_many = {"name": "c", "type": "choice", "options": ["o"] * (limits.MAX_OPTIONS + 1)}
    assert post(env, schema_fields=[too_many]).status_code == 422
    long_opt = {"name": "c", "type": "choice", "options": ["o" * (limits.MAX_OPTION_LEN + 1)]}
    assert post(env, schema_fields=[long_opt]).status_code == 422
    assert post(env, simulation_name="n" * (limits.MAX_SIM_NAME_LEN + 1)).status_code == 422


def test_ai_description_cap(env):
    import limits

    client, h = env
    r = client.post(
        "/api/ai/generate-schema", json={"description": "d" * (limits.MAX_AI_DESCRIPTION_LEN + 1)}, headers=h
    )
    assert r.status_code == 422


@pytest.mark.parametrize(
    "extra",
    [
        {"target_type": "mqtt", "mqtt_host": "h", "mqtt_topic": "t", "mqtt_port": ""},
        {"target_type": "mqtt", "mqtt_host": "h", "mqtt_topic": "t", "mqtt_port": None},
        {
            "target_type": "postgres",
            "postgres_host": "h",
            "postgres_db": "d",
            "postgres_user": "u",
            "postgres_password": "p",
            "postgres_port": " ",
            "postgres_table": None,
        },
        {
            "target_type": "mysql",
            "mysql_host": "h",
            "mysql_db": "d",
            "mysql_user": "u",
            "mysql_password": "p",
            "mysql_port": "",
            "mysql_table": "",
        },
        {"target_type": "mongodb", "mongodb_db": "d", "mongodb_uri": None, "mongodb_collection": None},
    ],
)
def test_null_ports_and_tables_use_defaults(client, extra):
    import main

    cfg = main.SimConfig(**body(**extra))
    d = cfg.model_dump(exclude_none=True)
    for k in ("mqtt_port", "postgres_port", "postgres_table", "mysql_port", "mysql_table", "mongodb_uri"):
        if k in extra:
            assert d[k] is not None
    if "mqtt_port" in extra:
        assert d["mqtt_port"] == 1883
    if "postgres_table" in extra:
        assert d["postgres_table"] == "synthetic_data" and d["postgres_port"] == 5432
    if "mysql_table" in extra:
        assert d["mysql_table"] == "synthetic_data" and d["mysql_port"] == 3306
    if "mongodb_uri" in extra:
        assert d["mongodb_collection"] == "synthetic_data"
