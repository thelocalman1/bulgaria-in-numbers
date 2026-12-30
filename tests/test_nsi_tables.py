"""Reading NSI's small workbooks, and the wording built from them. The values are SYNTHETIC."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import energy_output as eo  # noqa: E402
import fetch_nsi_tables as fn  # noqa: E402
import investment_position as ip  # noqa: E402
import page_climate as pc  # noqa: E402
import page_producer_prices as pp  # noqa: E402
import trips  # noqa: E402
import watch_releases as wr  # noqa: E402

MONTHS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "Х", "XI", "XII"]   # one Cyrillic Х


def s(*pairs):
    return [{"period": p, "value": v, "status": ""} for p, v in pairs]


class Reading(unittest.TestCase):
    def test_months_and_years(self):
        rows = [["Lignite", 2025.0] + [None] * 11 + ["2026 2"] + [None] * 11,
                [None] + MONTHS + ["VIII2" if m == "VIII" else m for m in MONTHS],
                ["Production", "-", "x", "..", 4] + [None] * 7 + [12, 13]]
        t = fn.tables(rows)[0]
        self.assertEqual(t["block"], "Lignite")
        got = list(fn.cells(t, t["rows"][0]))
        self.assertEqual(got, [("2025-01", 0.0, ""), ("2025-04", 4.0, ""), ("2025-12", 12.0, ""), ("2026-01", 13.0, "p")])

    def test_quarters(self):
        rows = [["Economic Activities", "Code", "Quarters ", None, None, None],
                [None, None, 2025.0, None, None, None, 2026.0, None, None, None],
                [None, None, " І", "ІІ", "ІІІ", "IV", " І", "ІІ", "ІІІ", "IV"],
                ["All", "HTNXK", 100, 101, 102, 103, 104, 105]]
        got = fn.service_prices({"Services_2.1.2_en.xlsx": {"x": rows}})
        self.assertEqual(got["all"][-1][:2], ("2026-Q2", 105.0))

    def test_old_periods_are_kept_but_none_may_vanish(self):
        now = datetime(2026, 12, 30, tzinfo=timezone.utc)
        got = {k: [("2026-11", 5.0, ""), ("2026-12", 6.0, "")] for k in fn.GROUPS["nsi-climate"]["need"]}
        old = [{"series": "total", "geo": "BG", "period": "2023-01", "value": 1.0, "status": ""}]
        self.assertIn("2023-01", [r["period"] for r in fn.check("nsi-climate", got, old, now)])
        got["total"] = got["total"][:1] + [("2026-12", 6.0, "")]
        with self.assertRaises(fn.ValidationError):
            fn.check("nsi-climate", {**got, "retail": []}, old, now)
        with self.assertRaises(fn.ValidationError):
            fn.check("nsi-climate", {**got, "industry": [("2026-12", 6.0, "")]},
                     [{**old[0], "series": "industry", "period": "2026-11"}], now)


class Words(unittest.TestCase):
    def test_climate(self):
        by = {("total", "BG"): s(("2025-12", 20.0), ("2026-11", 12.9), ("2026-12", 11.6))}
        for k, v in (("industry", 13.9), ("construction", 7.6), ("retail", 23.0), ("services", -0.3)):
            by[(k, "BG")] = s(("2026-12", v))
        lead, rest = pc.sentences(by)
        self.assertEqual(lead, "Bulgaria's business climate indicator stood at 11.6% in December 2026, down from 12.9% in November 2026.")
        self.assertIn("those in services the least (\u22120.3%).", rest[-1])

    def test_producer_prices(self):
        nsi = {pp.TOTAL: s(("2025-11", 100.0), ("2026-10", 110.0), ("2026-11", 121.0))}
        lead, rest = pp.sentences(nsi)
        self.assertIn("charged 21.0% more for what they produce than a year earlier", lead)
        self.assertEqual(rest[0], "In a single month, prices rose 10.0%.")

    def test_trips(self):
        by = {("out", "BG"): s(("2025-01", 100000), ("2026-01", 90000)), ("out:Greece", "BG"): s(("2026-01", 50000)),
              ("out:Romania", "BG"): s(("2026-01", 30000)), ("out:United Kingdom", "BG"): s(("2026-01", 5000))}
        self.assertEqual(trips.sentence(by, "out"),
                         "People living in Bulgaria made 90,000 trips abroad in January 2026, 10.0% fewer than a year earlier. "
                         "They went most often to Greece (50,000), Romania (30,000) and the United Kingdom (5,000).")

    def test_energy_and_position(self):
        by = {("power_gross", "BG"): s(("2025-10", 4000), ("2026-10", 3000)), ("power_export", "BG"): s(("2026-10", 900)),
              ("power_import", "BG"): s(("2026-10", 600))}
        self.assertIn("25.0% less than a year earlier. It exported 900 and imported 600, so it was a net exporter of 300", eo.text(by))
        by = {(ip.KEY, "BG"): s(("2010-Q1", -90.0), ("2026-Q2", -7.7)), ("net", "BG"): s(("2026-Q2", -9500.0)),
              ("direct", "BG"): s(("2026-Q2", -54000.0))}
        t = ip.text(by)
        self.assertIn("The gap was €9.5 billion, or 7.7% of GDP. It was widest in the first quarter of 2010, at 90.0% of GDP.", t)
        self.assertIn("Bulgaria owns €44.5 billion more than it owes", t)


class Watch(unittest.TestCase):
    def test_pages(self):
        def pages(title):
            return {p for w, p in wr.NSI_PAGES if w in title.lower()}
        self.assertEqual(pages("Producer prices in services - Third quarter of 2026"), {"/producer-prices/"})
        self.assertEqual(pages("Business survey in industry, construction, retail trade and service sector"), {"/business-climate/"})
        self.assertEqual(pages("Trips of Bulgarian residents abroad and arrivals of visitors from abroad to Bulgaria"), {"/tourism/"})


if __name__ == "__main__":
    unittest.main()
