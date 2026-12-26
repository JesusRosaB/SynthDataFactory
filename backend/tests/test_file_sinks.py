import csv
import io
import json
import math
import os
import tomllib
import xml.etree.ElementTree as ET
from datetime import datetime

import pytest

from core.sinks import FileSink, get_sink

FORMATS = ["json", "csv", "xml", "toml", "toon"]
NASTY = "a <b> & \"q\" 's'\nline2 ünï 😀 ]]>"

ROWS = [
    {"i": 1, "f": 1.5, "b": True, "s": NASTY, "n": None, "d": "2024-01-01T10:00:00", "_timestamp": "2024-01-01"},
    {"i": 2, "f": -2.0, "b": False, "s": "plain, with comma", "n": "x", "d": "2024-01-02", "_timestamp": "t2"},
]
FIELDS = ["i", "f", "b", "s", "n", "d", "_timestamp"]


def make(tmp_path, fmt, fieldnames=FIELDS):
    return FileSink(str(tmp_path / f"out.{fmt}"), fmt, fieldnames=fieldnames), tmp_path / f"out.{fmt}"


def parse(path, fmt):
    """Return list of rows (dict) parsed with a real parser."""
    text = path.read_text(encoding="utf-8")
    if fmt == "json":
        return json.loads(text)
    if fmt == "csv":
        return list(csv.DictReader(io.StringIO(text, newline="")))
    if fmt == "xml":
        root = ET.fromstring(text.encode("utf-8"))
        return [{c.tag: (c.text or "") for c in rec} for rec in root.findall("record")]
    if fmt == "toml":
        return tomllib.loads(text).get("records", [])
    if fmt == "toon":
        return [tomllib.loads(b) for b in text.split("\n#---\n")[:-1]]


@pytest.mark.parametrize("fmt", FORMATS)
def test_zero_rows_valid(tmp_path, fmt):
    sink, path = make(tmp_path, fmt)
    sink.close()
    assert parse(path, fmt) == []
    if fmt == "csv":
        assert path.read_text(encoding="utf-8").strip() == ",".join(FIELDS)


@pytest.mark.parametrize("fmt", FORMATS)
def test_close_is_idempotent(tmp_path, fmt):
    sink, path = make(tmp_path, fmt)
    sink.send(ROWS[0])
    sink.close()
    sink.close()
    assert len(parse(path, fmt)) == 1


def test_json_roundtrip(tmp_path):
    sink, path = make(tmp_path, "json")
    for r in ROWS:
        sink.send(r)
    sink.close()
    assert json.loads(path.read_text(encoding="utf-8")) == ROWS


def test_csv_roundtrip_header_and_none(tmp_path):
    sink, path = make(tmp_path, "csv")
    for r in ROWS:
        sink.send(r)
    sink.close()
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        rows = list(rd)
    assert rd.fieldnames == FIELDS
    assert rows[0]["n"] == ""
    assert rows[0]["s"] == NASTY.replace("\r", "")
    assert rows[1]["s"] == "plain, with comma"
    assert path.read_bytes().count(b"\r\r") == 0
    assert path.read_text(encoding="utf-8").count("i,f,b,s,n,d,_timestamp") == 1


def test_csv_missing_and_extra_keys(tmp_path):
    sink, path = make(tmp_path, "csv", ["a", "b"])
    sink.send({"a": 1})
    sink.send({"a": 2, "b": 3, "zzz": 9})
    sink.close()
    with open(path, encoding="utf-8", newline="") as f:
        assert list(csv.DictReader(f)) == [{"a": "1", "b": ""}, {"a": "2", "b": "3"}]


def test_csv_legacy_header_from_first_row(tmp_path):
    sink = FileSink(str(tmp_path / "x.csv"), "csv")
    sink.send({"a": 1, "b": 2})
    sink.send({"a": 3})
    sink.close()
    with open(tmp_path / "x.csv", encoding="utf-8", newline="") as f:
        assert list(csv.DictReader(f)) == [{"a": "1", "b": "2"}, {"a": "3", "b": ""}]


def test_xml_roundtrip_special_chars(tmp_path):
    sink, path = make(tmp_path, "xml")
    for r in ROWS:
        sink.send(r)
    sink.close()
    text = path.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    rows = parse(path, "xml")
    assert len(rows) == 2
    assert rows[0]["s"] == NASTY.replace("\r", "")
    assert rows[0]["n"] == ""
    assert rows[0]["i"] == "1"
    assert rows[0]["b"] == "True"


def test_xml_strips_illegal_control_chars(tmp_path):
    sink, path = make(tmp_path, "xml", ["s"])
    sink.send({"s": "a\x00b\x01c\x0bd\ttab\x1f"})
    sink.close()
    assert parse(path, "xml")[0]["s"] == "abcd\ttab"


def test_xml_nested_values_json_string(tmp_path):
    sink, path = make(tmp_path, "xml", ["o"])
    sink.send({"o": {"k": [1, "<"]}})
    sink.close()
    assert json.loads(parse(path, "xml")[0]["o"]) == {"k": [1, "<"]}


ODD_NAMES = ["my field", "a.b", "1abc", "", "x-y", "é"]


def test_xml_odd_field_names(tmp_path):
    sink, path = make(tmp_path, "xml", ODD_NAMES)
    sink.send({n: i for i, n in enumerate(ODD_NAMES)})
    sink.close()
    rec = parse(path, "xml")[0]
    assert rec["my_field"] == "0"
    assert rec["a_b"] == "1"
    assert rec["_1abc"] == "2"
    assert rec["_"] == "3"
    assert rec["x_y"] == "4"


@pytest.mark.parametrize("fmt", ["toml", "toon"])
def test_toml_odd_field_names_roundtrip(tmp_path, fmt):
    names = ["my field", "a.b", "1abc", "", 'q"uote']
    sink, path = make(tmp_path, fmt, names)
    row = {n: i for i, n in enumerate(names)}
    sink.send(row)
    sink.close()
    assert parse(path, fmt) == [row]


@pytest.mark.parametrize("fmt", ["toml", "toon"])
def test_toml_none_omitted_and_strings_stay_strings(tmp_path, fmt):
    sink, path = make(tmp_path, fmt)
    for r in ROWS:
        sink.send(r)
    sink.close()
    rows = parse(path, fmt)
    assert len(rows) == 2
    assert "n" not in rows[0] and rows[1]["n"] == "x"
    assert rows[0]["d"] == "2024-01-01T10:00:00" and isinstance(rows[0]["d"], str)
    assert rows[0]["s"] == NASTY
    assert rows[0]["i"] == 1 and rows[0]["f"] == 1.5 and rows[0]["b"] is True


def test_toml_uses_records_array(tmp_path):
    sink, path = make(tmp_path, "toml")
    sink.send({"a": 1})
    sink.send({"a": 2})
    sink.close()
    assert tomllib.loads(path.read_text(encoding="utf-8")) == {"records": [{"a": 1}, {"a": 2}]}


@pytest.mark.parametrize("fmt", FORMATS)
def test_stop_mid_run_is_valid(tmp_path, fmt):
    sink, path = make(tmp_path, fmt)
    for _ in range(3):
        sink.send(ROWS[1])
    sink.close()
    assert len(parse(path, fmt)) == 3


@pytest.mark.parametrize("fmt", FORMATS)
def test_send_raising_midwrite_leaves_valid_file(tmp_path, fmt):
    class Boom:
        def __str__(self):
            raise RuntimeError("boom")

        __repr__ = __str__

    sink, path = make(tmp_path, fmt, ["a", "b"])
    sink.send({"a": 1, "b": "ok"})
    with pytest.raises(Exception):
        sink.send({"a": 2, "b": Boom()})
    sink.send({"a": 3, "b": "ok2"})
    sink.close()
    rows = parse(path, fmt)
    assert [str(r["a"]) for r in rows] == ["1", "3"]


# csv excluded: csv.writer binds file.write at creation, so it cannot be monkeypatched here
@pytest.mark.parametrize("fmt", ["json", "xml", "toml", "toon"])
def test_failing_underlying_write_then_close_is_valid(tmp_path, fmt):
    sink, path = make(tmp_path, fmt, ["a"])
    sink.send({"a": 1})
    real = sink.file.write
    calls = {"n": 0}

    def flaky(s):
        calls["n"] += 1
        raise OSError("disk full")

    sink.file.write = flaky
    with pytest.raises(OSError):
        sink.send({"a": 2})
    sink.file.write = real
    sink.close()
    assert len(parse(path, fmt)) >= 1


def test_json_nan_inf_and_odd_values(tmp_path):
    sink, path = make(tmp_path, "json", ["a"])
    sink.send({"a": math.nan, "b": math.inf, "c": -math.inf, "big": 10**40, "by": b"hi", "dt": datetime(2024, 1, 1)})
    sink.close()
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    row = json.loads(text, parse_constant=lambda c: pytest.fail(c))[0]
    assert row["a"] is None and row["b"] is None and row["c"] is None
    assert row["big"] == 10**40
    assert isinstance(row["by"], str) and row["dt"].startswith("2024-01-01")


@pytest.mark.parametrize("fmt", ["toml", "toon", "xml", "csv"])
def test_nan_inf_do_not_break_other_formats(tmp_path, fmt):
    sink, path = make(tmp_path, fmt, ["a", "b"])
    sink.send({"a": math.nan, "b": math.inf})
    sink.send({"a": 1, "b": 2})
    sink.close()
    assert len(parse(path, fmt)) == 2


def test_duplicate_fieldnames_deduped(tmp_path):
    sink, path = make(tmp_path, "csv", ["a", "b", "a"])
    sink.send({"a": 1, "b": 2})
    sink.close()
    assert path.read_text(encoding="utf-8").splitlines()[0] == "a,b"


def test_legacy_two_arg_call(tmp_path):
    sink = FileSink(str(tmp_path / "x.json"), "json")
    sink.send({"a": 1})
    sink.close()
    assert json.loads((tmp_path / "x.json").read_text(encoding="utf-8")) == [{"a": 1}]


def test_unknown_fmt_raises(tmp_path):
    with pytest.raises(ValueError):
        FileSink(str(tmp_path / "x.bin"), "bin")


def _cfg(**kw):
    c = {
        "target_type": "file",
        "file_format": "csv",
        "owner_user": "alice",
        "simulation_name": "sim",
        "schema_fields": [{"name": "id"}, {"name": "temp"}, {"name": "id"}],
    }
    c.update(kw)
    return c


def test_get_sink_fieldnames_single_device(tmp_path):
    sink = get_sink(_cfg(), "sid1", str(tmp_path))
    assert sink.fieldnames == ["id", "temp", "_timestamp"]
    sink.close()
    assert os.path.dirname(sink.filepath) == str(tmp_path)
    assert os.path.basename(sink.filepath).endswith("_sid1.csv")
    assert os.path.exists(sink.filepath)


def test_get_sink_fieldnames_multi_device(tmp_path):
    sink = get_sink(_cfg(device_count=3), "sid2", str(tmp_path))
    sink.send({"id": 1, "temp": 2, "sensor_id": "S1", "firmware_ver": "1.0", "_timestamp": "t"})
    sink.close()
    assert sink.fieldnames == ["id", "temp", "sensor_id", "firmware_ver", "_timestamp"]
    with open(sink.filepath, encoding="utf-8", newline="") as f:
        assert next(csv.reader(f)) == sink.fieldnames


def test_get_sink_unknown_format(tmp_path):
    with pytest.raises(ValueError):
        get_sink(_cfg(file_format="exe"), "s", str(tmp_path))


# ---- fix round 1: control chars / surrogates / XML names -------------------------------------

TRICKY = ["\x00", "\x01", "\x1f", "\x7f", "\ud800", "\udfff", "\x0b", "\x08"]


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("bad", TRICKY)
def test_tricky_chars_in_values_and_keys_keep_rows(tmp_path, fmt, bad):
    key = f"k{bad}ey"
    sink, path = make(tmp_path, fmt, [key, "v"])
    for i in range(3):
        sink.send({key: f"abc{bad}def", "v": f"x{bad}{i}"})
    sink.close()
    rows = parse(path, fmt)
    assert len(rows) == 3
    texts = " ".join(str(x) for r in rows for x in r.values())
    assert "abc" in texts and "def" in texts


@pytest.mark.parametrize("fmt", FORMATS)
def test_fuzz_all_formats_parse_back(tmp_path, fmt):
    import random

    rnd = random.Random(1234)
    pool = list("ab <>&\"'\n\r\t,]#=.[") + TRICKY + ["é", "😀", "\u2028", "\ufffe", "\uffff", "²", "٣", "\u00b7"]
    sink, path = make(tmp_path, fmt, ["a", "b"])
    for _ in range(200):
        sv = "".join(rnd.choice(pool) for _ in range(rnd.randint(0, 12)))
        sink.send({"a": sv, "b": "".join(rnd.choice(pool) for _ in range(5))})
    sink.close()
    assert len(parse(path, fmt)) == 200


XML_NAMES = ["²", "m²", "x²", "٣", "1abc", "·", "temp_°C", "área", "温度", "a b", "a.b", ""]


def test_xml_name_table_well_formed(tmp_path):
    sink, path = make(tmp_path, "xml", XML_NAMES)
    sink.send({n: i for i, n in enumerate(XML_NAMES)})
    sink.close()
    rec = ET.parse(path).getroot().find("record")
    assert rec is not None and len(list(rec)) == len(XML_NAMES)
    tags = [c.tag for c in rec]
    assert "área" in tags and "温度" in tags and "a_b" in tags and "_1abc" in tags
    assert "temp__C" in tags


# ---- fix round 2: own TOML/TOON serializer ---------------------------------------------------

FULL_POOL = (
    [chr(c) for c in range(0x80, 0xA0)]
    + ["\xa0", "\xad", "\u2028", "\u2029", "\ufeff", "\u200f", "\u200e", "\u202e"]
    + ["\\", "\\x41", "\\u0041", "\\\\x", "\\x", "C:\\x41", "a\\", '"', "'", "'''", '"""', "#", "[", "]", "="]
    + ["\n", "\r", "\t", "\r\n", "😀", "é", "温", " ", "a", "Z", "0", ".", "-", "_"]
    + [chr(c) for c in range(0x01, 0x20)]
    + ["\x7f", "\x00", "\ud800", "\udfff"]
)


def _norm(s):
    """Documented _clean_str normalisation: NUL removed, lone surrogates -> U+FFFD."""
    return s.replace("\x00", "").replace("\ud800", "\ufffd").replace("\udfff", "\ufffd")


@pytest.mark.parametrize("fmt", ["toml", "toon"])
@pytest.mark.parametrize("ch", FULL_POOL, ids=lambda c: f"U+{ord(c[0]):04X}-{len(c)}")
def test_toml_exact_roundtrip_each_pool_item(tmp_path, fmt, ch):
    val = f"a{ch}b"
    key = f"k{ch}k"
    sink, path = make(tmp_path, fmt, [key, "v"])
    sink.send({key: val, "v": ch})
    sink.close()
    rows = parse(path, fmt)
    assert rows == [{_norm(key): _norm(val), "v": _norm(ch)}]


@pytest.mark.parametrize("fmt", ["toml", "toon"])
def test_toml_exact_roundtrip_mixed(tmp_path, fmt):
    val = "".join(FULL_POOL)
    sink, path = make(tmp_path, fmt, ["v", val])
    sink.send({"v": val, val: val})
    sink.close()
    assert parse(path, fmt) == [{"v": _norm(val), _norm(val): _norm(val)}]


@pytest.mark.parametrize("fmt", ["toml", "toon"])
def test_reviewer_regressions(tmp_path, fmt):
    vals = ["\xa0", "\xa0x", "a\xa0b", "10\xa0km", "C:\\x41", "a\\x", "\\x", "\x85abc", "\xadsoft"]
    sink, path = make(tmp_path, fmt, ["v"])
    for v in vals:
        sink.send({"v": v})
    sink.close()
    assert [r["v"] for r in parse(path, fmt)] == vals


@pytest.mark.parametrize("fmt", ["toml", "toon"])
def test_toml_numbers_bools_none_nan_inf_hugeint(tmp_path, fmt):
    sink, path = make(tmp_path, fmt, ["i", "f", "t", "n", "nan", "inf", "big", "z", "neg", "e"])
    sink.send(
        {
            "i": -5,
            "f": 1.25,
            "t": True,
            "n": None,
            "nan": math.nan,
            "inf": -math.inf,
            "big": 10**30,
            "z": -0.0,
            "neg": 2**63 - 1,
            "e": 1e22,
        }
    )
    sink.close()
    (row,) = parse(path, fmt)
    assert row["i"] == -5 and row["f"] == 1.25 and row["t"] is True
    assert "n" not in row and "nan" not in row and "inf" not in row
    assert row["big"] == str(10**30) and row["neg"] == 2**63 - 1 and row["e"] == 1e22
    assert row["z"] == 0.0 and math.copysign(1, row["z"]) == -1


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("inferred", [False, True])
def test_full_pool_fuzz(tmp_path, fmt, inferred):
    import random

    rnd = random.Random(99 if inferred else 7)
    sink, path = make(tmp_path, fmt, None if inferred else ["a", "b"])
    for _ in range(250):
        sink.send(
            {
                "a": "".join(rnd.choice(FULL_POOL) for _ in range(rnd.randint(0, 10))),
                "b": "".join(rnd.choice(FULL_POOL) for _ in range(rnd.randint(1, 6))),
            }
        )
    sink.close()
    assert len(parse(path, fmt)) == 250
