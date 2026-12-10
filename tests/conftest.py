from __future__ import annotations

from urllib.parse import urljoin

from redirect_trace.trace import REDIRECT_CODES, Hop

Routes = dict[str, tuple[int, str | None, dict[str, str]]]


def fake_fetcher(routes: Routes):
    calls: list[str] = []

    def fetch(url: str, method: str, timeout: float, ua: str) -> Hop:
        calls.append(url)
        if url not in routes:
            return Hop(url=url, status=0, error="ConnectionRefusedError: refused")
        status, loc, headers = routes[url]
        h = dict(headers)
        if loc:
            h["location"] = loc
        nxt = urljoin(url, loc) if loc and status in REDIRECT_CODES else None
        return Hop(url=url, status=status, headers=h, location=loc, next_url=nxt)

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch
