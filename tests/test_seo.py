import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import seo  # noqa: E402


def ld(text):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
                      .group(1).replace("<\\/", "</"))


class Head(unittest.TestCase):
    def test_indicator_page_has_dataset(self):
        h = seo.head("Inflation in Bulgaria: 6.0% in November 2026", "Lead.", "/inflation/")
        self.assertIn('og:url" content="https://bulgariainnumbers.eu/inflation/"', h)
        self.assertIn("/charts/inflation.png", h)
        node = ld(h)["@graph"][0]
        self.assertEqual(node["@type"], "Dataset")
        self.assertGreaterEqual(len(node["description"]), 50)
        self.assertEqual(node["license"], seo.LICENSE)

    def test_dataset_descriptions_have_no_figures(self):
        # Fixed text must never carry numbers that could go stale (years and dates are allowed).
        for path, d in seo.DATASETS.items():
            text = re.sub(r"\b(19|20)\d\d\b|January 1\b|Euro-super 95", "", d["description"] + d["name"])
            self.assertFalse(re.search(r"\d", text), path)

    def test_every_dataset_in_the_markup_is_complete(self):
        # Search Console reports a Dataset without a description (50 to 5,000 characters) or license.
        for path in seo.DATASETS:
            main = ld(seo.head("T", "D.", path))["@graph"][0]
            for node in [main] + [s for s in main["isBasedOn"] if s["@type"] == "Dataset"]:
                with self.subTest(path=path, name=node["name"]):
                    self.assertTrue(50 <= len(node["description"]) <= 5000)
                    self.assertTrue(node["license"].startswith("https://"))

    def test_home_has_website(self):
        types = [n["@type"] for n in ld(seo.head("Bulgaria in Numbers", "D.", "/"))["@graph"]]
        self.assertEqual(types, ["Organization", "WebSite"])

    def test_other_pages_use_default_image_and_no_json_ld(self):
        h = seo.head("Contact", "D.", "/contact/")
        self.assertIn(seo.DEFAULT_IMAGE, h)
        self.assertNotIn("ld+json", h)


class Finalize(unittest.TestCase):
    def test_sitemap_images_and_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "inflation").mkdir()
            (site / "data").mkdir()
            (site / "newsletter" / "confirmed").mkdir(parents=True)
            (site / "data" / "inflation-hicp-annual-rate.csv").write_text("x")
            (site / "index.html").write_text("<head>" + seo.head("H", "D.", "/") + "</head>")
            (site / "inflation" / "index.html").write_text("<head>" + seo.head("I", "D.", "/inflation/") + "</head>")
            (site / "newsletter" / "confirmed" / "index.html").write_text(
                '<head>\n<meta name="robots" content="noindex">\n</head>')
            urls = seo.finalize(site)
            self.assertEqual(urls, ["/", "/inflation/"])
            sm = (site / "sitemap.xml").read_text()
            self.assertIn("<loc>https://bulgariainnumbers.eu/inflation/</loc>", sm)
            self.assertNotIn("confirmed", sm)
            self.assertIn("Sitemap: https://bulgariainnumbers.eu/sitemap.xml", (site / "robots.txt").read_text())
            page = (site / "inflation" / "index.html").read_text()
            # No chart PNG was made, so the preview falls back to the default image.
            self.assertIn(f'og:image" content="{seo.SITE_URL}{seo.DEFAULT_IMAGE}"', page)
            self.assertEqual(len(ld(page)["@graph"][0]["distribution"]), 1)


if __name__ == "__main__":
    unittest.main()
