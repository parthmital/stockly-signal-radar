"""Central security validators for URLs, SSRF protection, path segments, and log scrubbing."""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

_CREDENTIAL_QUERY_RE = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|secret)=)[^&\s]+",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


def sanitize_http_url(raw_url: str) -> str:
    """Return raw_url if it is a valid http(s) URL, else empty string."""
    trimmed = raw_url.strip()
    if not trimmed:
        return ""
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return trimmed


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_webhook_url(raw_url: str, allowed_hosts: tuple[str, ...] = ()) -> str:
    """Validate an outbound CRM webhook URL against SSRF and unsafe schemes.

    Requires HTTPS, blocks credentials in URLs, blocks loopback/private/link-local
    IPs (including cloud metadata endpoints), resolves hostnames to verify all A/AAAA
    records are globally routable, and enforces RADAR_WEBHOOK_ALLOWED_HOSTS when set.
    """
    trimmed = raw_url.strip()
    if not trimmed:
        raise ValueError("Webhook URL is required.")
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() != "https":
        raise ValueError("Webhook URL must use HTTPS.")
    if parsed.username or parsed.password:
        raise ValueError("Webhook URL must not embed credentials.")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("Webhook URL must include a valid host.")
    if host in ("localhost", "ip6-localhost") or host.endswith((".local", ".internal")):
        raise ValueError("Webhook URL cannot target local or internal hostnames.")

    normalized_allowlist = tuple(h.strip().lower().rstrip(".") for h in allowed_hosts if h.strip())
    if normalized_allowlist and not any(
        host == allowed or host.endswith(f".{allowed}") for allowed in normalized_allowlist
    ):
        raise ValueError("Webhook host is not in RADAR_WEBHOOK_ALLOWED_HOSTS.")

    # Direct IP literal check
    try:
        ip_lit = ipaddress.ip_address(host)
    except ValueError:
        ip_lit = None

    if ip_lit is not None:
        if _is_disallowed_ip(ip_lit):
            raise ValueError("Webhook URL cannot target private, loopback, or metadata IPs.")
        return trimmed

    # Resolve DNS records to block internal targets and metadata endpoints
    port = parsed.port or 443
    try:
        addr_info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Webhook host could not be resolved.") from exc

    if not addr_info:
        raise ValueError("Webhook host returned no network addresses.")

    for entry in addr_info:
        ip_str = entry[4][0].split("%", 1)[0]
        resolved_ip = ipaddress.ip_address(ip_str)
        if _is_disallowed_ip(resolved_ip):
            raise ValueError("Webhook host resolves to a restricted network address.")

    return trimmed


def sanitize_slug_segment(value: str, fallback: str = "unknown") -> str:
    """Restrict a path or identifier segment to safe filename characters without traversal."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()).strip("._")
    if not cleaned or ".." in cleaned or not _SAFE_SEGMENT_RE.match(cleaned):
        return fallback
    return cleaned


def scrub_sensitive_text(text: str) -> str:
    """Redact query-string secrets and Bearer tokens from error or log strings."""
    redacted = _CREDENTIAL_QUERY_RE.sub(r"\1[REDACTED]", text)
    return _BEARER_RE.sub(r"\1[REDACTED]", redacted)
