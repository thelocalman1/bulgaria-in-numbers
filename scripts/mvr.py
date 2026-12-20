"""Helpers for reading the Ministry of Interior (MVR) statistics pages and files.

MVR (https://www.mvr.bg) publishes its statistics as PDF and Excel files linked from plain
HTML list pages, in Bulgarian. The pages and the /upload/ files answer normal requests from
GitHub's runners (checked Dec 20, 2026), so no browser tricks are used or needed.
"""
from __future__ import annotations

import html
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

BASE = "https://www.mvr.bg"
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
# Bulgarian month names (any case) -> month number
MONTHS_BG = {"януари": 1, "февруари": 2, "март": 3, "април": 4, "май": 5, "юни": 6, "юли": 7,
             "август": 8, "септември": 9, "октомври": 10, "ноември": 11, "декември": 12}


def quote(url: str) -> str:
    """MVR paths hold Cyrillic letters and spaces; urllib needs them percent-encoded."""
    return urllib.parse.quote(url, safe=":/%?=&#")


def absolute(href: str) -> str:
    return urllib.parse.urljoin(BASE + "/", href)


def get(url: str, tries: int = 4, timeout: int = 90) -> tuple[bytes, str]:
    """(body, Last-Modified header). Retries timeouts and server errors."""
    for i in range(tries):
        try:
            req = urllib.request.Request(quote(url), headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(), r.headers.get("Last-Modified", "")
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            if i == tries - 1 or (code is not None and code < 500 and code != 429):
                raise
            time.sleep(5 * (i + 1))
    raise RuntimeError("unreachable")


def links(page: bytes | str) -> list[tuple[str, str]]:
    """(absolute href, link text) for every link on a page, in page order."""
    text = page.decode("utf-8", "replace") if isinstance(page, bytes) else page
    out = []
    for m in re.finditer(r'href="([^"]+)"[^>]*>(.*?)</a>', text, re.S):
        href = urllib.parse.unquote(html.unescape(m[1]))
        label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m[2]))).strip()
        out.append((absolute(href), label))
    return out


def upload_id(url: str) -> int:
    m = re.search(r"/upload/(\d+)/", url)
    return int(m[1]) if m else 0


def pdf_text(blob: bytes, layout: bool = False) -> str:
    """Text of a PDF through pdftotext (poppler-utils)."""
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(blob)
        f.flush()
        args = ["pdftotext", "-enc", "UTF-8"] + (["-layout"] if layout else []) + [f.name, "-"]
        return subprocess.run(args, check=True, capture_output=True).stdout.decode("utf-8", "replace")


def flat(text: str) -> str:
    """One line, single spaces; hyphenation at line ends is rare in these files."""
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def num(s: str) -> float:
    """'6 235' -> 6235, '32,8' -> 32.8"""
    return float(s.replace(" ", "").replace("\u00a0", "").replace(",", "."))


def month_year(text: str) -> tuple[int, int] | None:
    """The first 'октомври 2026' style month and year in a text, as (year, month)."""
    m = re.search(r"(" + "|".join(MONTHS_BG) + r")\w*\s+(\d{4})", text.lower())
    return (int(m[2]), MONTHS_BG[m[1]]) if m else None
