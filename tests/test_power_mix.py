"""Electricity by source: quarters, shares and wording. The figures are SYNTHETIC."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import analysis  # noqa: E402
import power_mix as pm  # noqa: E402


def month_rows(geo, months, **values):
    return [{"series": k, "geo": geo, "period": m, "value": v, "status": ""} for m in months for k, v in values.items()]


Q3 = ["2026-07", "2026-08", "2026-09"]
BG = dict(total=100, renewables=40, solar=25, wind=5, hydro_all=9, pumped=2, biofuels=3, nuclear=35, fossil=20)
ROWS = (month_rows("BG", Q3, **BG) + month_rows("BG", ["2026-10", "2026-11", "2026-12"], **BG)
        + month_rows(pm.EU, Q3, total=1000, renewables=505) + month_rows(pm.EU, ["2026-10"], total=1000, renewables=1))


class PowerMix(unittest.TestCase):
    def setUp(self):
        self.q = pm.quarters(ROWS)

    def test_only_full_quarters_shared_with_the_eu(self):
        self.assertNotIn(("total", pm.EU, "2026-Q4"), self.q)
        self.assertEqual(pm.latest(self.q), "2026-Q3")

    def test_share_divides_by_the_whole_total(self):
        self.assertAlmostEqual(pm.share(self.q, "renewables", "BG", "2026-Q3"), 40.0)

    def test_mix_adds_up_and_leaves_pumped_storage_out_of_hydro(self):
        m = pm.mix(self.q, "BG", "2026-Q3")
        self.assertAlmostEqual(m["hydro"], 7.0)
        self.assertAlmostEqual(sum(m.values()), 100.0)
        self.assertIsNone(pm.mix(self.q, pm.EU, "2026-Q3"))

    def test_sentences(self):
        lead, rest = pm.sentences(self.q)
        self.assertIn("40.0% of the electricity generated in Bulgaria in the third quarter of 2026", lead)
        self.assertIn("50.5% in the EU", lead)
        self.assertIn("Solar was the largest renewable source, with 25.0%", rest[-1])
        self.assertIn("hydro with 7.0%", rest[-1])


class ScheduledArticles(unittest.TestCase):
    def test_article_waits_for_its_date(self):
        self.assertFalse(analysis.due("2027-03-02", date(2027, 3, 1)))
        self.assertTrue(analysis.due("2027-03-02", date(2027, 3, 2)))


if __name__ == "__main__":
    unittest.main()
