import json

import pytest

from conftest import fake_fetcher
from redirect_trace.cli import main

ROUTES = {
    "http://a.test/": (301, "https://a.test/", {"server": "nginx"}),
    "https://a.test/": (200, None, {}),
    "https://loop.test/a": (301, "/b", {}),
    "https://loop.test/b": (301, "/a", {}),
    "http://w.test/": (302, "https://w.test/", {}),
    "https://w.test/": (200, None, {}),
}


def test_text_ok(capsys):
    assert main(["a.test/"], fetcher=fake_fetcher(ROUTES)) == 0
    out = capsys.readouterr().out
    assert "1. 301 http://a.test/" in out and "-> https://a.test/" in out and "server: nginx" in out


def test_loop_exit_1(capsys):
    assert main(["https://loop.test/a"], fetcher=fake_fetcher(ROUTES)) == 1
    assert "[ERROR] redirect-loop" in capsys.readouterr().out


def test_json_single_and_multi(capsys):
    main(["--json", "http://a.test/"], fetcher=fake_fetcher(ROUTES))
    data = json.loads(capsys.readouterr().out)
    assert data["final_status"] == 200 and data["stopped"] == "final"
    main(["--json", "http://a.test/", "https://loop.test/a"], fetcher=fake_fetcher(ROUTES))
    data = json.loads(capsys.readouterr().out)
    assert [d["stopped"] for d in data] == ["final", "loop"]


def test_strict_turns_warnings_into_failure(capsys):
    assert main(["http://w.test/"], fetcher=fake_fetcher(ROUTES)) == 0
    assert main(["--strict", "http://w.test/"], fetcher=fake_fetcher(ROUTES)) == 1


def test_error_output(capsys):
    assert main(["https://down.test/"], fetcher=fake_fetcher(ROUTES)) == 1
    assert "error: ConnectionRefusedError" in capsys.readouterr().out


def test_bad_max_hops(capsys):
    assert main(["--max-hops", "0", "a.test"], fetcher=fake_fetcher(ROUTES)) == 2


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "0.1.0" in capsys.readouterr().out
