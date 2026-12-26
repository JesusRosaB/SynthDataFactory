import os

import pytest

from security.paths import resolve_inside, safe_name
from tests.conftest import auth_headers


def test_safe_name_cases():
    assert safe_name("../../etc/passwd") == "etc_passwd"
    assert safe_name("***") == "simulation"
    assert safe_name("") == "simulation"
    assert safe_name("Sensores café") == "Sensores_caf"
    assert len(safe_name("a" * 200)) == 64
    assert safe_name(".hidden") == "hidden"
    assert safe_name("a b  c") == "a_b_c"


def test_resolve_inside(tmp_path):
    base = str(tmp_path)
    assert resolve_inside(base, "ok.json") == os.path.realpath(os.path.join(base, "ok.json"))
    for bad in ["../x", "a/../../x", "/etc/passwd", "a\x00b", "..", ""]:
        with pytest.raises(ValueError):
            resolve_inside(base, bad)


def test_resolve_inside_symlink_escape(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    base = tmp_path / "base"
    base.mkdir()
    try:
        os.symlink(outside, base / "link")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError):
        resolve_inside(str(base), "link/secret.txt")


def test_download_traversal_blocked(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    (tmp_path.parent / "secret.txt").write_text("TOPSECRET")
    h = auth_headers(client)
    for name in ["..%2F..%2Fetc%2Fpasswd", "..%2Fsecret.txt", "%2Fetc%2Fpasswd"]:
        r = client.get(f"/api/files/download/{name}", headers=h)
        assert r.status_code in (400, 404)
        assert "TOPSECRET" not in r.text


@pytest.mark.parametrize("sim_name", ["my sim café", "../../evil", "***", "日本語"])
def test_generated_file_listed_and_downloadable(client, tmp_path, monkeypatch, sim_name):
    import main
    from core.sinks import get_sink

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    h = auth_headers(client)
    sink = get_sink(
        {"target_type": "file", "file_format": "json", "owner_user": "alice", "simulation_name": sim_name},
        "abc123",
        str(tmp_path),
    )
    sink.send({"k": 1})
    sink.close()
    assert [p.parent for p in tmp_path.rglob("*") if p.is_file()] == [tmp_path]
    files = client.get("/api/files", headers=h).json()["files"]
    assert len(files) == 1 and files[0].endswith("_abc123.json") and files[0]
    r = client.get(f"/api/files/download/{files[0]}", headers=h)
    assert r.status_code == 200
    assert '"k": 1' in r.text
