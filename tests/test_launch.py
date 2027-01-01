"""The journalists page, and things that must not appear on the public site."""
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_site  # noqa: E402


class Launch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.site = Path(cls.tmp.name) / "site"
        with mock.patch.object(build_site, "SITE_DIR", cls.site):
            build_site.main()

    def read(self, rel):
        return (self.site / rel).read_text(encoding="utf-8")

    def test_journalists_page(self):
        h = self.read("journalists/index.html")
        src = re.search(r'<iframe class="embed-example" src="/([^"]+)"', h).group(1)
        self.assertTrue((self.site / src / "index.html").exists())
        for href in set(re.findall(r'href="(/[^"#?]*)"', h)):
            target = self.site / href.strip("/")
            self.assertTrue(target.is_file() or (target / "index.html").is_file() or href == "/", href)
        self.assertNotIn("—", h)
        self.assertIn('href="/journalists/"', self.read("index.html"))
        self.assertIn('href="/journalists/"', self.read("contact/index.html"))

    def test_nothing_private_or_planned_is_public(self):
        banned = re.compile(r"github|bluesky|thelocalman|pesho", re.I)
        # Only our own pages and code: a word in downloaded data must not stop the daily update.
        own = ["index", "about/index", "contact/index", "corrections/index", "journalists/index",
               "method/index", "newsletter/index", "privacy/index", "support/index"]
        for p in [self.site / f"{x}.html" for x in own] + list((self.site / "assets").iterdir()):
            if p.suffix in (".html", ".js", ".css"):
                m = banned.search(p.read_text(encoding="utf-8", errors="ignore"))
                self.assertIsNone(m, f"{p.relative_to(self.site)}: {m and m.group(0)}")


if __name__ == "__main__":
    unittest.main()
