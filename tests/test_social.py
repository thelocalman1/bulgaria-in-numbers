"""Social cards: built from the stored data, every card names its source and link."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import social_cards as sc  # noqa: E402


class SocialCardTest(unittest.TestCase):
    def test_every_card_has_figure_source_and_link(self):
        for fn in sc.CARDS:
            c = fn()
            if c is None:
                continue
            with self.subTest(card=c["slug"]):
                page = sc.card_html(c)
                self.assertIn(c["figure"], page)
                self.assertIn("Source: ", page)
                self.assertIn(sc.SITE + c["path"].rstrip("/"), page)
                self.assertNotIn("—", page + sc.post_text(c))  # no em dashes in card copy
                self.assertIn(c["source"], sc.post_text(c))

    def test_bars_start_at_zero_and_scale_to_the_largest(self):
        svg = sc.svg_bars([{"name": "A", "value": 50}, {"name": "B", "value": 100}], str)
        widths = [float(x.split('"')[0]) for x in svg.split('width="')[2:]]
        self.assertAlmostEqual(widths[1], 2 * widths[0], places=1)

    def test_axis_reaches_the_highest_value(self):
        svg = sc.svg_lines([{"name": "BG", "color": sc.ACCENT,
                             "points": [("2000", 8.17), ("2001", 7.9)]}],
                           lambda p: p, str, lambda t: f"{t:g}", floor_zero=False)
        ticks = [float(t.split(">")[1].split("<")[0]) for t in svg.split('class="tick"')[1:-2]]
        self.assertGreaterEqual(max(ticks), 8.17)


if __name__ == "__main__":
    unittest.main()
