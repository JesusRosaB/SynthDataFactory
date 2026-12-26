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
