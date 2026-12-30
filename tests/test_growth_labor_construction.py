"""Economic growth, labor costs and construction pages, and the consumption ranking."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eurostat_topic as et  # noqa: E402
import page_construction as pc  # noqa: E402
import page_growth as pg  # noqa: E402
import page_labor_costs as pl  # noqa: E402

NOW = datetime(2026, 12, 22, tzinfo=timezone.utc)


def by(key, bg, eu, period, status="p", **more):
    """SYNTHETIC values that only exercise the wording."""
    rows = {(key, "BG"): [{"period": period, "value": bg, "status": status}],
            (key, "EU27_2020"): [{"period": period, "value": eu, "status": ""}]}
    for k, v in more.items():
        rows[(k, "BG")] = [{"period": "2026-09", "value": 1.0, "status": ""},
                           {"period": period, "value": v, "status": status}]
    return rows


class PeriodAge(unittest.TestCase):
    def test_growth_since_joining(self):
        import page_growth as pg
        s = lambda a, b, st="": [{"period": "2006", "value": a, "status": ""}, {"period": "2025", "value": b, "status": st}]  # noqa: E731
        ix = pg.since_joining({("gdp_index", "BG"): s(80.0, 120.0), ("gdp_index", "RO"): s(50.0, 80.0, "p"),
                               ("gdp_index", pg.tp.EU): s(100.0, 125.0)})
        self.assertEqual(pg.joining_text(ix), "Bulgaria and Romania joined the EU on January 1, 2007. In 2025, Bulgaria's economy was "
                         "50% larger than in 2006, after inflation. Romania's was 60% larger (provisional), and the economy of the EU "
                         "as a whole was 25% larger.")

    def test_quarter_counts_from_its_last_month(self):
        self.assertAlmostEqual(et._age("2026-Q3", NOW), 0.25)
        self.assertAlmostEqual(et._age("2025-Q4", NOW), 1.0)
        self.assertAlmostEqual(et._age("2026-10", NOW), 2 / 12)

    def test_old_quarter_is_refused(self):
        s = et.Series("x", "d", [], "", (-50, 50), max_age=0.75)
        row = {"series": "x", "geo": "BG", "period": "2025-Q4", "value": 1.0, "status": ""}
        with self.assertRaises(et.ValidationError):
            et.validate(s, [row], [], NOW)


class Wording(unittest.TestCase):
    def test_growth(self):
        lead, rest = pg.sentences(by(pg.YOY, 2.5, 1.5, "2026-Q3", gdp_qoq=-0.6))
        self.assertIn("2.5% larger in the third quarter of 2026 than a year earlier", lead)
        self.assertIn("provisional", lead)
        self.assertIn("The EU economy grew 1.5% over the same year.", rest)
        self.assertIn("Compared with the previous quarter, the economy shrank 0.6%.", rest)
        lead, _ = pg.sentences(by(pg.YOY, -0.04, 1.5, "2026-Q3", status=""))
        self.assertIn("the same size in the third quarter of 2026 as a year earlier", lead)
        self.assertNotIn("provisional", lead)

    def test_labor_costs(self):
        lead, rest = pl.sentences(by(pl.TOTAL, 10.3, 3.6, "2026-Q3"))
        self.assertIn("cost employers in Bulgaria 10.3% more", lead)
        self.assertIn("The change across the EU was +3.6%.", rest)

    def test_construction(self):
        lead, rest = pc.sentences(by(pc.YOY, -1.4, 0.0, "2026-10", output_mom=0.7, output_index=112.9))
        self.assertIn("1.4% less work in October 2026 than a year earlier", lead)
        self.assertIn("Across the EU, construction output did not change over the same year.", rest)
        self.assertTrue(any(s.startswith("Compared with September 2026, output in Bulgaria rose 0.7%") for s in rest))
        self.assertIn("It was 13% above the average for 2021.", rest)


if __name__ == "__main__":
    unittest.main()
