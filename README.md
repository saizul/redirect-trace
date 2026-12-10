# redirect-trace

[![CI](https://github.com/saizul/redirect-trace/actions/workflows/ci.yml/badge.svg)](https://github.com/saizul/redirect-trace/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/saizul/redirect-trace)](https://github.com/saizul/redirect-trace/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

Follow a URL's redirect chain **one hop at a time**, see every status code, `Location`, `Server`,
`cf-ray` and `X-Redirect-By` header, and get a plain-English explanation when something is wrong:

- **Redirect loops** (the browser's `ERR_TOO_MANY_REDIRECTS`), with the likely cause:
  - Cloudflare SSL/TLS mode **Flexible** while the origin forces HTTPS
  - a proxy or load balancer that terminates TLS, so the app keeps redirecting to HTTPS
  - WordPress `home`/`siteurl` on one host while the server forces the other (www vs non-www)
  - two rules that disagree on a trailing slash or a path
- **http/https flip-flops** and **www/non-www ping-pong**
- **Long chains** (more than two redirects before the final page)
- **Temporary redirects** (302/307) used for a permanent HTTP to HTTPS move
- Chains that end in **4xx/5xx** or on plain HTTP

Standard library only, no dependencies. Works on Linux, macOS and Windows with Python 3.10+.

## Install

```bash
pip install git+https://github.com/saizul/redirect-trace.git
# or run from a clone without installing
python -m redirect_trace https://example.com/
```

## Usage

```bash
redirect-trace https://example.com/old-page
redirect-trace example.com www.example.com          # several URLs, http:// assumed
redirect-trace --json https://example.com/ > chain.json
redirect-trace --method HEAD --max-hops 10 --timeout 5 https://example.com/
redirect-trace --strict https://example.com/        # warnings also fail (for CI)
```

| Option | Default | Meaning |
|---|---|---|
| `--max-hops N` | 20 | Stop after N requests (browsers give up at about 20) |
| `--method GET\|HEAD` | GET | Some servers answer HEAD differently; GET is closer to a browser |
| `--timeout S` | 10 | Seconds per request |
| `--user-agent UA` | `redirect-trace/0.1` | Send a browser or Googlebot UA to test bot rules |
| `--json` | off | Machine-readable output (one object, or a list for several URLs) |
| `--strict` | off | Exit 1 on warnings as well as errors |

Exit codes: `0` final page reached without errors, `1` loop, request error or a 4xx/5xx final page, `2` usage error.

## Try it offline

`examples/demo_server.py` starts a small local server with good and broken redirect setups. The
output below is real output from that server.

```bash
python examples/demo_server.py &        # http://127.0.0.1:8765
```

A tidy permanent move:

```text
$ redirect-trace http://127.0.0.1:8765/old-page
Trace: http://127.0.0.1:8765/old-page
  1. 301 http://127.0.0.1:8765/old-page
       -> http://127.0.0.1:8765/new-page/
       server: demo-origin Python/3.12.16
  2. 200 http://127.0.0.1:8765/new-page/
       server: demo-origin Python/3.12.16
Stopped: final after 2 request(s)
Findings:
  [WARN] final-http: The final page is served over plain HTTP.
      Likely cause / fix: Redirect to HTTPS.
```

Two rules that send visitors back and forth (exit code 1):

```text
$ redirect-trace http://127.0.0.1:8765/shop
Trace: http://127.0.0.1:8765/shop
  1. 301 http://127.0.0.1:8765/shop
       -> http://127.0.0.1:8765/shop/
       server: demo-origin Python/3.12.16
  2. 301 http://127.0.0.1:8765/shop/
       -> http://127.0.0.1:8765/shop
       server: demo-origin Python/3.12.16
Stopped: loop after 2 request(s)
Findings:
  [ERROR] redirect-loop: Redirect loop: back to http://127.0.0.1:8765/shop
      Likely cause / fix: The chain returns to a URL it already visited, so a browser shows ERR_TOO_MANY_REDIRECTS.
```

A WordPress host mismatch:

```text
$ redirect-trace http://127.0.0.1:8765/wp
Trace: http://127.0.0.1:8765/wp
  1. 301 http://127.0.0.1:8765/wp
       -> http://localhost:8765/wp
       server: demo-origin Python/3.12.16; x-redirect-by: WordPress
  2. 301 http://localhost:8765/wp
       -> http://127.0.0.1:8765/wp
       server: demo-origin Python/3.12.16; x-redirect-by: WordPress
Stopped: loop after 2 request(s)
Findings:
  [ERROR] redirect-loop: Redirect loop: back to http://127.0.0.1:8765/wp
      Likely cause / fix: WordPress 'home'/'siteurl' use one host (www or non-www) while the server or CDN forces the other. Make them agree: wp option get home; wp option get siteurl.
  [INFO] wordpress: WordPress issued at least one redirect (X-Redirect-By or wp cookie).
```

Other demo paths: `/blog/post` (a three-hop chain that should be one hop) and `/gone` (ends in 404).

## Findings

| Code | Level | Meaning |
|---|---|---|
| `redirect-loop` | error | The chain came back to a URL it already requested |
| `too-many-hops` | error | No final page within `--max-hops` |
| `request-failed` | error | DNS, TLS, timeout or connection error |
| `final-error` | error | The last response is 4xx or 5xx |
| `scheme-flip-flop` | warn | http -> https -> http without a full loop |
| `host-ping-pong` | warn | Host changes and changes back |
| `long-chain` | warn | More than two redirects before the final page |
| `temporary-https-redirect` | warn | HTTP to HTTPS on the same host uses 302/307 |
| `final-http` | warn | The final page is plain HTTP |
| `www-canonical` | info | One www/non-www switch (normal) |
| `cloudflare` | info | A `cf-ray` header or `Server: cloudflare` was seen |
| `wordpress` | info | `X-Redirect-By: WordPress` or a `wp-` cookie was seen |

## Fixing the common loops

- **Cloudflare + HTTPS loop:** set SSL/TLS encryption mode to *Full (strict)* and install an origin
  certificate (a Cloudflare Origin CA certificate or Let's Encrypt), or remove the HTTPS redirect on
  the origin and use Cloudflare's *Always Use HTTPS* instead. Do not do both halves differently.
- **Reverse proxy + HTTPS loop:** pass `X-Forwarded-Proto` from the proxy and make the app trust it.
  WordPress: `if (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https') { $_SERVER['HTTPS'] = 'on'; }` in `wp-config.php`.
- **www vs non-www loop:** keep one canonical host. In WordPress check `wp option get home` and
  `wp option get siteurl`, then the server block and the CDN redirect rules.

## Use as a library

```python
from redirect_trace import diagnose, trace

t = trace("https://example.com/", max_hops=10)
for hop in t.hops:
    print(hop.status, hop.url, "->", hop.next_url)
for finding in diagnose(t):
    print(finding.level, finding.code, finding.cause)
```

`trace()` accepts a `fetcher=` callable, so tests and other tools can replay recorded responses
without the network (see `tests/conftest.py`).

## Privacy

The tool only sends the requests you ask for, with its own User-Agent, and prints the response
headers listed in `KEPT_HEADERS`. Nothing is stored or sent anywhere else.

## Licence

MIT, see [LICENSE](LICENSE). Made by [Saizul Amin](https://saizul.com/).
