"""Upload changed files in site/ to the web host over explicit FTPS.

Reads FTP_HOST, FTP_USER, FTP_PASSWORD and optional FTP_DIR (default
public_html) from the environment, which GitHub Actions fills from secrets.
Keeps a manifest of file hashes on the server and uploads only what changed.

It also keeps the HTTPS rules at the top of the server's root .htaccess (see HTTPS_RULES).
That file is merged, not replaced, because cPanel writes its own lines there (for example the
PHP version), and losing those would break the PHP forms. "--remove-https-rules" takes our block
out again; the workflow runs it if the live HTTPS check after a deploy fails.
"""
from __future__ import annotations

import ftplib
import hashlib
import io
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SITE_DIR  # noqa: E402

MANIFEST = ".deploy-manifest.json"
REMOVED = ["social"]  # in public_html: the old public social cards, removed Dec 30, 2026
PRIVATE_DIR = ROOT / "private" / "social-images"   # made by social_images.py
PRIVATE_REMOTE = "social-images-private"           # in the FTP home, beside public_html
BEGIN = "# BEGIN Bulgaria in Numbers HTTPS"
END = "# END Bulgaria in Numbers HTTPS"
# Every http:// or www. address goes permanently (301) to https://bulgariainnumbers.eu with the
# same path. /.well-known/ is left alone so the SSL certificate can keep renewing itself.
# X-Forwarded-Proto covers hosts where a front proxy ends HTTPS, so there is no redirect loop.
# HSTS tells browsers to use HTTPS for 30 days; browsers ignore it on plain http responses.
HTTPS_RULES = f"""{BEGIN}
<IfModule mod_rewrite.c>
RewriteEngine On
RewriteCond %{{REQUEST_URI}} !^/\\.well-known/
RewriteCond %{{HTTPS}} !=on
RewriteCond %{{HTTP:X-Forwarded-Proto}} !=https
RewriteRule ^ https://bulgariainnumbers.eu%{{REQUEST_URI}} [L,R=301,NE]
RewriteCond %{{REQUEST_URI}} !^/\\.well-known/
RewriteCond %{{HTTP_HOST}} ^www\\. [NC]
RewriteRule ^ https://bulgariainnumbers.eu%{{REQUEST_URI}} [L,R=301,NE]
</IfModule>
<IfModule mod_headers.c>
Header always set Strict-Transport-Security "max-age=2592000"
</IfModule>
{END}
"""


def strip_rules(text: str) -> str:
    start = text.find(BEGIN)
    if start == -1:
        return text
    stop = text.find(END, start)
    stop = len(text) if stop == -1 else stop + len(END)
    return (text[:start] + text[stop:].lstrip("\n")).lstrip("\n")


def merge_rules(text: str) -> str:
    rest = strip_rules(text)
    return HTTPS_RULES + ("\n" + rest if rest.strip() else "")


def read_remote(ftp: ftplib.FTP_TLS, name: str) -> str | None:
    buf = io.BytesIO()
    try:
        ftp.retrbinary(f"RETR {name}", buf.write)
    except ftplib.error_perm:
        return None
    return buf.getvalue().decode("utf-8", "replace")


def update_htaccess(ftp: ftplib.FTP_TLS, remove: bool = False) -> None:
    old = read_remote(ftp, ".htaccess") or ""
    new = strip_rules(old) if remove else merge_rules(old)
    if new == old:
        print("root .htaccess already up to date")
        return
    if not remove and read_remote(ftp, ".htaccess.before-https") is None:
        ftp.storbinary("STOR .htaccess.before-https", io.BytesIO(strip_rules(old).encode()))
    ftp.storbinary("STOR .htaccess", io.BytesIO(new.encode()))
    print("root .htaccess: HTTPS rules " + ("removed" if remove else "written"))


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


def write_x_app(ftp: ftplib.FTP_TLS) -> None:
    """Give the Connect X page (site_static/x-connect/) the app keys, outside public_html."""
    cid, secret = os.environ.get("X_CLIENT_ID"), os.environ.get("X_CLIENT_SECRET")
    if not (cid and secret):
        return
    want = json.dumps({"client_id": cid, "client_secret": secret})
    if read_remote(ftp, "social-data/x-app.json") == want:
        return
    try:
        ftp.mkd("social-data")
    except ftplib.error_perm:
        pass  # already there
    ftp.storbinary("STOR social-data/x-app.json", io.BytesIO(want.encode()))
    print("social-data/x-app.json updated (X app keys for the Connect X page)")


def upload_private(ftp: ftplib.FTP_TLS) -> None:
    """Send the social images to a folder beside public_html, which the web server does not serve.

    Only /my-images/ hands them out, after a sign-in. A file is replaced when it changes and removed
    when it is no longer made. secret.key, mails.json and posted.json there belong to that page and stay."""
    if not (PRIVATE_DIR / "gallery.html").exists():
        return
    try:
        ftp.mkd(PRIVATE_REMOTE)
    except ftplib.error_perm:
        pass  # already there
    ftp.cwd(PRIVATE_REMOTE)
    local = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in PRIVATE_DIR.iterdir()
             if p.suffix == ".png" or p.name == "gallery.html"}
    remote = remote_manifest(ftp)

    def save() -> None:
        ftp.storbinary(f"STOR {MANIFEST}", io.BytesIO(json.dumps(remote, indent=1).encode()))

    changed = sorted((n for n, h in local.items() if remote.get(n) != h), key=lambda n: (n == "gallery.html", n))
    for i, name in enumerate(changed, 1):
        with (PRIVATE_DIR / name).open("rb") as f:
            ftp.storbinary(f"STOR {name}", f)
        remote[name] = local[name]
        if i % 50 == 0:
            save()  # a broken connection does not start all over
    gone = sorted(set(remote) - set(local))
    for name in gone:
        try:
            ftp.delete(name)
        except ftplib.error_perm:
            pass  # already gone
        del remote[name]
    if changed or gone:
        save()
    print(f"Private social images: {len(changed)} of {len(local)} files changed, {len(gone)} removed.")


def remove_folder(ftp: ftplib.FTP_TLS, folder: str) -> None:
    """Delete a folder of plain files that the site no longer has (the deploy itself never deletes)."""
    try:
        names = [n.rsplit("/", 1)[-1] for n in ftp.nlst(folder)]
    except ftplib.error_perm:
        return  # already gone
    names = [n for n in names if n not in (".", "..")]
    try:
        for name in names:
            ftp.delete(f"{folder}/{name}")
        ftp.rmd(folder)
    except ftplib.error_perm as err:
        if names:
            print(f"::warning::{folder}/ could not be removed from the server ({err})")
        return
    print(f"removed {folder}/ from the server ({len(names)} files)")


def connect(host: str, user: str, pw: str, tries: int = 5) -> ftplib.FTP_TLS:
    """The host sometimes stops answering for a few minutes; wait and try again."""
    for n in range(1, tries + 1):
        try:
            ftp = ftplib.FTP_TLS(timeout=60)
            ftp.connect(host, 21)
            ftp.login(user, pw)
            return ftp
        except (OSError, ftplib.error_temp) as err:
            if n == tries:
                raise
            wait = 30 * n
            print(f"FTP connect attempt {n} failed ({err!r}); retrying in {wait} s.")
            time.sleep(wait)
    raise RuntimeError("unreachable")


def main() -> int:
    host, user, pw = (os.environ.get(k) for k in ("FTP_HOST", "FTP_USER", "FTP_PASSWORD"))
    target = os.environ.get("FTP_DIR") or "public_html"
    if not (host and user and pw):
        print("FTP secrets not set; skipping deploy.")
        return 0
    ftp = connect(host, user, pw)
    ftp.prot_p()
    if "--remove-https-rules" not in sys.argv:
        write_x_app(ftp)  # in the FTP home folder, beside public_html, never served
    home = ftp.pwd()
    ftp.cwd(target)
    if "--remove-https-rules" in sys.argv:
        update_htaccess(ftp, remove=True)
        ftp.quit()
        return 0
    local, remote = local_hashes(), remote_manifest(ftp)
    changed = [p for p, h in local.items() if remote.get(p) != h]
    made: set[str] = set()
    for rel in changed:
        ensure_dirs(ftp, rel, made)
        with (SITE_DIR / rel).open("rb") as f:
            ftp.storbinary(f"STOR {rel}", f)
        print(f"uploaded {rel}")
    ftp.storbinary(f"STOR {MANIFEST}", io.BytesIO(json.dumps(local, indent=1).encode()))
    for folder in REMOVED:
        remove_folder(ftp, folder)
    update_htaccess(ftp)
    print(f"Deploy done: {len(changed)} of {len(local)} files changed.")
    try:
        ftp.cwd(home)
        upload_private(ftp)
        ftp.quit()
    except ftplib.all_errors as err:  # the site itself is up; the next run sends what is missing
        print(f"::warning::The private social images were not all uploaded ({err!r})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
