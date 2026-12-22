"""Interactive charts, embed pages and PNG links."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chart  # noqa: E402
import embed  # noqa: E402
import chart_png  # noqa: E402


def series():
    pts = lambda vals: [{"period": f"2026-{i + 1:02d}", "value": v, "status": "e" if i == len(vals) - 1 else ""}  # noqa: E731
                        for i, v in enumerate(vals)]
    return [{"name": "Bulgaria", "key": "bg", "points": pts([3.0, 4.2, 5.1])},
            {"name": "Euro area", "key": "ea", "points": pts([2.0, 2.1, 2.2])}]


class ChartTest(unittest.TestCase):
    def test_hit_columns_carry_values_positions_and_fallback_title(self):
        svg = chart.line_chart(series(), "Test")
        hits = re.findall(r'<rect class="hit"[^>]*>.*?</rect>', svg)
        self.assertEqual(len(hits), 3)
        last = hits[-1]
        self.assertIn('data-bg="5.1*"', last)
        self.assertIn("data-y-bg=", last)
        self.assertIn("data-y-ea=", last)
        self.assertIn("<title>Mar 2026: Bulgaria 5.1% (flash), Euro area 2.2% (flash)</title>", last)


class EmbedTest(unittest.TestCase):
    def setUp(self):
        embed.CHARTS.clear()

    def test_block_registers_chart_and_offers_png_and_embed(self):
        html = embed.block("test", "/inflation/", "Test chart", "legend", "<svg></svg>",
                           "Eurostat, dataset x, retrieved December 12, 2026", "https://example.org")
        self.assertIn('href="/charts/test.png"', html)
        self.assertIn("<!--png:test-->", html)
        self.assertIn("https://bulgariainnumbers.eu/embed/test/", html)
        self.assertIn("CC BY 4.0", html)
        page = embed.pages("<!--head-->", "<!--scripts-->")["embed/test/index.html"]
        self.assertIn('content="noindex"', page)
        self.assertIn("Source: ", page)
        self.assertIn("Bulgaria in Numbers", page)
        self.assertIn("by/4.0", page)
        self.assertNotIn("—", html + page)

    def test_block_offers_share_links_without_outside_scripts(self):
        html = embed.block("test", "/inflation/", "Prices & wages", "l", "<svg></svg>", "S")
        self.assertIn('class="share-box"', html)
        self.assertIn('data-url="https://bulgariainnumbers.eu/inflation/"', html)
        self.assertIn('data-png="/charts/test.png"', html)
        html = embed.fill_share_title(html, "Prices & wages | Bulgaria in Numbers")
        self.assertIn('data-title="Prices &amp; wages"', html)
        self.assertIn("https://x.com/intent/post?text=Prices%20%26%20wages&amp;url=https%3A%2F%2Fbulgariainnumbers.eu%2Finflation%2F", html)
        self.assertIn("facebook.com/sharer/sharer.php?u=https%3A%2F%2Fbulgariainnumbers.eu%2Finflation%2F", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("github", html.lower())

    def test_still_html_is_light_static_and_offline(self):
        embed.block("test", "/inflation/", "T", "l", "<svg></svg>", "S")
        page = embed.pages('<link rel="stylesheet" href="https://fonts.googleapis.com/x">\n'
                           '<link rel="stylesheet" href="/assets/style.css?v=1">',
                           '<script src="/assets/chart.js"></script>')["embed/test/index.html"]
        s = chart_png.still_html(page, False)
        self.assertIn('data-theme="light"', s)
        self.assertIn('class="embed png"', s)
        self.assertNotIn("<script", s)
        self.assertNotIn("fonts.googleapis", s)
        self.assertIn("file://", s)


class EveryVisualTest(unittest.TestCase):
    """Every chart, ranking, map and trend line on the built site carries Share, PNG and embed."""

    def setUp(self):
        embed.CHARTS.clear()

    def test_visual_shares_its_own_title_and_borrows_the_source(self):
        embed.block("main", "/x/", "Main", "l", "<svg></svg>", "Eurostat, dataset x", "https://example.org")
        out = embed.visual("rank", "/x/", "Rates & ranks", '<ol class="ranking"></ol>', like="main", legend="Unit, %.")
        self.assertIn('data-title="Rates &amp; ranks"', out)
        self.assertIn('href="/charts/rank.png"', out)
        page = embed.pages("", "")["embed/rank/index.html"]
        self.assertIn("Eurostat, dataset x", page)
        self.assertIn("Unit, %.", page)
        with self.assertRaises(ValueError):
            embed.visual("nosource", "/x/", "T", "")

    def test_no_visual_on_the_site_lacks_the_tools(self):
        import build_site
        if not (build_site.SITE_DIR / "inflation" / "index.html").exists():
            build_site.main()
        missing = []
        for f in build_site.SITE_DIR.rglob("index.html"):
            rel = f.relative_to(build_site.SITE_DIR).as_posix()
            if rel.startswith(("embed/", "social/")):
                continue
            text = f.read_text()
            rest = re.sub(r'<div class="(?:chart-wrap|visual)">.*?<div class="chart-tools">', "", text, flags=re.S)
            missing += [(rel, v) for v in re.findall(
                r'class="(ranking[^"]*|diverging|heatmap|pmap|multiples|chart (?:wide|narrow)[^"]*)"', rest)]
            missing += [(rel, "spark") for part in rest.split('<svg class="spark"')[1:]
                        if "chart-tools" not in part.split("</section>")[0]]
        self.assertEqual(missing, [], "wrap these in embed.block(), embed.visual() or embed.headline()")


if __name__ == "__main__":
    unittest.main()
