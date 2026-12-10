"""Fetch one hop at a time without following redirects automatically."""

from __future__ import annotations

import http.client
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
#: Response headers kept on every hop (lower-case names).
KEPT_HEADERS = (
    "location",
    "server",
    "cf-ray",
    "cf-cache-status",
    "x-redirect-by",
    "x-powered-by",
    "strict-transport-security",
    "via",
    "x-cache",
    "set-cookie",
)
DEFAULT_UA = "redirect-trace/0.1 (+https://github.com/saizul/redirect-trace)"


@dataclass
class Hop:
    """One request and its response."""

    url: str
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    location: str | None = None
    next_url: str | None = None
    error: str | None = None

    @property
    def is_redirect(self) -> bool:
        return self.status in REDIRECT_CODES and self.next_url is not None

    def to_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "status": self.status,
            "location": self.location,
            "next_url": self.next_url,
            "headers": self.headers,
            "error": self.error,
        }


@dataclass
class Trace:
    """The full chain plus why it stopped."""

    start: str
    hops: list[Hop]
    stopped: str  # "final", "loop", "max-hops", "error"

    @property
    def final(self) -> Hop:
        return self.hops[-1]


Fetcher = Callable[[str, str, float, str], Hop]


def fetch(url: str, method: str = "GET", timeout: float = 10.0, user_agent: str = DEFAULT_UA) -> Hop:
    """Request ``url`` once and return the response as a :class:`Hop` (no redirect following)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return Hop(url=url, status=0, error=f"unsupported URL: {url}")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    conn: http.client.HTTPConnection
    if parts.scheme == "https":
        conn = http.client.HTTPSConnection(
            parts.hostname, parts.port, timeout=timeout, context=ssl.create_default_context()
        )
    else:
        conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=timeout)
    try:
        conn.request(method, path, headers={"User-Agent": user_agent, "Accept": "*/*"})
        resp = conn.getresponse()
        headers: dict[str, str] = {}
        for name in KEPT_HEADERS:
            values = resp.headers.get_all(name)
            if values:
                headers[name] = " | ".join(values)
        status = resp.status
    except (OSError, http.client.HTTPException) as exc:
        return Hop(url=url, status=0, error=f"{type(exc).__name__}: {exc}")
    finally:
        conn.close()
    location = headers.get("location")
    next_url = urljoin(url, location) if location and status in REDIRECT_CODES else None
    return Hop(url=url, status=status, headers=headers, location=location, next_url=next_url)


def _default_fetch(url: str, method: str, timeout: float, user_agent: str) -> Hop:
    return fetch(url, method, timeout, user_agent)


def trace(
    url: str,
    *,
    max_hops: int = 20,
    method: str = "GET",
    timeout: float = 10.0,
    user_agent: str = DEFAULT_UA,
    fetcher: Fetcher | None = None,
) -> Trace:
    """Follow redirects from ``url`` until a non-redirect, a loop, an error or ``max_hops``."""
    if "://" not in url:
        url = "http://" + url
    get = fetcher or _default_fetch
    hops: list[Hop] = []
    seen: set[str] = set()
    current = url
    while True:
        hop = get(current, method, timeout, user_agent)
        hops.append(hop)
        seen.add(current)
        if hop.error:
            return Trace(url, hops, "error")
        if not hop.is_redirect or hop.next_url is None:
            return Trace(url, hops, "final")
        if hop.next_url in seen:
            return Trace(url, hops, "loop")
        if len(hops) >= max_hops:
            return Trace(url, hops, "max-hops")
        current = hop.next_url
