"""Lead photo of an analysis article: copy it into the site and write the figure with its credit.

The photo and photo_meta.json come from scripts/commons_photo.py. The credit line uses the
author and license exactly as Wikimedia Commons gives them.
"""
from __future__ import annotations

import hashlib
import html
import json
import shutil
from pathlib import Path

from common import SITE_DIR


def _load(folder: Path):
    spec, meta, jpg = folder / "photo.json", folder / "photo_meta.json", folder / "photo.jpg"
    if not (spec.exists() and jpg.exists()):
        return None
    want = json.loads(spec.read_text())
    if "file" not in want:
        # Supplied by hand: the credit is written in photo.json, as given by the rights holder.
        return (want, {"file": None, "credit_text": want["credit"]}, jpg) if want.get("credit") else None
    if not meta.exists():
        return None
    m = json.loads(meta.read_text())
    if m.get("file") != want.get("file"):
        return None
    return want, m, jpg


def photo_entry(folder: Path, page_path: str) -> dict | None:
    """Copy the photo to <page>/photo.jpg and return its URL and alt text, or None."""
    got = _load(folder)
    if not got:
        return None
    want, m, jpg = got
    out = SITE_DIR / page_path.strip("/") / "photo.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(jpg, out)
    # The file name stays photo.jpg, so a version from its content makes browsers fetch a new photo.
    ver = hashlib.sha1(jpg.read_bytes()).hexdigest()[:8]
    return {"src": f"{page_path}photo.jpg?v={ver}", "alt": want.get("alt", ""), "w": m.get("width"), "h": m.get("height")}


def photo_html(folder: Path, page_path: str) -> str:
    got = _load(folder)
    if not got:
        return ""
    want, m, _ = got
    entry = photo_entry(folder, page_path)
    e = html.escape
    if m.get("credit_text"):
        cap = f'{e(want["caption"])} ' if want.get("caption") else ""
        return (f'<figure class="lead-photo"><img src="{entry["src"]}" alt="{e(entry["alt"])}" '
                f'width="1280" height="720" loading="eager" decoding="async">'
                f'<figcaption>{cap}<span class="credit">Photo: {e(m["credit_text"])}</span></figcaption></figure>')
    lic = (f'<a href="{e(m["license_url"])}">{e(m["license"])}</a>' if m.get("license_url") else e(m["license"]))
    # photo.json may name the author when Commons gives only a link (for example a Flickr URL).
    artist = want.get("artist") or m.get("artist") or "unknown author"
    credit = (f'Photo: {e(artist)}, {lic}, via '
              f'<a href="{e(m["page"])}">Wikimedia Commons</a>')
    cap = f'{e(want["caption"])} ' if want.get("caption") else ""
    return (f'<figure class="lead-photo"><img src="{entry["src"]}" alt="{e(entry["alt"])}" '
            f'width="1280" height="720" loading="eager" decoding="async">'
            f'<figcaption>{cap}<span class="credit">{credit}</span></figcaption></figure>')
