"""Turn a redirect chain into findings with likely causes."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from redirect_trace.trace import Hop, Trace

ERROR, WARN, INFO = "error", "warn", "info"


@dataclass(frozen=True)
class Finding:
    level: str  # error | warn | info
    code: str
    message: str
    cause: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "code": self.code, "message": self.message, "cause": self.cause}


def _scheme(url: str) -> str:
    return urlsplit(url).scheme


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _bare(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def _is_cloudflare(hops: list[Hop]) -> bool:
    return any("cf-ray" in h.headers or h.headers.get("server", "").lower() == "cloudflare" for h in hops)


def _is_wordpress(hops: list[Hop]) -> bool:
    return any(
        h.headers.get("x-redirect-by", "").lower() == "wordpress" or "wp-" in h.headers.get("set-cookie", "")
        for h in hops
    )


def _flip_flops(urls: list[str], key: str) -> bool:
    """True when a value changes and later changes back, e.g. http -> https -> http."""
    values = [_scheme(u) if key == "scheme" else _host(u) for u in urls]
    changes = [i for i in range(1, len(values)) if values[i] != values[i - 1]]
    if len(changes) < 2:
        return False
    return any(values[i] in values[: i - 1] for i in changes)


def diagnose(t: Trace) -> list[Finding]:
    """Return findings for a trace, most severe first."""
    hops = t.hops
    redirects = [h for h in hops if h.is_redirect]
    urls = [h.url for h in hops] + ([hops[-1].next_url] if hops[-1].next_url else [])
    cf, wp = _is_cloudflare(hops), _is_wordpress(hops)
    out: list[Finding] = []

    if t.stopped == "error":
        out.append(Finding(ERROR, "request-failed", f"Request failed: {hops[-1].error}"))
    if t.stopped == "max-hops":
        out.append(
            Finding(
                ERROR,
                "too-many-hops",
                f"Stopped after {len(hops)} hops without reaching a final page.",
                "Browsers give up at about 20 hops and show ERR_TOO_MANY_REDIRECTS.",
            )
        )

    scheme_loop = _flip_flops(urls, "scheme")
    host_loop = _flip_flops(urls, "host")
    if t.stopped == "loop":
        target = hops[-1].next_url
        cause = "The chain returns to a URL it already visited, so a browser shows ERR_TOO_MANY_REDIRECTS."
        if scheme_loop and cf:
            cause = (
                "Cloudflare connects to the origin over HTTP (SSL/TLS mode 'Flexible') while the origin "
                "redirects HTTP to HTTPS. Set Cloudflare SSL/TLS to 'Full (strict)' with a valid origin "
                "certificate, or stop forcing HTTPS on the origin."
            )
        elif scheme_loop:
            cause = (
                "One layer redirects HTTP to HTTPS and another sends HTTPS back to HTTP. Common with a proxy "
                "or load balancer that terminates TLS: the app sees plain HTTP. Trust X-Forwarded-Proto "
                "(in WordPress: set $_SERVER['HTTPS']='on' when it is 'https')."
            )
        elif host_loop and wp:
            cause = (
                "WordPress 'home'/'siteurl' use one host (www or non-www) while the server or CDN forces the "
                "other. Make them agree: wp option get home; wp option get siteurl."
            )
        elif host_loop:
            cause = "Two rules disagree on www vs non-www. Keep one canonical host rule in one layer."
        out.append(Finding(ERROR, "redirect-loop", f"Redirect loop: back to {target}", cause))
    else:
        if scheme_loop:
            out.append(Finding(WARN, "scheme-flip-flop", "The chain switches between http and https more than once."))
        if host_loop:
            out.append(Finding(WARN, "host-ping-pong", "The chain switches between hosts and back (www/non-www)."))

    final = hops[-1]
    if t.stopped == "final" and final.status >= 400:
        out.append(Finding(ERROR, "final-error", f"The chain ends with HTTP {final.status}."))
    if t.stopped == "final" and _scheme(final.url) == "http" and len(hops) > 1:
        out.append(Finding(WARN, "final-http", "The final page is served over plain HTTP.", "Redirect to HTTPS."))

    if len(redirects) > 2 and t.stopped == "final":
        out.append(
            Finding(
                WARN,
                "long-chain",
                f"{len(redirects)} redirects before the final page.",
                "Point the first URL straight to the final one; every hop costs a round trip and some crawl budget.",
            )
        )
    for h in redirects:
        if (
            h.status in (302, 307)
            and h.next_url
            and _scheme(h.url) == "http"
            and _scheme(h.next_url) == "https"
            and _host(h.url) == _host(h.next_url)
        ):
            out.append(
                Finding(
                    WARN,
                    "temporary-https-redirect",
                    f"HTTP to HTTPS uses a temporary {h.status} at {h.url}.",
                    "Use 301 or 308 for permanent moves so search engines keep the signals.",
                )
            )
            break
    hosts = {_bare(_host(u)) for u in urls if u}
    if len(hosts) == 1 and len({_host(u) for u in urls if u}) > 1 and not host_loop:
        out.append(Finding(INFO, "www-canonical", "The chain changes between www and non-www once (fine)."))
    if cf:
        out.append(Finding(INFO, "cloudflare", "Cloudflare is in front of at least one hop (cf-ray header)."))
    if wp:
        out.append(Finding(INFO, "wordpress", "WordPress issued at least one redirect (X-Redirect-By or wp cookie)."))
    order = {ERROR: 0, WARN: 1, INFO: 2}
    return sorted(out, key=lambda f: order[f.level])
