"""Shared test fixtures and in-process Wikipedia extract cache isolation.

``load_wikipedia_article`` reuses a process-wide TTL/LRU cache so heading
switches do not refetch. Tests that mock urlopen would otherwise leak
articles across cases (a later Exampleville fetch could hit the previous
test's payload). Default ``pytest -q`` stays network-free.
"""

from __future__ import annotations

import os
import socket

import pytest


@pytest.fixture
def forbid_network(monkeypatch):
    """Offline tests: any socket connection fails the test."""
    def blocked(*args, **kwargs):
        raise AssertionError('unexpected network access')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


@pytest.fixture(autouse=True)
def _reset_wikipedia_article_cache() -> None:
    from makimonolib.wikipedia_tool import reset_article_cache

    reset_article_cache()
    yield
    reset_article_cache()


def _protocol_scope(*, fixture_name, config):
    # Keep unrelated/opt-in Playwright suites outside the shared driver's
    # lifetime, including a broad pytest invocation with extra lanes enabled.
    target = {
        (config.rootpath / "tests" / name).resolve()
        for name in ("test_browser_fetch_protocol.py", "test_stub_demo_browser.py")
    }
    selected = {
        (config.invocation_params.dir / arg.split("::", 1)[0]).resolve()
        for arg in config.args
    }
    return "session" if selected == target else "module"


@pytest.fixture(scope=_protocol_scope)
def protocol_chromium():
    """One Chromium for the browser-protocol lane, with isolated pages."""
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    executable_path = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or None
    with sync_playwright() as p:
        launched = p.chromium.launch(executable_path=executable_path)
        try:
            yield launched
            assert not launched.contexts, "browser-protocol tests leaked a context"
        finally:
            launched.close()
