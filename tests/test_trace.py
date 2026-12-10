import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from conftest import fake_fetcher
from redirect_trace.trace import fetch, trace


def test_final_without_redirect():
    t = trace("https://example.test/", fetcher=fake_fetcher({"https://example.test/": (200, None, {})}))
    assert t.stopped == "final" and len(t.hops) == 1 and t.final.status == 200


def test_scheme_is_added():
    t = trace("example.test/", fetcher=fake_fetcher({"http://example.test/": (200, None, {})}))
    assert t.start == "http://example.test/"


def test_relative_location_is_resolved():
    routes = {
        "https://example.test/a": (301, "/b", {}),
        "https://example.test/b": (200, None, {}),
    }
    t = trace("https://example.test/a", fetcher=fake_fetcher(routes))
    assert [h.url for h in t.hops] == ["https://example.test/a", "https://example.test/b"]


def test_loop_detected():
    routes = {
        "https://example.test/a": (301, "/b", {}),
        "https://example.test/b": (302, "/a", {}),
    }
    t = trace("https://example.test/a", fetcher=fake_fetcher(routes))
    assert t.stopped == "loop" and len(t.hops) == 2


def test_max_hops():
    routes = {f"https://example.test/{i}": (301, f"/{i + 1}", {}) for i in range(50)}
    t = trace("https://example.test/0", max_hops=5, fetcher=fake_fetcher(routes))
    assert t.stopped == "max-hops" and len(t.hops) == 5


def test_error_stops():
    t = trace("https://down.test/", fetcher=fake_fetcher({}))
    assert t.stopped == "error" and t.final.error


def test_redirect_without_location_is_final():
    t = trace("https://example.test/", fetcher=fake_fetcher({"https://example.test/": (301, None, {})}))
    assert t.stopped == "final" and not t.final.is_redirect


def test_fetch_unsupported_scheme():
    assert fetch("ftp://example.test/").error


class _H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/r":
            self.send_response(308)
            self.send_header("Location", "/done?x=1")
        else:
            self.send_response(200)
        self.send_header("Server", "unit")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


def test_fetch_real_local_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        t = trace(base + "/r")
        assert [h.status for h in t.hops] == [308, 200]
        assert t.final.url == base + "/done?x=1"
        assert "unit" in t.hops[0].headers["server"]
    finally:
        srv.shutdown()
