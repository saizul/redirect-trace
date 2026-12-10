from conftest import fake_fetcher
from redirect_trace.diagnose import diagnose
from redirect_trace.trace import trace

CF = {"server": "cloudflare", "cf-ray": "8f00aa-DAC"}


def codes(routes, start):
    t = trace(start, fetcher=fake_fetcher(routes))
    return t, {f.code: f for f in diagnose(t)}


def test_cloudflare_flexible_ssl_loop():
    routes = {
        "http://shop.test/": (301, "https://shop.test/", CF),
        "https://shop.test/": (301, "http://shop.test/", CF),
    }
    _, f = codes(routes, "http://shop.test/")
    assert f["redirect-loop"].level == "error"
    assert "Flexible" in f["redirect-loop"].cause
    assert "cloudflare" in f


def test_scheme_loop_without_cloudflare_mentions_forwarded_proto():
    routes = {
        "http://shop.test/": (301, "https://shop.test/", {}),
        "https://shop.test/": (302, "http://shop.test/", {}),
    }
    _, f = codes(routes, "http://shop.test/")
    assert "X-Forwarded-Proto" in f["redirect-loop"].cause


def test_wordpress_www_loop():
    wp = {"x-redirect-by": "WordPress"}
    routes = {
        "https://www.shop.test/": (301, "https://shop.test/", {}),
        "https://shop.test/": (301, "https://www.shop.test/", wp),
    }
    _, f = codes(routes, "https://www.shop.test/")
    assert "siteurl" in f["redirect-loop"].cause
    assert "wordpress" in f


def test_plain_host_loop():
    routes = {
        "https://www.shop.test/": (301, "https://shop.test/", {}),
        "https://shop.test/": (301, "https://www.shop.test/", {}),
    }
    _, f = codes(routes, "https://www.shop.test/")
    assert "www vs non-www" in f["redirect-loop"].cause


def test_path_loop_generic_cause():
    routes = {
        "https://shop.test/a": (301, "/a/", {}),
        "https://shop.test/a/": (301, "/a", {}),
    }
    _, f = codes(routes, "https://shop.test/a")
    assert "ERR_TOO_MANY_REDIRECTS" in f["redirect-loop"].cause


def test_long_chain_and_temporary_https():
    routes = {
        "http://shop.test/p": (302, "https://shop.test/p", {}),
        "https://shop.test/p": (301, "https://shop.test/p/", {}),
        "https://shop.test/p/": (301, "https://www.shop.test/p/", {}),
        "https://www.shop.test/p/": (200, None, {}),
    }
    t, f = codes(routes, "http://shop.test/p")
    assert t.stopped == "final"
    assert f["long-chain"].level == "warn"
    assert "302" in f["temporary-https-redirect"].message
    assert "www-canonical" in f
    assert "redirect-loop" not in f


def test_final_error_and_http():
    routes = {
        "http://shop.test/x": (301, "/y", {}),
        "http://shop.test/y": (404, None, {}),
    }
    _, f = codes(routes, "http://shop.test/x")
    assert f["final-error"].level == "error"
    assert "final-http" in f


def test_flip_flop_warning_without_loop():
    routes = {
        "http://a.test/": (301, "https://a.test/1", {}),
        "https://a.test/1": (301, "http://a.test/2", {}),
        "http://a.test/2": (200, None, {}),
    }
    _, f = codes(routes, "http://a.test/")
    assert f["scheme-flip-flop"].level == "warn"


def test_max_hops_and_error():
    routes = {f"https://a.test/{i}": (301, f"/{i + 1}", {}) for i in range(30)}
    t = trace("https://a.test/0", max_hops=20, fetcher=fake_fetcher(routes))
    assert {f.code for f in diagnose(t)} >= {"too-many-hops"}
    t = trace("https://nope.test/", fetcher=fake_fetcher({}))
    assert diagnose(t)[0].code == "request-failed"


def test_clean_chain_has_no_problems():
    routes = {
        "http://a.test/": (301, "https://a.test/", {}),
        "https://a.test/": (200, None, {}),
    }
    t = trace("http://a.test/", fetcher=fake_fetcher(routes))
    assert [f for f in diagnose(t) if f.level != "info"] == []
