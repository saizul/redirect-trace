# Contributing to redirect-trace

Thanks for helping out.

## Development setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest
```

All four must pass; CI runs them on Python 3.10 to 3.13. Tests never touch the internet.

## Adding a diagnosis

Every finding lives in `src/redirect_trace/diagnose.py` with a level, a short code and a likely cause. A new rule needs a test in `tests/test_diagnose.py` built on the fake fetcher in `tests/conftest.py`, and a line in the README findings table.

## Good first issues

- Detect redirects that drop the query string or UTM parameters
- Read a list of URLs from a file or a sitemap.xml
- HSTS preload hints (`strict-transport-security` with `preload`)
- Compare two hosts (old and new) during a site migration

## Pull requests

- One change per PR, with a test.
- Update `CHANGELOG.md` under *Unreleased*.
- Keep the tool dependency-free (standard library only).
