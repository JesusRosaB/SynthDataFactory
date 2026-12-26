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


def _write(tmp_path, owner, name="s", sim_id="id1"):
    from core.sinks import get_sink

    sink = get_sink(
        {"target_type": "file", "file_format": "json", "owner_user": owner, "simulation_name": name},
        sim_id,
        str(tmp_path),
    )
    sink.send({"owner": owner})
    sink.close()


def test_owner_key():
    from security.paths import owner_key

    assert owner_key("alice_") == "alice_"
    k = owner_key("josé")
    assert k.startswith("jos-") and len(k) == len("jos-") + 8
    assert owner_key("josé") == k and owner_key("josè") != k


def test_users_cannot_see_each_others_files(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    users = ["alice", "alice_", "_alice", "alice__", "abc__b", "abc_b", "abc"]
    heads = {u: auth_headers(client, username=u) for u in users}
    for u in users:
        _write(tmp_path, u, sim_id=f"id{users.index(u)}")
    for u in users:
        files = client.get("/api/files", headers=heads[u]).json()["files"]
        assert files == [f"s_id{users.index(u)}.json"], (u, files)
        r = client.get(f"/api/files/download/{files[0]}", headers=heads[u])
        assert r.json() == [{"owner": u}]
        for other in users:
            if other != u:
                oname = f"s_id{users.index(other)}.json"
                assert client.get(f"/api/files/download/{oname}", headers=heads[u]).status_code == 404
    # crafted names with "__" must not reach other owners' files
    r = client.get("/api/files/download/_s_id0.json", headers=heads["alice_"])
    assert r.status_code == 404


def test_legacy_nonascii_owner_roundtrip(client, tmp_path, monkeypatch):
    import main
    from security.paths import owner_key

    monkeypatch.setattr(main.Config, "DATA_DIR", str(tmp_path))
    _write(tmp_path, "josé")
    assert (tmp_path / f"{owner_key('josé')}__s_id1.json").exists()
    main.app.dependency_overrides[main.get_current_user] = lambda: "josé"
    main.app.dependency_overrides[main.get_current_user_for_download] = lambda: "josé"
    try:
        files = client.get("/api/files").json()["files"]
        assert files == ["s_id1.json"]
        assert client.get("/api/files/download/s_id1.json").status_code == 200
    finally:
        main.app.dependency_overrides.clear()


def test_unknown_file_format_rejected(client, tmp_path):
    from core.sinks import get_sink

    with pytest.raises(ValueError):
        get_sink(
            {"target_type": "file", "file_format": "x/../../evil", "simulation_name": "s"},
            "id",
            str(tmp_path),
        )
    h = auth_headers(client)
    body = {"simulation_name": "s", "target_type": "file", "file_format": "x/../../evil", "fields": []}
    assert client.post("/api/simulation/start", json=body, headers=h).status_code == 422
