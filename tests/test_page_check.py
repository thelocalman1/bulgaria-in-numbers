"""The check for pages that fall behind their source, and the yearly fuel price change text.
Dates come from the repository's files or are SYNTHETIC."""
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eurostat_topic as et  # noqa: E402
import page_check as pc  # noqa: E402
import page_fuel as pf  # noqa: E402
from fetch_fuel_hicp import SERIES  # noqa: E402


class PageCheck(unittest.TestCase):
    def test_every_listed_file_has_a_newest_period(self):
        for what, _page, name, column, _limit in pc.PERIODS:
            self.assertIsNotNone(pc.newest(pc.DATA / name, column), what)

    def test_period_end(self):
        self.assertEqual(pc.period_end("2025"), date(2025, 12, 31))
        self.assertEqual(pc.period_end("2026-Q3"), date(2026, 9, 30))
        self.assertEqual(pc.period_end("2026-11"), date(2026, 11, 30))
        self.assertEqual(pc.period_end("2026-12-14"), date(2026, 12, 14))

    def test_problems_are_reported_once(self):
        today = date(2026, 12, 22)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "x").mkdir()
            (d / "runs").mkdir()
            (d / "fuel").mkdir()
            (d / "x" / "meta.json").write_text(json.dumps(
                {"dataset": "une_rt_m", "eurostat_updated": "2026-12-01T11:00:00+0100"}))
            (d / "runs" / "state.json").write_text('{"full_check": "2026-12-21"}')
            (d / "fuel" / "fuel_prices_weekly.csv").write_text("geo,period,value\nBG,2026-12-14,1\nEL,2026-12-21,1\n")
            self.assertEqual(pc.problems(today, {"une_rt_m": date(2026, 12, 1)}, d), [])
            # an update from yesterday still has time to reach the site
            self.assertEqual(pc.problems(today, {"une_rt_m": date(2026, 12, 21)}, d), [])
            toc, state = {"une_rt_m": date(2026, 12, 18)}, {}
            self.assertIn("`une_rt_m`", "\n".join(pc.report(state, today, toc, d)))
            self.assertEqual(pc.report(state, today, None, d), [])
            self.assertEqual(pc.report(state, today, toc, d), [])
            later = "\n".join(t for _k, t in pc.problems(today + timedelta(days=30), toc, d))
            self.assertIn("last finished on 2026-12-21", later)
            self.assertIn("Weekly Oil Bulletin", later)


class FuelChange(unittest.TestCase):
    def rows(self, **bg):
        by = {("fuels", g): [{"period": "2026-11", "value": v, "status": ""}]
              for g, v in {"BG": bg["fuels"], "LT": 32.4, "HU": 7.5, "EU27_2020": 19.7}.items()}
        for k in ("diesel", "petrol"):
            by[(k, "BG")] = [{"period": "2026-11", "value": bg[k], "status": ""}]
        return by

    def test_sentences(self):
        lead, rest = pf.hicp_sentences(self.rows(fuels=34.7, diesel=40.0, petrol=-1.0))
        self.assertEqual(lead, "Fuel for cars in Bulgaria cost 34.7% more in November 2026 than a year earlier, "
                               "the largest rise of the 3 EU countries with data.")
        self.assertEqual(rest, ["Across the EU, fuel prices rose 19.7% over the same year.",
                                "In Bulgaria, diesel rose 40.0% and petrol fell 1.0%."])
        lead, _ = pf.hicp_sentences(self.rows(fuels=30.0, diesel=1.0, petrol=1.0))
        self.assertIn("the second largest rise of the 3 EU countries with data, after Lithuania.", lead)
        lead, _ = pf.hicp_sentences(self.rows(fuels=-2.0, diesel=1.0, petrol=1.0))
        self.assertIn("2.0% less in November 2026 than a year earlier, the largest fall of", lead)

    def test_flash_months_are_left_out(self):
        doc = {"id": ["geo", "time"], "size": [1, 2], "value": {"0": 1.0, "1": 2.0}, "status": {"1": "e"},
               "dimension": {"geo": {"category": {"index": {"BG": 0}}},
                             "time": {"category": {"index": {"2026-11": 0, "2026-12": 1}}}}}
        self.assertEqual([r["period"] for r in et.rows_for(SERIES[0], doc)], ["2026-11"])


if __name__ == "__main__":
    unittest.main()
