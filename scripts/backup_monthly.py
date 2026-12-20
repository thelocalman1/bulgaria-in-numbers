"""Monthly backup to the web host (bulinfo), outside the public website folder.

Once a month (workflow .github/workflows/backup.yml) this:
  1. zips last month's raw source files (the "sources-YYYY-MM" GitHub release), the
     data/ folder (every figure as CSV, with meta.json) and the raw-archive manifest, and
     uploads it over FTPS to backups/bulgaria-in-numbers-YYYY-MM.zip in the FTP home folder;
  2. copies the newsletter list folder (newsletter-data/, only kept on the web host) into
     backups/newsletter-YYYY-MM-DD.zip on the same host. The list never leaves the host
     through GitHub: it is not written to the repository, a release or a workflow artifact;
  3. keeps the newest KEEP copies of each and deletes older ones;
  4. writes backups/README.txt and prints a summary for the notification issue (summary.md).

The backups folder sits beside public_html, so the web server never serves it. To keep a copy
on a computer, open cPanel > File Manager > backups and download the zip files.

Raw files bigger than MAX_FILE_MB (the daily KZP shop price archives) stay in the GitHub
release only, to keep the host's disk use small; the zip lists them in SKIPPED.txt.

Usage: python scripts/backup_monthly.py [YYYY-MM]   (default: last month)
Needs FTP_HOST, FTP_USER, FTP_PASSWORD, GITHUB_TOKEN, GITHUB_REPOSITORY.
"""
from __future__ import annotations

import datetime as dt
import ftplib
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_sources import API, MANIFEST, gh  # noqa: E402
from deploy_ftps import connect  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = "backups"
NEWSLETTER_DIR = "newsletter-data"
MAX_FILE_MB = 25
KEEP = 12
README = """Bulgaria in Numbers backups (made by the monthly GitHub workflow "Monthly backup").

bulgaria-in-numbers-YYYY-MM.zip
    raw/      official source files downloaded that month (also in the GitHub release
              sources-YYYY-MM). Files over {mb} MB are only in the release; see SKIPPED.txt.
    data/     every figure on the site as CSV, with source notes (meta.json)
    manifest.csv  address, retrieval time and SHA-256 checksum of every stored source file

newsletter-YYYY-MM-DD.zip
    the newsletter list folder (subscribers.csv opens in Excel). Personal data: keep it private.

The newest {keep} of each are kept. This folder is outside public_html and is not on the web.
To keep a copy on your computer: cPanel > File Manager > backups > right-click > Download.
"""


def last_month(today: dt.date) -> str:
    first = today.replace(day=1)
    return (first - dt.timedelta(days=1)).strftime("%Y-%m")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download_asset(asset: dict, token: str) -> bytes:
    """Ask the API for the file (works for private repos too), then fetch the signed download
    address it redirects to without the token."""
    req = urllib.request.Request(asset["url"], headers={
        "Authorization": f"Bearer {token}", "Accept": "application/octet-stream",
        "User-Agent": "bulgaria-in-numbers-backup"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=600) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            raise
        where = e.headers["Location"]
    with urllib.request.urlopen(urllib.request.Request(
            where, headers={"User-Agent": "bulgaria-in-numbers-backup"}), timeout=600) as r:
        return r.read()


def release_assets(repo: str, tag: str, token: str) -> list[dict]:
    try:
        rel = gh("GET", f"{API}/repos/{repo}/releases/tags/{tag}", token)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise
    assets, page = [], 1
    while True:
        batch = gh("GET", f"{API}/repos/{repo}/releases/{rel['id']}/assets?per_page=100&page={page}", token)
        assets += batch
        if len(batch) < 100:
            return assets
        page += 1


def data_zip(month: str, assets: list[dict], fetch, out) -> dict:
    """Write the zip to the file object out; fetch(asset) -> bytes. Returns counts."""
    stats = {"raw": 0, "raw_bytes": 0, "skipped": [], "data_files": 0}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for a in sorted(assets, key=lambda a: a["name"]):
            if a["size"] > MAX_FILE_MB * 1_000_000:
                stats["skipped"].append(f"{a['name']}  {a['size']:,} bytes")
                continue
            z.writestr(f"raw/{a['name']}", fetch(a))
            stats["raw"] += 1
            stats["raw_bytes"] += a["size"]
        if stats["skipped"]:
            z.writestr("SKIPPED.txt", f"Only in the GitHub release sources-{month}:\n"
                       + "\n".join(stats["skipped"]) + "\n")
        for p in sorted((ROOT / "data").rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(ROOT).as_posix())
                stats["data_files"] += 1
        if MANIFEST.exists():
            z.write(MANIFEST, "manifest.csv")
    return stats


def newsletter_zip(ftp: ftplib.FTP_TLS) -> tuple[bytes, int | None]:
    """Zip of newsletter-data/ read over FTPS, and the number of subscribers (None if no list)."""
    try:
        names = [n.rsplit("/", 1)[-1] for n in ftp.nlst(NEWSLETTER_DIR)]
    except ftplib.error_perm:
        return b"", None
    buf, subs = io.BytesIO(), None
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(names):
            if n in (".", "..", ".lock") or n.endswith(".tmp"):
                continue
            b = io.BytesIO()
            try:
                ftp.retrbinary(f"RETR {NEWSLETTER_DIR}/{n}", b.write)
            except ftplib.error_perm:
                continue   # a folder, not a file
            z.writestr(f"newsletter-data/{n}", b.getvalue())
            if n == "subscribers.json":
                try:
                    subs = len(json.loads(b.getvalue() or b"{}"))
                except json.JSONDecodeError:
                    pass
    return buf.getvalue(), subs if names else None


def prune(ftp: ftplib.FTP_TLS, prefix: str, keep: int = KEEP) -> list[str]:
    names = sorted(n.rsplit("/", 1)[-1] for n in ftp.nlst(BACKUP_DIR))
    old = [n for n in names if n.startswith(prefix) and n.endswith(".zip")][:-keep]
    for n in old:
        ftp.delete(f"{BACKUP_DIR}/{n}")
    return old


def main() -> int:
    month = sys.argv[1] if len(sys.argv) > 1 else last_month(dt.datetime.now(dt.timezone.utc).date())
    host, user, pw = (os.environ.get(k) for k in ("FTP_HOST", "FTP_USER", "FTP_PASSWORD"))
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not (host and user and pw and repo and token):
        print("FTP or GitHub settings missing; no backup made.")
        return 1
    tag = f"sources-{month}"
    assets = release_assets(repo, tag, token)
    blob = tempfile.TemporaryFile()
    stats = data_zip(month, assets, lambda a: download_asset(a, token), blob)
    size = blob.tell()
    blob.seek(0)
    ftp = connect(host, user, pw)
    ftp.prot_p()
    try:
        ftp.mkd(BACKUP_DIR)
    except ftplib.error_perm:
        pass   # already there
    data_name = f"bulgaria-in-numbers-{month}.zip"
    ftp.storbinary(f"STOR {BACKUP_DIR}/{data_name}", blob)
    nl_blob, subs = newsletter_zip(ftp)
    nl_name = ""
    if nl_blob:
        nl_name = f"newsletter-{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}.zip"
        ftp.storbinary(f"STOR {BACKUP_DIR}/{nl_name}", io.BytesIO(nl_blob))
    ftp.storbinary(f"STOR {BACKUP_DIR}/README.txt",
                   io.BytesIO(README.format(mb=MAX_FILE_MB, keep=KEEP).encode()))
    removed = prune(ftp, "bulgaria-in-numbers-") + prune(ftp, "newsletter-")
    ftp.quit()

    lines = [
        f"The monthly backup for {month} is on the web host, in the `backups` folder beside public_html (not on the web).",
        "",
        f"- `{data_name}`: {size / 1e6:.1f} MB. {stats['raw']} raw source files from the "
        f"release `{tag}`, {stats['data_files']} data files, and the checksum manifest.",
    ]
    if stats["skipped"]:
        lines.append(f"- {len(stats['skipped'])} files over {MAX_FILE_MB} MB stay only in the GitHub release `{tag}`.")
    if nl_name:
        n = "an unknown number of confirmed subscribers" if subs is None else \
            f"{subs} confirmed subscriber{'' if subs == 1 else 's'}"
        lines.append(f"- `{nl_name}`: newsletter list, {n}.")
    else:
        lines.append("- No newsletter list found on the host yet, so none was copied.")
    if removed:
        lines.append(f"- Older copies removed: {', '.join(removed)}.")
    lines += ["", "To keep a copy on your computer: cPanel > File Manager > `backups` > right-click a zip > Download."]
    text = "\n".join(lines)
    print(text)
    Path("summary.md").write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
