"""Download the lead photo of each analysis article from Wikimedia Commons, with its credit.

Each article folder under data/analysis/ may hold photo.json:
  {"file": "File:Example.jpg", "alt": "What the photo shows", "caption": "Our caption"}
The script asks the Commons API for that file, keeps a copy 1600 px wide as photo.jpg and
writes photo_meta.json with the author, license and links exactly as Commons gives them, so
the credit line on the page comes from Commons and is never typed by hand. Files whose license
is not free for reuse (CC0, public domain, CC BY, CC BY-SA) are refused.

  python scripts/commons_photo.py            fetch photos that are missing or changed
  python scripts/commons_photo.py search Q   print candidates for a search (for choosing a photo)

Exit code 1 if a listed photo could not be fetched. Nothing is written for that article.
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

API = "https://commons.wikimedia.org/w/api.php"
UA = "BulgariaInNumbersBot/1.0 (https://bulgariainnumbers.eu/contact/) python-urllib"
WIDTH = 1280   # Wikimedia serves only standard thumbnail widths (e.g. 500, 960, 1280)
FREE = re.compile(r"^(cc0|public domain|pd\b|cc by(-sa)? [0-9.]+)", re.I)


def _open(url: str) -> bytes:
    """GET with Wikimedia's requested User-Agent, retrying politely on 429 and 5xx."""
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 5 * (attempt + 1)
            time.sleep(min(wait, 60))
    raise RuntimeError("unreachable")


def get(params: dict) -> dict:
    u = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2",
                                            "maxlag": "5"})
    time.sleep(1)
    return json.loads(_open(u))


def plain(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def info(titles: list[str], width: int) -> list[dict]:
    doc = get({"action": "query", "titles": "|".join(titles), "prop": "imageinfo",
               "iiprop": "url|extmetadata|size", "iiurlwidth": str(width)})
    out = []
    for p in doc["query"]["pages"]:
        if "imageinfo" not in p:
            continue
        ii = p["imageinfo"][0]
        m = ii.get("extmetadata", {})
        val = lambda k: plain(m.get(k, {}).get("value", ""))  # noqa: E731
        out.append({"file": p["title"], "page": ii["descriptionurl"], "thumb": ii.get("thumburl", ii["url"]),
                    "width": ii.get("width"), "height": ii.get("height"),
                    "artist": val("Artist"), "credit": val("Credit"), "license": val("LicenseShortName"),
                    "license_url": val("LicenseUrl"), "description": val("ImageDescription")[:300],
                    "date": val("DateTimeOriginal")})
    return out


def download(url: str) -> bytes:
    time.sleep(1)
    return _open(url)


def search(queries: list[str]) -> None:
    out_dir = ROOT / "data" / "analysis" / "_photo_candidates"
    out_dir.mkdir(parents=True, exist_ok=True)
    found = []
    for q in queries:
        doc = get({"action": "query", "list": "search", "srsearch": q, "srnamespace": "6", "srlimit": "12"})
        titles = [h["title"] for h in doc["query"]["search"]]
        if titles:
            found += [dict(r, query=q) for r in info(titles, 500)]
    found = [f for f in found if FREE.match(f["license"])]
    for i, f in enumerate(found):
        try:
            (out_dir / f"{i:02d}.jpg").write_bytes(download(f["thumb"]))
            f["n"] = i
        except Exception as e:  # noqa: BLE001
            print("thumb failed", f["file"], e)
    (out_dir / "candidates.json").write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n")
    for f in found:
        print(f.get("n"), f["query"], "|", f["file"], "|", f["license"], "|", f["artist"])


def fetch_all() -> int:
    bad = 0
    for spec in sorted((ROOT / "data" / "analysis").glob("*/photo.json")):
        want = json.loads(spec.read_text())
        if "file" not in want:
            continue   # a photo supplied by hand, with its credit in photo.json
        meta_path, jpg = spec.with_name("photo_meta.json"), spec.with_name("photo.jpg")
        if jpg.exists() and meta_path.exists() and json.loads(meta_path.read_text()).get("file") == want["file"]:
            continue
        try:
            got = info([want["file"]], WIDTH)
            if not got:
                raise ValueError("file not found on Commons")
            m = got[0]
            if not FREE.match(m["license"]):
                raise ValueError(f"license not free for reuse: {m['license']!r}")
            data = download(m["thumb"])
            if len(data) < 20_000:
                raise ValueError("image too small")
        except Exception as e:  # noqa: BLE001
            print(f"PHOTO FAILED {spec.parent.name}: {e}", file=sys.stderr)
            bad += 1
            continue
        jpg.write_bytes(data)
        meta_path.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
        print(f"{spec.parent.name}: {m['file']} by {m['artist']}, {m['license']}")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "search":
        search(sys.argv[2:])
        sys.exit(0)
    sys.exit(fetch_all())
