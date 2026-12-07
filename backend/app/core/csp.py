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
import re
from pathlib import Path

_INLINE_SCRIPT = re.compile(
    r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL
)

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
        for body in _INLINE_SCRIPT.findall(html)
    ]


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
