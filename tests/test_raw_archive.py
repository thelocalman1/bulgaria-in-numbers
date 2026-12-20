"""Raw source archive: capture hook, choosing new versions, asset names, backup zip."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import archive_sources as a  # noqa: E402
import backup_monthly as b  # noqa: E402


def cap(url, sha, when="2026-12-20T09:30:00Z", **kw):
    return {"url": url, "final_url": url, "sha256": sha, "retrieved_utc": when, "bytes": 10,
            "content_type": kw.get("ctype", ""), "disposition": kw.get("disp", ""), "script": "x.py"}


class SelectTest(unittest.TestCase):
    def test_only_changed_versions(self):
        manifest = [{"url": "u1", "sha256": "aaa"}, {"url": "u1", "sha256": "bbb"},
                    {"url": "u2", "sha256": "ccc"}]
        caps = [cap("u1", "bbb"), cap("u2", "ddd"), cap("u2", "ddd"), cap("u3", "eee"),
                cap("u1", "aaa")]
        new = a.select_new(caps, manifest)
        self.assertEqual([(c["url"], c["sha256"]) for c in new],
                         [("u2", "ddd"), ("u3", "eee"), ("u1", "aaa")])


class NameTest(unittest.TestCase):
    def test_file_url(self):
        c = cap("https://www.nsi.bg/sites/default/files/files/data/timeseries/CPI_1.4_EN.xlsx", "1a2b3c4d" * 8)
        self.assertEqual(a.asset_name(c), "2026-12-20_nsi.bg_CPI_1.4_EN_1a2b3c4d.xlsx")

    def test_api_url_gets_extension_from_type(self):
        c = cap("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr?geo=BG",
                "ff" * 32, ctype="application/json; charset=UTF-8")
        self.assertEqual(a.asset_name(c), "2026-12-20_ec.europa.eu_prc_hicp_minr_ffffffff.json")

    def test_content_disposition_wins(self):
        c = cap("https://bnb.bg/download?id=7", "ab" * 32, disp='attachment; filename="BoP 2026.xlsx"')
        self.assertEqual(a.asset_name(c), "2026-12-20_bnb.bg_BoP-2026_abababab.xlsx")

    def test_tag(self):
        self.assertEqual(a.release_tag("2026-12-20T09:30:00Z", "refs/heads/main"), "sources-2026-12")
        self.assertEqual(a.release_tag("2026-12-20T09:30:00Z", "refs/heads/claude/x"), "sources-test")
        self.assertEqual(a.month_title("sources-2027-01"), "Source files, January 2027")


class HookTest(unittest.TestCase):
    def test_capture_keeps_data_files_only(self):
        """Run a tiny local server and a child Python with the hook, as the workflow does."""
        with tempfile.TemporaryDirectory() as d:
            code = r'''
import http.server, threading, urllib.request, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"v": 1}' if self.path == "/data.json" else b"<html></html>"
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if self.path == "/data.json" else "text/html")
        self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
import sitecustomize
sitecustomize._SKIP_HOSTS = ()  # allow the local test server
base = "http://127.0.0.1:%d" % s.server_port
with urllib.request.urlopen(base + "/data.json") as r:
    assert json.load(r) == {"v": 1}
    assert r.status == 200 and r.headers["Content-Type"] == "application/json"
with urllib.request.urlopen(base + "/page") as r:
    assert r.read() == b"<html></html>"
'''
            env = dict(os.environ, RAW_CAPTURE_DIR=d, PYTHONPATH=str(ROOT / "scripts" / "hooks"))
            subprocess.run([sys.executable, "-c", code], check=True, env=env, timeout=60)
            entries = a.load_captures(Path(d))
            self.assertEqual(len(entries), 1)
            self.assertTrue(entries[0]["url"].endswith("/data.json"))
            self.assertEqual((Path(d) / f"{entries[0]['sha256']}.bin").read_bytes(), b'{"v": 1}')

    def test_skips_own_and_social_hosts(self):
        env = dict(os.environ, RAW_CAPTURE_DIR="/tmp/none", PYTHONPATH=str(ROOT / "scripts" / "hooks"))
        out = subprocess.run([sys.executable, "-c",
                              "import sitecustomize as s;print(s._wanted('https://bulgariainnumbers.eu/x.json','application/json',200),"
                              "s._wanted('https://api.x.com/2/tweets','application/json',200),"
                              "s._wanted('https://www.nsi.bg/a.pdf','application/pdf',200),"
                              "s._wanted('https://www.nsi.bg/','text/html; charset=utf-8',200))"],
                             check=True, env=env, capture_output=True, text=True).stdout.split()
        self.assertEqual(out, ["False", "False", "True", "False"])


class BackupTest(unittest.TestCase):
    def test_last_month(self):
        import datetime as dt
        self.assertEqual(b.last_month(dt.date(2027, 1, 1)), "2026-12")
        self.assertEqual(b.last_month(dt.date(2026, 12, 20)), "2026-11")

    def test_zip_skips_big_files_and_has_data(self):
        assets = [{"name": "small.json", "size": 5}, {"name": "big.zip", "size": b.MAX_FILE_MB * 2_000_000}]
        out = io.BytesIO()
        stats = b.data_zip("2026-12", assets, lambda x: b"hello", out)
        names = zipfile.ZipFile(out).namelist()
        self.assertIn("raw/small.json", names)
        self.assertNotIn("raw/big.zip", names)
        self.assertIn("SKIPPED.txt", names)
        self.assertIn("data/inflation/meta.json", names)
        self.assertEqual(stats["raw"], 1)


if __name__ == "__main__":
    unittest.main()
