#!/usr/bin/env python3
"""Local demo server with good and broken redirect setups (for trying redirect-trace offline).

python examples/demo_server.py            # serves on http://127.0.0.1:8765
redirect-trace http://127.0.0.1:8765/old-page
"""

from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
ROUTES: dict[str, tuple[int, str, dict[str, str]]] = {
    "/": (200, "", {}),
    "/new-page/": (200, "", {}),
    # A tidy permanent move
    "/old-page": (301, "/new-page/", {}),
    # A chain that should be one hop
    "/blog/post": (302, "/blog/post/", {}),
    "/blog/post/": (301, "/2026/post/", {}),
    "/2026/post/": (301, "/new-page/", {}),
    # Two rules that send visitors back and forth
    "/shop": (301, "/shop/", {}),
    "/shop/": (301, "/shop", {}),
    # WordPress home URL on one host, the server forcing the other
    "/wp": (301, "http://localhost:{port}/wp", {"X-Redirect-By": "WordPress"}),
    "/gone": (301, "/missing", {}),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "demo-origin"

    def do_GET(self) -> None:
        host = self.headers.get("Host", "")
        status, location, extra = ROUTES.get(self.path, (404, "", {}))
        if self.path == "/wp" and host.startswith("localhost"):
            location = f"http://127.0.0.1:{PORT}/wp"
        self.send_response(status)
        if location:
            self.send_header("Location", location.format(port=PORT))
        for k, v in extra.items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_HEAD = do_GET

    def log_message(self, *args: object) -> None:
        pass


if __name__ == "__main__":
    print(f"demo server on http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
