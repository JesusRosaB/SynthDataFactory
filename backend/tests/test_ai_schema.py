import json

import pytest

from core.ai_schema import normalize_ai_field as norm
from tests.conftest import auth_headers


@pytest.mark.parametrize(
    "src,dst",
    [
        ("integer", "int"),
        (" Number ", "float"),
        ("Categorical", "choice"),
        ("enum", "choice"),
        ("string", "name"),
        ("text", "name"),
        ("timestamp", "datetime"),
        ("date", "datetime"),
    ],
)
def test_aliases(src, dst):
    f = norm({"name": "a", "type": src, "options": ["x"]})
    assert f["type"] == dst


def test_boolean():
    f = norm({"name": "a", "type": "bool"})
    assert f["type"] == "choice" and f["options"] == ["true", "false"]


def test_unknown_type_fallbacks():
    assert norm({"name": "a", "type": "weird", "min": 1})["type"] == "float"
    assert norm({"name": "a", "type": "weird"})["type"] == "name"


def test_choice_without_options_becomes_name():
    assert norm({"name": "a", "type": "choice"})["type"] == "name"
    assert norm({"name": "a", "type": "choice", "options": []})["type"] == "name"


@pytest.mark.parametrize("w", [[1], [-1, 2], [0, 0], [float("nan"), 1]])
def test_bad_weights_dropped(w):
    f = norm({"name": "a", "type": "choice", "options": ["x", "y"], "weights": w})
    assert "weights" not in f


def test_good_weights_kept():
    f = norm({"name": "a", "type": "choice", "options": ["x", "y"], "weights": [1, 2]})
    assert f["weights"] == [1, 2]


def test_min_gt_max_dropped():
    f = norm({"name": "a", "type": "int", "min": 5, "max": 1})
    assert "min" not in f and "max" not in f


def test_endpoint_normalizes_llm_output(client, monkeypatch):
    import main
    from main import FieldSchema

    payload = {
        "simulation_name": "x",
        "suggested_records": 5,
        "schema_fields": [
            {"name": "a", "type": "categorical"},
            {"name": "b", "type": "integer", "min": 1, "max": 3},
            {"name": "c", "type": "choice", "options": ["u", "v"], "weights": [1]},
        ],
    }

    class Msg:
        content = json.dumps(payload)

    class Choice:
        message = Msg()

    class Client:
        def __init__(self, **kw):
            self.chat = self
            self.completions = self

        def create(self, **kw):
            return type("R", (), {"choices": [Choice()]})()

    monkeypatch.setattr(main, "Groq", Client)
    monkeypatch.setattr(main.Config, "GROQ_API_KEY", "k")
    r = client.post("/api/ai/generate-schema", json={"description": "d"}, headers=auth_headers(client))
    assert r.status_code == 200, r.text
    fields = r.json()["schema_fields"]
    assert [f["type"] for f in fields] == ["name", "int", "choice"]
    assert fields[2]["weights"] is None
    for f in fields:
        FieldSchema(**f)


BIG = 10**400
ADVERSARIAL = [
    None,
    "x",
    5,
    [],
    {},
    {"type": None},
    {"name": None, "type": 5},
    {"name": 7, "type": "int"},
    {"name": "a", "type": "int", "min": BIG, "max": -BIG},
    {"name": "a", "type": "choice", "options": ["x", "y"], "weights": [BIG, 1]},
    {"name": "a", "type": "int", "min": "5", "max": "1"},
    {"name": "a", "type": "weird", "min": "5"},
    {"name": "a", "type": "string", "min": 1, "max": 2},
    {"name": "a", "type": "int", "min": True, "max": False},
    {"name": "a", "type": "float", "min": float("nan"), "max": float("inf")},
    {"name": "a", "type": "choice", "options": "abc"},
    {"name": "a", "type": "choice", "options": {"k": 1}},
    {"name": "a", "type": "choice", "options": 5},
    {"name": "a", "type": "name", "options": "abc", "weights": 3},
    {"name": "a", "type": "choice", "options": [None, [], {}, "", "ok"], "weights": [1, 1, 1, 1, 1]},
    {"name": "a", "type": "choice", "options": [str(i) for i in range(500)]},
    {"name": "a", "type": "timeseries", "base_value": BIG, "noise_level": "x", "trend_slope": "2"},
    {"name": "a", "type": "int", "null_percentage": 500},
    {"name": "a", "type": "int", "null_percentage": "abc"},
    {"name": "a", "type": {"nested": [1, {"x": None}]}, "options": [[[]]], "weights": {"a": 1}},
    {"name": "a", "type": "choice", "options": ["a"], "weights": [1e308, 1e308]},
]


@pytest.mark.parametrize("raw", ADVERSARIAL)
def test_normalizer_is_total(raw):
    from main import FieldSchema

    out = norm(raw, 3)
    FieldSchema(**out)
    assert out["name"]


def test_default_name_uses_index():
    assert norm(None, 4) == {"name": "field_4", "type": "name"}
    assert norm({}, 2)["name"] == "field_2"


def test_string_min_max_coerced_and_compared():
    assert norm({"name": "a", "type": "int", "min": "1", "max": "5"})["min"] == 1.0
    out = norm({"name": "a", "type": "int", "min": "5", "max": "1"})
    assert "min" not in out and "max" not in out


def test_min_max_dropped_on_non_numeric_and_options_on_non_choice():
    out = norm({"name": "a", "type": "email", "min": 1, "options": ["x"]})
    assert "min" not in out and "options" not in out


def _run_endpoint(client, monkeypatch, payload):
    import main

    class Msg:
        content = json.dumps(payload)

    class Choice:
        message = Msg()

    class Client:
        def __init__(self, **kw):
            self.chat = self
            self.completions = self

        def create(self, **kw):
            return type("R", (), {"choices": [Choice()]})()

    monkeypatch.setattr(main, "Groq", Client)
    monkeypatch.setattr(main.Config, "GROQ_API_KEY", "k")
    return client.post("/api/ai/generate-schema", json={"description": "d"}, headers=auth_headers(client))


def test_endpoint_bad_items_do_not_affect_others(client, monkeypatch):
    from main import FieldSchema

    good = {"name": "g", "type": "int", "min": 1, "max": 3}
    r = _run_endpoint(client, monkeypatch, {"schema_fields": [good, None, "x", good]})
    assert r.status_code == 200, r.text
    fields = r.json()["schema_fields"]
    assert len(fields) == 4
    assert [f["name"] for f in fields] == ["g", "field_1", "field_2", "g"]
    for f in fields:
        FieldSchema(**f)


def test_endpoint_non_list_schema_fields_returns_empty(client, monkeypatch):
    r = _run_endpoint(client, monkeypatch, {"schema_fields": "nope"})
    assert r.status_code == 200 and r.json()["schema_fields"] == []
