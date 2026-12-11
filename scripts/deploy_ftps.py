"""Upload changed files in site/ to the web host over explicit FTPS.

Reads FTP_HOST, FTP_USER, FTP_PASSWORD and optional FTP_DIR (default
public_html) from the environment, which GitHub Actions fills from secrets.
Keeps a manifest of file hashes on the server and uploads only what changed.
"""
from __future__ import annotations

import ftplib
import hashlib
import io
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SITE_DIR  # noqa: E402

MANIFEST = ".deploy-manifest.json"


def local_hashes() -> dict[str, str]:
    return {p.relative_to(SITE_DIR).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(SITE_DIR.rglob("*")) if p.is_file()}


def remote_manifest(ftp: ftplib.FTP_TLS) -> dict[str, str]:
    buf = io.BytesIO()
    try:
        ftp.retrbinary(f"RETR {MANIFEST}", buf.write)
        return json.loads(buf.getvalue() or b"{}")
    except (ftplib.error_perm, json.JSONDecodeError):
        return {}


def ensure_dirs(ftp: ftplib.FTP_TLS, rel: str, made: set[str]) -> None:
    parts = rel.split("/")[:-1]
    for i in range(1, len(parts) + 1):
        d = "/".join(parts[:i])
        if d in made:
            continue
        try:
            ftp.mkd(d)
        except ftplib.error_perm:
            pass  # already exists
        made.add(d)


def main() -> int:
    host, user, pw = (os.environ.get(k) for k in ("FTP_HOST", "FTP_USER", "FTP_PASSWORD"))
    target = os.environ.get("FTP_DIR") or "public_html"
    if not (host and user and pw):
        print("FTP secrets not set; skipping deploy.")
        return 0
    ftp = ftplib.FTP_TLS(timeout=60)
    ftp.connect(host, 21)
    ftp.login(user, pw)
    ftp.prot_p()
    ftp.cwd(target)
    local, remote = local_hashes(), remote_manifest(ftp)
    changed = [p for p, h in local.items() if remote.get(p) != h]
    made: set[str] = set()
    for rel in changed:
        ensure_dirs(ftp, rel, made)
        with (SITE_DIR / rel).open("rb") as f:
            ftp.storbinary(f"STOR {rel}", f)
        print(f"uploaded {rel}")
    ftp.storbinary(f"STOR {MANIFEST}", io.BytesIO(json.dumps(local, indent=1).encode()))
    ftp.quit()
    print(f"Deploy done: {len(changed)} of {len(local)} files changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
