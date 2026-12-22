"""Topic hubs, the All numbers index and the search index (scripts/hubs.py, figures.py)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import figures  # noqa: E402
import hubs  # noqa: E402
import nav  # noqa: E402


def fake_page(title, description, path, body):
    return f'<html><head><title>{title}</title><meta name="description" content="{description}"></head><body><main>{body}</main></body></html>'


SUMMARY = {"value": 6.0, "period": "2026-11", "flash": False, "lead": "Prices rose.", "paras": ["Prices rose.", "More."],
           "source": {"label": "Eurostat, dataset prc_hicp_minr", "url": "https://example.org", "retrieved": "2026-12-20"}}


class HubTests(unittest.TestCase):
    def test_every_page_in_one_topic_with_a_hub_path(self):
        ids = [p[0] for t in nav.TOPICS for p in t["pages"]]
        self.assertEqual(len(ids), len(set(ids)))
        for t in nav.TOPICS:
            self.assertTrue(t["path"].startswith("/") and t["path"].endswith("/"))
            self.assertTrue(t["intro"])
        self.assertLessEqual(len(nav.TOPICS), 10)

    def test_empty_topics_stay_out_of_menus(self):
        html = nav.menus({"inflation"})
        self.assertIn("/prices/", html)
        self.assertNotIn("/money-and-debt/", html)
        self.assertNotIn("/people/", html)
        self.assertIn("/all-numbers/", html)
        self.assertIn("/search/", html)

    def test_moved_topics_point_to_a_topic(self):
        paths = {t["path"] for t in nav.TOPICS}
        for old, new in nav.MOVED_HUBS.items():
            self.assertNotIn(old, paths)
            self.assertIn(new, paths)

    def test_kicker_links_to_hub(self):
        self.assertIn('href="/prices/"', nav.kicker("inflation"))

    def test_build_hubs_index_and_search(self):
        files, rows = hubs.build(fake_page, lambda d: d, {"inflation": SUMMARY}, {"inflation"})
        self.assertIn("prices/index.html", files)
        self.assertNotIn("people/index.html", files)
        self.assertIn("all-numbers/index.html", files)
        self.assertIn("6.0%", files["prices/index.html"])
        self.assertTrue(files["data/all-numbers.csv"].startswith("topic,figure,latest_value"))
        # Extra figures appear only when their page is built.
        self.assertTrue(all(r["href"].split("#")[0] in ("/inflation/",) or r["topic"] == "prices"
                            for r in rows))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for rel, content in files.items():
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text(content)
            (d / "embed" / "x").mkdir(parents=True)
            (d / "embed" / "x" / "index.html").write_text("<title>embed</title>")
            idx = json.loads(hubs.search_index(d, rows))
        urls = [e["u"] for e in idx]
        self.assertIn("/prices/", urls)
        self.assertNotIn("/embed/x/", urls)
        self.assertNotIn("/search/", urls)
        self.assertTrue(any(e["k"] == "Figure" and e["v"] == "6.0%" for e in idx))

    def test_extras_read_real_data(self):
        for fn in figures.EXTRAS:
            try:
                got = fn()
            except FileNotFoundError:
                continue
            if got:
                topic, name, value, label, src, href = got
                self.assertIn(topic, nav.HUBS)
                self.assertTrue(value and label and src["url"].startswith("https://"), fn.__name__)


if __name__ == "__main__":
    unittest.main()
