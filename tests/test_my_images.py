"""The social images are private: nothing comes out of /my-images/ without the emailed link."""
import http.client
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_site  # noqa: E402
import deploy_ftps  # noqa: E402
import ftplib  # noqa: E402

PNG = b"\x89PNG picture"


@unittest.skipUnless(shutil.which("php"), "php is not installed")
class PrivatePageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        (home / "public_html/my-images").mkdir(parents=True)
        (home / "public_html/my-images/index.php").write_text(build_site.images_handler())
        self.dir = home / "social-images-private"
        self.dir.mkdir()
        (self.dir / "wages.png").write_bytes(PNG)
        (self.dir / "gallery.html").write_text("<p>THE GALLERY</p>")
        self.mail = home / "mail.txt"
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        php = subprocess.Popen(["php", "-d", f"sendmail_path=tee -a {self.mail} #", "-S", f"127.0.0.1:{self.port}",
                                "-t", str(home / "public_html")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(php.wait)
        self.addCleanup(php.terminate)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 1).close()
                break
            except OSError:
                time.sleep(0.05)

    def ask(self, query="", method="GET", cookie="", body=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request(method, "/my-images/" + query, body=body,
                    headers={**({"Cookie": cookie} if cookie else {}),
                             **({"Content-Type": "application/x-www-form-urlencoded"} if body else {})})
        r = con.getresponse()
        body = r.read()
        con.close()
        return r, body

    def sign_in(self):
        self.ask(method="POST")
        link = re.search(r"/my-images/(\?key=\S+)", self.mail.read_text()).group(1)
        r, _ = self.ask(link)
        self.assertEqual(r.status, 303)
        return link, r.getheader("Set-Cookie")

    def test_strangers_get_nothing(self):
        for query, cookie in (("", ""), ("?f=wages.png", ""), ("?key=9999999999." + "0" * 64, ""), ("?key[]=1", ""),
                              ("", "__Secure-my-images=9999999999." + "0" * 64)):
            r, body = self.ask(query, cookie=cookie)
            self.assertNotIn(b"GALLERY", body)
            self.assertNotIn(PNG, body)
            self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertEqual(self.ask("?f=wages.png")[0].status, 404)

    def test_link_goes_to_the_site_mailbox_only_and_signs_in(self):
        link, set_cookie = self.sign_in()
        self.assertEqual(re.findall(r"^To: (.*?)\r?$", self.mail.read_text(), re.M), [build_site.CONTACT_EMAIL])
        for word in ("secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(word.lower(), set_cookie.lower())
        cookie = set_cookie.split(";")[0]
        self.assertIn(b"GALLERY", self.ask(cookie=cookie)[1])
        r, body = self.ask("?f=wages.png&d=1", cookie=cookie)
        self.assertEqual((body, r.getheader("Content-Type")), (PNG, "image/png"))
        self.assertIn("private", r.getheader("Cache-Control"))
        for bad in ("secret.key", "../public_html/my-images/index.php", "gallery.html", "mails.json", "posted.json"):
            self.assertEqual(self.ask("?f=" + bad, cookie=cookie)[0].status, 404)
        # the emailed key is not a cookie, and an old key does not work
        self.assertNotIn(b"GALLERY", self.ask(cookie="__Secure-my-images=" + link[5:])[1])
        self.assertEqual(self.ask("?key=1000000000." + link[-64:])[0].status, 403)

    def test_posted_log(self):
        row = "mark=done&id=inflation:2027-01-19&slug=inflation-eu&path=/inflation/&topic=prices"
        self.ask(method="POST", body=row)          # not signed in
        self.assertNotIn(b"[", self.ask("?state=1")[1])
        self.assertFalse((self.dir / "posted.json").exists())
        cookie = self.sign_in_again()
        self.assertEqual(json.loads(self.ask("?state=1", cookie=cookie)[1]), [])
        log = json.loads(self.ask(method="POST", cookie=cookie, body=row)[1])
        self.assertEqual((log[0]["id"], log[0]["did"], len(log)), ("inflation:2027-01-19", "done", 1))
        for bad in ("mark=other&id=a&slug=&path=&topic=", "mark=done&id=%3Cb%3E&slug=&path=&topic=", "mark=done&id=a"):
            self.assertEqual(self.ask(method="POST", cookie=cookie, body=bad)[0].status, 400)
        self.assertEqual(json.loads(self.ask("?state=1", cookie=cookie)[1]), log)
        soon = (date.today() + timedelta(days=3)).isoformat()
        self.assertEqual(json.loads(self.ask(method="POST", cookie=cookie, body=f"{row}&day={soon}")[1])[1]["day"], soon)
        for bad in ("2020-01-01", "2999-01-01", "soon"):
            self.assertEqual(self.ask(method="POST", cookie=cookie, body=f"{row}&day={bad}")[0].status, 400)
        self.ask(method="POST", cookie=cookie, body="mark=undo")
        self.assertEqual(json.loads(self.ask(method="POST", cookie=cookie, body="mark=undo")[1]), [])
        (self.dir / "posted.json").write_text("broken")
        self.assertEqual(self.ask(method="POST", cookie=cookie, body=row)[0].status, 500)
        self.assertEqual((self.dir / "posted.json").read_text(), "broken")

    def sign_in_again(self):
        """The stranger's POST above already sent the link."""
        link = re.search(r"/my-images/(\?key=\S+)", self.mail.read_text()).group(1)
        return self.ask(link)[0].getheader("Set-Cookie").split(";")[0]

    def test_few_emails(self):
        for _ in range(4):
            self.ask(method="POST")
        self.assertEqual(self.mail.read_text().count("Subject:"), 1)


class FakeFtp:
    def __init__(self):
        self.files = {"secret.key": b"k"}

    def mkd(self, name): pass
    def cwd(self, name): pass
    def storbinary(self, cmd, f): self.files[cmd[5:]] = f.read()
    def delete(self, name): del self.files[name]

    def retrbinary(self, cmd, write):
        if cmd[5:] not in self.files:
            raise ftplib.error_perm("550")
        write(self.files[cmd[5:]])


class UploadTest(unittest.TestCase):
    def test_new_picture_replaces_the_old_one(self):
        old = deploy_ftps.PRIVATE_DIR
        self.addCleanup(setattr, deploy_ftps, "PRIVATE_DIR", old)
        with tempfile.TemporaryDirectory() as tmp:
            deploy_ftps.PRIVATE_DIR = d = Path(tmp)
            ftp = FakeFtp()
            for name in ("a.png", "b.png", "gallery.html"):
                (d / name).write_text("one")
            deploy_ftps.upload_private(ftp)
            (d / "a.png").write_text("two")
            (d / "b.png").unlink()
            deploy_ftps.upload_private(ftp)
        self.assertEqual(ftp.files["a.png"], b"two")
        self.assertEqual(set(ftp.files), {"a.png", "gallery.html", "secret.key", deploy_ftps.MANIFEST})

    def test_old_folder_is_removed_once(self):
        class Ftp:
            files, gone = ["social/a.png", "social/index.html"], []

            def nlst(self, d):
                if not self.files:
                    raise ftplib.error_perm("550")
                return list(self.files)

            def delete(self, n): self.files.remove(n)
            def rmd(self, d): self.gone.append(d)
        ftp = Ftp()
        deploy_ftps.remove_folder(ftp, "social")
        deploy_ftps.remove_folder(ftp, "social")
        self.assertEqual((ftp.files, ftp.gone), ([], ["social"]))

    def test_images_stay_out_of_the_public_site(self):
        import social_images
        self.assertNotIn(build_site.SITE_DIR, social_images.OUT_DIR.parents)


if __name__ == "__main__":
    unittest.main()
