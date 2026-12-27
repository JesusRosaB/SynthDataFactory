import datetime as dt

import pytest

from core.generator import generate_row


def _one(ftype, **extra):
    return generate_row([{"name": "f", "type": ftype, **extra}])["f"]


@pytest.mark.parametrize(
    "ftype,expected",
    [
        ("uuid", str),
        ("name", str),
        ("email", str),
        ("city", str),
        ("country", str),
        ("phone", str),
        ("address", str),
        ("ip_address", str),
        ("latitude", float),
        ("longitude", float),
        ("credit_card", str),
        ("iban", str),
        ("company", str),
        ("job", str),
        ("url", str),
        ("int", int),
        ("float", float),
        ("choice", str),
        ("datetime", str),
        ("timeseries", float),
    ],
)
def test_type_returns_expected_python_type(ftype, expected):
    extra = {"options": ["a", "b"]} if ftype == "choice" else {}
    assert isinstance(_one(ftype, **extra), expected)


def test_unknown_type_is_na():
    assert _one("bogus") == "N/A"


def test_null_percentage_100_always_none():
    assert all(_one("int", null_percentage=100) is None for _ in range(50))


def test_null_percentage_0_never_none():
    assert all(_one("int", null_percentage=0) is not None for _ in range(200))


def test_weights_pick_first_option():
    assert all(_one("choice", options=["a", "b"], weights=[1, 0]) == "a" for _ in range(50))


def test_choice_empty_options_is_none():
    assert _one("choice", options=[]) is None


def test_timeseries_linear_trend():
    field = {
        "name": "t",
        "type": "timeseries",
        "base_value": 10,
        "trend_slope": 1,
        "seasonal_amplitude": 0,
        "noise_level": 0,
    }
    assert generate_row([field], step=5)["t"] == 15.0


def test_timestamp_is_timezone_aware():
    ts = generate_row([])["_timestamp"]
    assert ts.endswith("+00:00")


def test_datetime_field_is_timezone_aware():
    parsed = dt.datetime.fromisoformat(_one("datetime"))
    assert parsed.utcoffset() == dt.timedelta(0)


def test_firmware_included_by_default_with_pool():
    row = generate_row([], sensor_pool=["s1"])
    assert row["sensor_id"] == "s1"
    assert row["firmware_ver"] == "v1.4.2"


def test_include_firmware_false_omits_field():
    row = generate_row([], sensor_pool=["s1"], include_firmware=False)
    assert row["sensor_id"] == "s1"
    assert "firmware_ver" not in row


NONE_TS = {k: None for k in ("base_value", "trend_slope", "seasonal_amplitude", "seasonal_period", "noise_level")}


def test_timeseries_with_explicit_none_params_uses_defaults():
    row = generate_row([{"name": "t", "type": "timeseries", **NONE_TS}], step=3)
    assert row["t"] == 50.0


def test_timeseries_with_blank_string_params_uses_defaults():
    blank = {k: "" for k in NONE_TS}
    assert generate_row([{"name": "t", "type": "timeseries", **blank}])["t"] == 50.0


@pytest.mark.parametrize("ftype", ["int", "float"])
def test_numeric_with_explicit_none_bounds_uses_defaults(ftype):
    for _ in range(50):
        v = generate_row([{"name": "n", "type": ftype, "min": None, "max": None}])["n"]
        assert 0 <= v <= 100


def test_numeric_with_one_none_bound():
    v = generate_row([{"name": "n", "type": "int", "min": 500, "max": None}])["n"]
    assert v == 500
