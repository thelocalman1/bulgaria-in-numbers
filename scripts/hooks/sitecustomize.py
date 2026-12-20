"""Keep a copy of every official file the fetch scripts download, for the raw source archive.

Python imports this file at start-up when scripts/hooks is on PYTHONPATH. The daily workflow
puts it there, and sets RAW_CAPTURE_DIR, only for the fetch steps. Without RAW_CAPTURE_DIR
nothing changes. With it, every successful urllib.request.urlopen() answer from an outside
data host is read in full, saved to RAW_CAPTURE_DIR, and handed back to the script as an
in-memory response that behaves like the original. scripts/archive_sources.py then stores new
versions in a GitHub release. Web pages (HTML), images and the site's own or social hosts are
left out. A problem while saving never breaks a fetch.
"""
from __future__ import annotations

import os

if os.environ.get("RAW_CAPTURE_DIR"):
    import datetime as _dt
    import hashlib as _hashlib
    import io as _io
    import json as _json
    import sys as _sys
    import urllib.parse as _parse
    import urllib.request as _request

    _DIR = os.path.abspath(os.environ["RAW_CAPTURE_DIR"])
    # Hosts whose answers are not official source data.
    _SKIP_HOSTS = ("localhost", "127.0.0.1", "bulgariainnumbers.eu", "github.com",
                   "githubusercontent.com", "wikimedia.org", "wikipedia.org", "x.com",
                   "twitter.com", "bsky.social", "bsky.app", "facebook.com", "instagram.com",
                   "buffer.com")
    _SKIP_TYPES = ("text/html", "image/")
    _MAX_BYTES = 1_500_000_000   # GitHub release assets may be up to 2 GB
    _original = _request.urlopen

    class _Captured(_io.BytesIO):
        """The body in memory, with the parts of an HTTP response the scripts use."""

        def __init__(self, data: bytes, resp):
            super().__init__(data)
            self.headers = self.msg = resp.headers
            self.status = self.code = getattr(resp, "status", None)
            self.reason = getattr(resp, "reason", "")
            self.url = resp.geturl()

        def info(self):
            return self.headers

        def geturl(self):
            return self.url

        def getcode(self):
            return self.status

        def getheader(self, name, default=None):
            return self.headers.get(name, default)

        def getheaders(self):
            return list(self.headers.items())

    def _wanted(url: str, ctype: str, status) -> bool:
        host = (_parse.urlsplit(url).hostname or "").lower()
        if not host or any(host == h or host.endswith("." + h) for h in _SKIP_HOSTS):
            return False
        if status not in (None, 200):
            return False
        return not any(ctype.lower().startswith(t) for t in _SKIP_TYPES)

    def _save(data: bytes, resp, asked: str) -> None:
        os.makedirs(_DIR, exist_ok=True)
        sha = _hashlib.sha256(data).hexdigest()
        path = os.path.join(_DIR, sha + ".bin")
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(data)
        entry = {
            "retrieved_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "url": asked,
            "final_url": resp.geturl(),
            "content_type": resp.headers.get("Content-Type", ""),
            "disposition": resp.headers.get("Content-Disposition", ""),
            "script": os.path.basename(_sys.argv[0] if _sys.argv else ""),
            "sha256": sha,
            "bytes": len(data),
        }
        with open(os.path.join(_DIR, "index.jsonl"), "a", encoding="utf-8") as f:
            f.write(_json.dumps(entry) + "\n")

    def urlopen(url, *args, **kwargs):
        resp = _original(url, *args, **kwargs)
        try:
            asked = url if isinstance(url, str) else url.full_url
            ctype = resp.headers.get("Content-Type", "") or ""
            size = int(resp.headers.get("Content-Length") or 0)
            if not _wanted(resp.geturl() or asked, ctype, getattr(resp, "status", None)) \
                    or size > _MAX_BYTES:
                return resp
        except Exception:  # noqa: BLE001
            return resp
        data = resp.read()       # read errors reach the script as before
        resp.close()
        try:
            _save(data, resp, asked)
        except Exception as e:  # noqa: BLE001
            print(f"raw archive: could not keep a copy of {asked} ({e})", file=_sys.stderr)
        return _Captured(data, resp)

    _request.urlopen = urlopen
