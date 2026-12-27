import socket

import pytest

from security import ssrf
from tests.conftest import auth_headers


def _fake_gai(*ips):
    def gai(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in ips]

    return gai


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://x",
        "http://169.254.169.254/latest/meta-data",
        "http://[fd00:ec2::254]/",
        "http://[::ffff:169.254.169.254]/",
        "http://[fe80::1]/",
        "http://0.0.0.0/",
        "http://[::]/",
        "http:///nohost",
        "http://2852039166/",
        "http://0xA9FEA9FE/",
        "http://0251.0376.0251.0376/",
        "http://169.254.169.254\\@good.com/",
        "http://good.com\\@169.254.169.254/",
        "http://good@169.254.169.254/",
        "http://169.254.169.254#@good.com/",
        "http://169.254.169.254:80\\@good.com/",
        "http://good.com/a\tb",
        "http://good.com/a\nb",
        "http://good.com/a b",
    ],
)
def test_always_blocked(url):
    with pytest.raises(ValueError):
        ssrf.validate_url(url, block_private=False)


def test_loopback_allowed_by_default():
    ssrf.validate_url("http://127.0.0.1:9000/x", block_private=False)
    ssrf.validate_url("https://127.0.0.1/x", block_private=False)


@pytest.mark.parametrize("url", ["http://127.0.0.1:9000/x", "http://10.0.0.5/", "http://[::1]/", "http://[fc00::1]/"])
def test_private_blocked_when_enabled(url):
    with pytest.raises(ValueError):
        ssrf.validate_url(url, block_private=True)


def test_env_flag(monkeypatch):
    monkeypatch.setenv("SDF_BLOCK_PRIVATE_TARGETS", "true")
    with pytest.raises(ValueError):
        ssrf.validate_url("http://127.0.0.1:9000/x")
    monkeypatch.setenv("SDF_BLOCK_PRIVATE_TARGETS", "false")
    ssrf.validate_url("http://127.0.0.1:9000/x")


def test_hostname_resolving_to_metadata_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("169.254.169.254"))
    with pytest.raises(ValueError):
        ssrf.validate_url("http://evil.example.com/", block_private=False)


def test_any_resolved_address_checked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("93.184.216.34", "169.254.169.254"))
    with pytest.raises(ValueError):
        ssrf.validate_url("http://mixed.example.com/", block_private=False)


def test_public_hostname_allowed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("93.184.216.34"))
    ssrf.validate_url("http://example.com/", block_private=True)


def test_unresolvable_host_rejected(monkeypatch):
    def boom(*a, **k):
        raise socket.gaierror("nope")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    with pytest.raises(ValueError):
        ssrf.validate_url("http://nonexistent.invalid/", block_private=False)


def test_decimal_hex_octal_resolve_via_getaddrinfo(monkeypatch):
    # Literal normalization we rely on: the real resolver maps these to 169.254.169.254
    # (or refuses them, depending on platform; both end in a ValueError).
    for host in ("2852039166", "0xA9FEA9FE"):
        try:
            infos = socket.getaddrinfo(host, 80, proto=socket.IPPROTO_TCP)
        except socket.gaierror:
            continue  # platform rejects the form outright; validate_url rejects it too
        assert {i[4][0] for i in infos} == {"169.254.169.254"}
    # And if a platform resolver returned the normalized form, validation blocks it.
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("169.254.169.254"))
    with pytest.raises(ValueError):
        ssrf.validate_url("http://2852039166/", block_private=False)


class _OkResp:
    status_code = 200

    def raise_for_status(self):
        pass


def test_httpsink_init_validates():
    from core.sinks import HttpSink

    with pytest.raises(ValueError):
        HttpSink("http://169.254.169.254/")


def test_httpsink_send_no_redirects_and_revalidates(monkeypatch):
    import core.sinks as sinks

    calls = {}

    def fake_post(url, **kw):
        calls.update(kw)
        return _OkResp()

    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("93.184.216.34"))
    monkeypatch.setattr(sinks.requests, "post", fake_post)
    sink = sinks.HttpSink("http://example.com/hook")
    sink.send({"a": 1})
    assert calls["allow_redirects"] is False
    assert calls["timeout"] == 2

    # DNS rebinding: hostname now resolves to metadata IP
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("169.254.169.254"))
    with pytest.raises(ValueError):
        sink.send({"a": 1})


def test_httpsink_send_ip_literal_skips_revalidation(monkeypatch):
    import core.sinks as sinks

    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: _OkResp())
    sink = sinks.HttpSink("http://127.0.0.1:9000/x")

    def boom(*a, **k):
        raise AssertionError("should not resolve")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    sink.send({"a": 1})


def test_httpsink_network_error_raises_without_url(monkeypatch):
    import core.sinks as sinks

    def fail(url, **kw):
        raise sinks.requests.ConnectionError("down " + url)

    monkeypatch.setattr(sinks.requests, "post", fail)
    with pytest.raises(RuntimeError) as ei:
        sinks.HttpSink("http://127.0.0.1:9000/secret-path").send({"a": 1})
    assert "ConnectionError" in str(ei.value)
    assert "secret-path" not in str(ei.value)


def test_httpsink_non_2xx_raises_with_status_only(monkeypatch):
    import core.sinks as sinks

    class Resp:
        def __init__(self, code):
            self.status_code = code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise sinks.requests.HTTPError(f"{self.status_code} for url: http://127.0.0.1:9000/secret-path")

    sink = sinks.HttpSink("http://127.0.0.1:9000/secret-path")
    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: Resp(200))
    sink.send({"a": 1})
    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: Resp(500))
    with pytest.raises(RuntimeError) as ei:
        sink.send({"a": 1})
    assert "500" in str(ei.value) and "secret-path" not in str(ei.value)


def test_start_rejects_ssrf_http_target(client):
    h = auth_headers(client)
    body = {
        "simulation_name": "s",
        "target_type": "http",
        "http_url": "http://169.254.169.254/latest/meta-data",
        "total_records": 5,
        "schema_fields": [{"name": "a", "type": "int"}],
    }
    r = client.post("/api/simulation/start", json=body, headers=h)
    assert r.status_code == 422
    assert r.json()["detail"] == "Target address is not allowed"


def test_rejection_message_is_generic_but_logged(monkeypatch, caplog):
    import logging

    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("172.18.0.3"))
    with caplog.at_level(logging.WARNING, logger="sdf.ssrf"):
        with pytest.raises(ValueError) as ei:
            ssrf.validate_url("http://internal.example/", block_private=True)
    assert str(ei.value) == "Target address is not allowed"
    assert "172.18.0.3" not in str(ei.value)
    assert "172.18.0.3" in caplog.text


@pytest.mark.parametrize(
    "url",
    [
        "http://[64:ff9b:1::a9fe:a9fe]/",
        "http://[64:ff9b:1:1:2:3:4:5]/",
        "http://[2001:0:4136:e378:8000:63bf:3fff:fdd2]/",
        "http://[2001::1]/",
    ],
)
def test_rfc8215_and_teredo_blocked(url):
    with pytest.raises(ValueError):
        ssrf.validate_url(url, block_private=False)


def test_happy_paths(monkeypatch):
    ssrf.validate_url("http://127.0.0.1:9000/x", block_private=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("93.184.216.34"))
    ssrf.validate_url("https://good.com:8443/hook?a=1", block_private=True)


def test_send_backslash_url_never_posts(monkeypatch):
    import core.sinks as sinks

    posted = []
    monkeypatch.setattr(sinks.requests, "post", lambda *a, **k: posted.append(1))
    monkeypatch.setattr(socket, "getaddrinfo", _fake_gai("93.184.216.34"))
    with pytest.raises(ValueError):
        sinks.HttpSink("http://169.254.169.254\\@good.com/")
    sink = sinks.HttpSink("http://good.com/x")
    sink.url = "http://169.254.169.254\\@good.com/"
    with pytest.raises(ValueError):
        sink.send({"a": 1})
    assert posted == []


@pytest.mark.parametrize(
    "url",
    [
        "http://[::169.254.169.254]/",
        "http://[::a9fe:a9fe]/",
        "http://[64:ff9b::a9fe:a9fe]/",
        "http://[64:ff9b::169.254.169.254]/",
        "http://[2002:a9fe:a9fe::1]/",
    ],
)
def test_embedded_ipv4_metadata_blocked(url):
    with pytest.raises(ValueError):
        ssrf.validate_url(url, block_private=False)


@pytest.mark.parametrize(
    "url",
    [
        "http://[::127.0.0.1]/",
        "http://[::7f00:1]/",
        "http://[64:ff9b::7f00:1]/",
        "http://[2002:7f00:1::1]/",
        "http://[2002:0a00:1::1]/",
        "http://[::192.168.1.1]/",
    ],
)
def test_embedded_private_ipv4_blocked_when_private_blocked(url):
    with pytest.raises(ValueError):
        ssrf.validate_url(url, block_private=True)


def test_embedded_public_ipv4_still_allowed():
    ssrf.validate_url("http://[64:ff9b::808:808]/", block_private=True)
    ssrf.validate_url("http://[2002:808:808::1]/", block_private=True)
