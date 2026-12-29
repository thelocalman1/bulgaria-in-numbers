"""Direction chips, record notes, split bars and gap shading (scripts/viz.py, chart.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import viz  # noqa: E402
from chart import line_chart, nice_ticks  # noqa: E402


def pts(vals, start=2020):
    return [{"period": f"{start + i}-01", "value": v, "status": ""} for i, v in enumerate(vals)]


class TestViz(unittest.TestCase):
    def test_chip_direction_follows_rounded_value(self):
        self.assertIn('class="chip up"', viz.chip(0.1, "+0.1 pts"))
        self.assertIn('class="chip down"', viz.chip(-0.3, "x"))
        self.assertIn('class="chip flat"', viz.chip(0.04, "x"))  # shows as 0.0
        self.assertIn("\u25B2", viz.chip(1, "x"))

    def test_signed(self):
        self.assertEqual(viz.signed(-1.25), "\u22121.2")
        self.assertEqual(viz.signed(14153, 0), "+14,153")
        self.assertEqual(viz.signed_eur(-0.02), "\u2212\u20AC0.02")

    def test_record_note(self):
        name = lambda p: p[:4]  # noqa: E731
        self.assertEqual(viz.record_note(pts([5, 7, 3, 2, 4, 6]), name), "Highest since 2021")
        self.assertEqual(viz.record_note(pts([5, 7, 4, 3]), name), "Lowest in the series, which starts in 2020")
        self.assertEqual(viz.record_note(pts([5, 3, 4]), name), "")  # match too recent to mention
        self.assertEqual(viz.record_note(pts([5, 4, 4]), name), "")

    def test_diverging_colors_and_total(self):
        out = viz.diverging([("A", 3.0), ("B", -1.0)], total=("All", 2.0))
        self.assertIn('dv-total', out)
        self.assertEqual(out.count('dv-b up'), 2)
        self.assertEqual(out.count('dv-b down'), 1)

    def test_gap_shading_splits_at_crossing(self):
        series = [{"name": "BG", "key": "bg", "points": pts([3, 1, 2])},
                  {"name": "EA", "key": "ea", "points": pts([2, 2, 2])}]
        svg = line_chart(series, "t", gap=("bg", "ea"))
        self.assertGreaterEqual(svg.count('class="gap up"'), 1)
        self.assertGreaterEqual(svg.count('class="gap down"'), 1)
        self.assertNotIn('class="gap', line_chart(series, "t"))

    def test_heatmap_marks_estimates(self):
        out = viz.heatmap([{"period": "2026-11", "value": 6.0, "status": "e"},
                           {"period": "2026-10", "value": -0.5, "status": ""}], "t")
        self.assertIn("6.0*", out)
        self.assertIn("hm-c h0", out)  # below zero

    def test_ticks_cover_the_data(self):
        """The top gridline is never below the highest value (the turnout chart ran over its title)."""
        self.assertEqual(nice_ticks(0, 49.1, 4), [0, 20, 40, 60])
        self.assertEqual(nice_ticks(0, 40, 4), [0, 10, 20, 30, 40])
        for lo, hi in ((0, 49.1), (-15.3, 12.2), (0, 0.2832), (95.2, 181.7), (0, 258.87), (3, 3), (-4, -1)):
            for n in (4, 5):
                t = nice_ticks(lo, hi, n)
                self.assertLessEqual(t[0], lo)
                self.assertGreaterEqual(t[-1], hi)


if __name__ == "__main__":
    unittest.main()
