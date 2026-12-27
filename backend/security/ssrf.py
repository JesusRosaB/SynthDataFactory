"""SSRF validation for user-supplied target URLs (HTTP sink)."""

import ipaddress
import os
import socket
from urllib.parse import urlsplit

import requests
from urllib3.util import parse_url

from logging_setup import get_logger

logger = get_logger("ssrf")

_ALWAYS_BLOCKED = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),
    ipaddress.ip_network("0.0.0.0/32"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("64:ff9b:1::/48"),  # RFC 8215 local-use NAT64: embeds IPv4 at variable offsets
    ipaddress.ip_network("2001::/32"),  # Teredo: embeds an obfuscated IPv4
)
_PRIVATE_BLOCKED = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
)


def block_private_default() -> bool:
    return os.environ.get("SDF_BLOCK_PRIVATE_TARGETS", "").strip().lower() in ("1", "true", "yes", "on")


def is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


_V4_COMPATIBLE = ipaddress.ip_network("::/96")  # deprecated IPv4-compatible ::a.b.c.d
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_6TO4 = ipaddress.ip_network("2002::/16")


def _embedded_v4(ip):
    """IPv4 addresses an IPv6 address can tunnel to (mapped, compatible, NAT64, 6to4)."""
    found = []
    if ip.ipv4_mapped is not None:
        found.append(ip.ipv4_mapped)
    if ip in _V4_COMPATIBLE:
        found.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if ip in _NAT64:
        found.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if ip in _6TO4:
        found.append(ipaddress.IPv4Address((int(ip) >> 80) & 0xFFFFFFFF))
    return found


def _check_ip(ip, block_private: bool) -> None:
    nets = _ALWAYS_BLOCKED + (_PRIVATE_BLOCKED if block_private else ())
    for net in nets:
        if ip.version == net.version and ip in net:
            # the resolved address stays in the server log; the caller only gets a generic message
            logger.warning("SSRF guard blocked target address %s (%s)", ip, net)
            raise ValueError("Target address is not allowed")
    if ip.version == 6:
        for v4 in _embedded_v4(ip):
            _check_ip(v4, block_private)


def parse_target(url: str) -> tuple[str, str, int | None]:
    """Return (scheme, host, port) after checking every parser agrees.

    Rejects backslashes, whitespace and control characters, and any URL for
    which urlsplit, urllib3 and requests disagree about the host (parser
    differential SSRF).
    """
    if not isinstance(url, str) or any(c == "\\" or c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("URL contains forbidden characters")
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
        u3 = parse_url(url)
        prepared = urlsplit(requests.Request("POST", url).prepare().url)
    except Exception as e:
        raise ValueError(f"Invalid URL: {e}") from e
    if parts.scheme not in ("http", "https"):
        raise ValueError("Only http and https URLs are allowed")
    if not host:
        raise ValueError("URL has no host")
    h3 = (u3.host or "").strip("[]").lower()
    hp = (prepared.hostname or "").lower()
    if not (host == h3 == hp):
        raise ValueError("URL host is ambiguous")
    return parts.scheme, host, port


def validate_url(url: str, block_private: bool | None = None) -> None:
    """Raise ValueError if `url` is not a safe http(s) target."""
    if block_private is None:
        block_private = block_private_default()
    scheme, host, port = parse_target(url)
    try:
        infos = socket.getaddrinfo(host, port or (443 if scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as e:
        raise ValueError(f"Cannot resolve host {host!r}") from e
    if not infos:
        raise ValueError(f"Cannot resolve host {host!r}")
    for info in infos:
        addr = info[4][0].split("%", 1)[0]
        _check_ip(ipaddress.ip_address(addr), block_private)
