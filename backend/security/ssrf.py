"""SSRF validation for user-supplied target URLs (HTTP sink)."""

import ipaddress
import os
import socket
from urllib.parse import urlsplit

_ALWAYS_BLOCKED = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),
    ipaddress.ip_network("0.0.0.0/32"),
    ipaddress.ip_network("::/128"),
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


def _check_ip(ip, block_private: bool) -> None:
    if ip.version == 6:
        mapped = ip.ipv4_mapped
        if mapped is not None:
            ip = mapped
    nets = _ALWAYS_BLOCKED + (_PRIVATE_BLOCKED if block_private else ())
    for net in nets:
        if ip.version == net.version and ip in net:
            raise ValueError(f"Target address {ip} is not allowed")


def validate_url(url: str, block_private: bool | None = None) -> None:
    """Raise ValueError if `url` is not a safe http(s) target."""
    if block_private is None:
        block_private = block_private_default()
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError as e:
        raise ValueError(f"Invalid URL: {e}") from e
    if parts.scheme not in ("http", "https"):
        raise ValueError("Only http and https URLs are allowed")
    if not host:
        raise ValueError("URL has no host")
    try:
        infos = socket.getaddrinfo(host, port or (443 if parts.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as e:
        raise ValueError(f"Cannot resolve host {host!r}") from e
    if not infos:
        raise ValueError(f"Cannot resolve host {host!r}")
    for info in infos:
        addr = info[4][0].split("%", 1)[0]
        _check_ip(ipaddress.ip_address(addr), block_private)
