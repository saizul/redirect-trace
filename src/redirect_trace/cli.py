"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from redirect_trace import __version__
from redirect_trace.diagnose import ERROR, WARN, diagnose
from redirect_trace.trace import DEFAULT_UA, Fetcher, trace

EXIT_OK, EXIT_PROBLEM, EXIT_USAGE = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="redirect-trace",
        description="Follow an URL's redirects hop by hop, detect loops and explain the likely cause.",
        epilog="Exit codes: 0 = final page reached without errors, 1 = loop, error or bad final status, 2 = usage.",
    )
    p.add_argument("urls", nargs="+", metavar="URL", help="URL(s) to trace; http:// is assumed without a scheme")
    p.add_argument("--max-hops", type=int, default=20, help="stop after this many requests (default 20)")
    p.add_argument("--method", choices=["GET", "HEAD"], default="GET", help="HTTP method (default GET)")
    p.add_argument("--timeout", type=float, default=10.0, help="seconds per request (default 10)")
    p.add_argument("--user-agent", default=DEFAULT_UA, help="User-Agent header")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--strict", action="store_true", help="also exit 1 on warnings")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _text(result: dict[str, object]) -> str:
    lines = [f"Trace: {result['start']}"]
    hops = result["hops"]
    assert isinstance(hops, list)
    for i, h in enumerate(hops, 1):
        status = h["status"] or "ERR"
        hints = [f"{k}: {v}" for k, v in h["headers"].items() if k in ("server", "cf-ray", "x-redirect-by")]
        lines.append(f"  {i}. {status} {h['url']}")
        if h["next_url"]:
            lines.append(f"       -> {h['next_url']}")
        if hints:
            lines.append("       " + "; ".join(hints))
        if h["error"]:
            lines.append(f"       error: {h['error']}")
    lines.append(f"Stopped: {result['stopped']} after {len(hops)} request(s)")
    findings = result["findings"]
    assert isinstance(findings, list)
    if findings:
        lines.append("Findings:")
        for f in findings:
            lines.append(f"  [{f['level'].upper()}] {f['code']}: {f['message']}")
            if f["cause"]:
                lines.append(f"      Likely cause / fix: {f['cause']}")
    else:
        lines.append("Findings: none")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, fetcher: Fetcher | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_hops < 1:
        print("--max-hops must be at least 1", file=sys.stderr)
        return EXIT_USAGE
    code = EXIT_OK
    results = []
    for url in args.urls:
        t = trace(
            url,
            max_hops=args.max_hops,
            method=args.method,
            timeout=args.timeout,
            user_agent=args.user_agent,
            fetcher=fetcher,
        )
        findings = diagnose(t)
        bad = {ERROR, WARN} if args.strict else {ERROR}
        if any(f.level in bad for f in findings):
            code = EXIT_PROBLEM
        results.append(
            {
                "start": t.start,
                "stopped": t.stopped,
                "final_url": t.final.url,
                "final_status": t.final.status,
                "hops": [h.to_dict() for h in t.hops],
                "findings": [f.to_dict() for f in findings],
            }
        )
    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    else:
        print("\n\n".join(_text(r) for r in results))
    return code
