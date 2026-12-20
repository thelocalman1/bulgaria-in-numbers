"""Store new versions of the official files the fetch steps downloaded in a GitHub release.

The fetch steps run with scripts/hooks/sitecustomize.py, which saves every downloaded source
file (PDF, XLSX, ZIP, JSON, CSV, XML) to RAW_CAPTURE_DIR. This script compares each file's
SHA-256 checksum with the last stored copy from the same address, uploads only real changes as
assets of one release per month ("sources-2026-12"), and adds a line per stored file to
data/raw-archive/manifest.csv: when, from where, checksum, size and the release asset name.

Official files get replaced, moved or deleted, and a PDF is often the only record of a figure
as first published, so this archive lets any published number be traced to the exact file.
Releases stay available when the repository is private. Runs on main only; other branches
use a "sources-test" release so a test never mixes with the real archive.

Usage: python scripts/archive_sources.py [--dry-run]
Needs GITHUB_TOKEN and GITHUB_REPOSITORY (set by GitHub Actions).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "raw-archive" / "manifest.csv"
FIELDS = ["retrieved_utc", "script", "url", "sha256", "bytes", "content_type", "release", "asset"]
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
TYPE_EXT = {"application/json": ".json", "application/pdf": ".pdf", "application/zip": ".zip",
            "text/csv": ".csv", "application/xml": ".xml", "text/xml": ".xml",
            "text/plain": ".txt", "application/vnd.ms-excel": ".xls",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx"}


# ---------- choosing what to store ----------

def load_manifest(path: Path = MANIFEST) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_captures(capture_dir: Path) -> list[dict]:
    idx = capture_dir / "index.jsonl"
    if not idx.exists():
        return []
    out = []
    for line in idx.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def select_new(captures: list[dict], manifest: list[dict]) -> list[dict]:
    """Captures whose content differs from the last stored copy of the same address.
    A file seen twice in one run is kept once."""
    last = {}
    for row in manifest:
        last[row["url"]] = row["sha256"]
    out = []
    for c in captures:
        if last.get(c["url"]) == c["sha256"]:
            continue
        last[c["url"]] = c["sha256"]
        out.append(c)
    return out


def original_name(c: dict) -> str:
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', c.get("disposition") or "", re.I)
    if m:
        return urllib.parse.unquote(m.group(1))
    return urllib.parse.unquote(Path(urllib.parse.urlsplit(c.get("final_url") or c["url"]).path).name)


def asset_name(c: dict) -> str:
    """2026-12-20_ec.europa.eu_prc_hicp_minr_1a2b3c4d.json: date, host, file, short checksum."""
    host = (urllib.parse.urlsplit(c["url"]).hostname or "unknown").removeprefix("www.")
    name = original_name(c)
    stem, ext = os.path.splitext(name)
    if not ext or len(ext) > 6:
        ctype = (c.get("content_type") or "").split(";")[0].strip().lower()
        ext = TYPE_EXT.get(ctype) or mimetypes.guess_extension(ctype) or ".bin"
        stem = name if name else "file"
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-.") or "file"
    full = f"{c['retrieved_utc'][:10]}_{host}_{stem[:80]}_{c['sha256'][:8]}{ext.lower()}"
    return re.sub(r"[^A-Za-z0-9._-]+", "-", full)


def release_tag(when: str, ref: str) -> str:
    return f"sources-{when[:7]}" if ref == "refs/heads/main" else "sources-test"


# ---------- GitHub API ----------

def gh(method: str, url: str, token: str, data: bytes | None = None,
       ctype: str = "application/json", tries: int = 4) -> dict:
    for n in range(tries):
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "Content-Type": ctype,
            "User-Agent": "bulgaria-in-numbers-archive"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                body = r.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if n == tries - 1:
                raise
        time.sleep(10 * (n + 1))
    raise RuntimeError("unreachable")


def month_title(tag: str) -> str:
    m = re.fullmatch(r"sources-(\d{4})-(\d{2})", tag)
    return f"Source files, {MONTHS[int(m.group(2)) - 1]} {m.group(1)}" if m else "Source files, test runs"


def get_or_create_release(repo: str, tag: str, token: str) -> dict:
    try:
        return gh("GET", f"{API}/repos/{repo}/releases/tags/{tag}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = {
        "tag_name": tag,
        "target_commitish": os.environ.get("GITHUB_SHA") or "main",
        "name": month_title(tag),
        "body": ("Official source files (PDF, Excel, JSON, CSV, ZIP) exactly as the daily pipeline "
                 "downloaded them this month. Only new versions are stored. "
                 "data/raw-archive/manifest.csv lists each file's address, retrieval time and "
                 "SHA-256 checksum."),
        "make_latest": "false",
    }
    print(f"Creating release {tag}")
    return gh("POST", f"{API}/repos/{repo}/releases", token, json.dumps(body).encode())


def upload(repo: str, release: dict, name: str, path: Path, token: str) -> None:
    url = f"{UPLOADS}/repos/{repo}/releases/{release['id']}/assets?name={urllib.parse.quote(name)}"
    try:
        gh("POST", url, token, path.read_bytes(), "application/octet-stream")
    except urllib.error.HTTPError as e:
        # 422: an asset with this name is already there (same file, same day): nothing to do.
        if e.code != 422:
            raise


# ---------- main ----------

def append_rows(rows: list[dict], path: Path = MANIFEST) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


def main() -> int:
    dry = "--dry-run" in sys.argv
    cap = Path(os.environ.get("RAW_CAPTURE_DIR") or "/tmp/raw-capture")
    captures = load_captures(cap)
    manifest = load_manifest()
    new = select_new(captures, manifest)
    print(f"{len(captures)} files downloaded this run, {len(new)} new versions to store.")
    if not new:
        return 0
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    ref = os.environ.get("GITHUB_REF", "")
    if dry or not (repo and token):
        for c in new:
            print(f"would store {asset_name(c)}  ({c['bytes']:,} bytes) from {c['url']}")
        return 0
    stored_by_sha = {r["sha256"]: (r["release"], r["asset"]) for r in manifest}
    releases: dict[str, dict] = {}
    failed = 0
    for c in new:
        if c["sha256"] in stored_by_sha:
            tag, name = stored_by_sha[c["sha256"]]   # same file already stored from another address
        else:
            tag, name = release_tag(c["retrieved_utc"], ref), asset_name(c)
            try:
                if tag not in releases:
                    releases[tag] = get_or_create_release(repo, tag, token)
                upload(repo, releases[tag], name, cap / f"{c['sha256']}.bin", token)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print(f"::warning::Could not store {name}: {e}")
                continue
            stored_by_sha[c["sha256"]] = (tag, name)
            print(f"stored {tag}/{name}  ({c['bytes']:,} bytes)")
        append_rows([{"retrieved_utc": c["retrieved_utc"], "script": c.get("script", ""),
                      "url": c["url"], "sha256": c["sha256"], "bytes": c["bytes"],
                      "content_type": c.get("content_type", ""), "release": tag, "asset": name}])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
