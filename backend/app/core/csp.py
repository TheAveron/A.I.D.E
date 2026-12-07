"""Content-Security-Policy of the pages of the React app.

The policy only allows what the site loads: its own files, the Google Fonts
stylesheet and fonts, images from the site (map tiles included), data: and
blob: URLs (previews), and the inline scripts of index.html. Those scripts
(theme, React Router's context, scroll restoration) change with every build,
so they are allowed by their SHA-256 hash, read from the built index.html
and recomputed when the file changes.

It is set on the answers that are index.html only, not on /maps: the
archived maps are uNmINeD exports with their own scripts, shown in an iframe.

CSP_MODE (environment or app/config/.env): "enforce" (default),
"report-only" (the browser only reports what would be blocked, in its
console) or "off".
"""

import base64
import hashlib
import os
from html.parser import HTMLParser
from pathlib import Path


class _InlineScripts(HTMLParser):
    """Collects the text of the <script> elements without a src attribute."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._current: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not any(name == "src" for name, _ in attrs):
            self._current = []

    def handle_data(self, data):
        if self._current is not None:
            self._current.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._current is not None:
            self.scripts.append("".join(self._current))
            self._current = None


_POLICY = (
    "default-src 'self'",
    "script-src 'self' {hashes}",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob:",
    "connect-src 'self'",
    "frame-src 'self'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
)

_cache: dict[Path, tuple[float, str]] = {}


def inline_script_hashes(html: str) -> list[str]:
    """CSP sources ('sha256-...') of the inline scripts of a page."""
    return [
        "'sha256-"
        + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
        + "'"
        for body in _scripts_of(html)
    ]


def _scripts_of(html: str) -> list[str]:
    parser = _InlineScripts()
    parser.feed(html)
    parser.close()
    return parser.scripts


def policy_for(index_html: Path) -> str:
    """The policy of the pages served from this index.html."""
    mtime = index_html.stat().st_mtime
    cached = _cache.get(index_html)
    if cached and cached[0] == mtime:
        return cached[1]
    hashes = " ".join(inline_script_hashes(index_html.read_text(encoding="utf-8")))
    policy = "; ".join(_POLICY).format(hashes=hashes)
    _cache[index_html] = (mtime, policy)
    return policy


def csp_headers(index_html: Path) -> dict[str, str]:
    """The header to send with index.html, according to CSP_MODE."""
    mode = os.getenv("CSP_MODE", "enforce").strip().lower()
    if mode == "off" or not index_html.is_file():
        return {}
    name = (
        "Content-Security-Policy-Report-Only"
        if mode == "report-only"
        else "Content-Security-Policy"
    )
    return {name: policy_for(index_html)}
