"""Content-Security-Policy of the pages (app/core/csp.py)."""

import base64
import hashlib
import os

from app.core import csp

PAGE = (
    "<html><head><script>document.documentElement.dataset.theme='dark'</script>"
    '<script type="module" src="/assets/entry.js"></script></head>'
    '<body><script type="module" async="">import("/assets/x.js")</script></body></html>'
)


def _hash(body):
    digest = hashlib.sha256(body.encode()).digest()
    return "'sha256-" + base64.b64encode(digest).decode() + "'"


def test_only_the_inline_scripts_are_hashed():
    assert csp.inline_script_hashes(PAGE) == [
        _hash("document.documentElement.dataset.theme='dark'"),
        _hash('import("/assets/x.js")'),
    ]


def test_the_policy_allows_the_scripts_of_this_build(tmp_path, monkeypatch):
    monkeypatch.delenv("CSP_MODE", raising=False)
    index = tmp_path / "index.html"
    index.write_text(PAGE)
    policy = csp.csp_headers(index)["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert _hash('import("/assets/x.js")') in policy
    assert "'unsafe-inline'" not in policy and "'unsafe-eval'" not in policy
    assert "frame-ancestors 'self'" in policy


def test_a_new_build_gets_new_hashes(tmp_path, monkeypatch):
    monkeypatch.delenv("CSP_MODE", raising=False)
    index = tmp_path / "index.html"
    index.write_text("<script>one()</script>")
    first = csp.csp_headers(index)["Content-Security-Policy"]
    index.write_text("<script>two()</script>")
    os.utime(index, (1, 1))  # a different modification time, as after a build
    second = csp.csp_headers(index)["Content-Security-Policy"]
    assert _hash("one()") in first and _hash("two()") in second
    assert _hash("one()") not in second


def test_report_only_and_off(tmp_path, monkeypatch):
    index = tmp_path / "index.html"
    index.write_text(PAGE)
    monkeypatch.setenv("CSP_MODE", "report-only")
    assert list(csp.csp_headers(index)) == ["Content-Security-Policy-Report-Only"]
    monkeypatch.setenv("CSP_MODE", "off")
    assert csp.csp_headers(index) == {}


def test_no_build_no_header(tmp_path, monkeypatch):
    monkeypatch.delenv("CSP_MODE", raising=False)
    assert csp.csp_headers(tmp_path / "missing.html") == {}
