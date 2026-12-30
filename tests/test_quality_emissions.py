"""Wording and parsing for quality of life, emissions, trip spending and crime so far. The values are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import core_inflation as ci  # noqa: E402
import fetch_nsi_tables as fn  # noqa: E402
import jobless  # noqa: E402
import page_crime as cr  # noqa: E402
import page_emissions as em  # noqa: E402
import page_quality as q  # noqa: E402
import trip_spending as ts  # noqa: E402

EU = "EU27_2020"


def s(*pairs):
    return [{"period": p, "value": v, "status": st[0] if st else ""} for p, v, *st in pairs]


class Spending(unittest.TestCase):
    def rows(self, abroad=(4, 5, 6, 7, 8)):
        head = [["Expenditure groups", 2025.0, None, None, None, 2026.0], [None, "Q1", "Q2", "Q3", "Q4", "Q1"]]
        block = lambda n, v: [[n, *v]] + [[k, 1, 1, 1, 1, 1] for k in ("Food", "Accommodation", "Transport", "Others")]  # noqa: E731
        return head + block("Total", (14, 15, 16, 17, 18)) + block("In the country", (10,) * 5) + block("Abroad", abroad)

    def test_blocks(self):
        got = fn.trip_spending({"TUR_3.1.1_HSS_EUR_en.xlsx": {"Total": self.rows()}})
        self.assertEqual(got["total"][-1], ("2026-Q1", 18.0, "p"))
        self.assertEqual(got["abroad"][0], ("2025-Q1", 4.0, ""))
        self.assertEqual(len(got["home_food"]), 5)

    def test_sum_is_checked(self):
        with self.assertRaises(fn.ValidationError):
            fn.trip_spending({"TUR_3.1.1_HSS_EUR_en.xlsx": {"Total": self.rows((900, 5, 6, 7, 8))}})

    def test_words(self):
        by = {("total", "BG"): s(("2025-Q1", 100000), ("2025-Q2", 100000), ("2026-Q1", 100000), ("2026-Q2", 120000)),
              ("home", "BG"): s(("2026-Q2", 70000)), ("abroad", "BG"): s(("2026-Q2", 50000))}
        for k, v in (("food", 60000), ("accommodation", 30000), ("transport", 20000), ("others", 10000)):
            by[(k, "BG")] = s(("2026-Q2", v))
        t = ts.sentence(by)
        self.assertIn("€120 million on tourist trips in the second quarter of 2026, 20.0% more than a year earlier", t)
        self.assertIn("first half of 2026, spending came to €220 million, 10.0% more", t)


class Words(unittest.TestCase):
    def test_quality(self):
        by = {("life", "BG"): s(("2013", 4.8), ("2025", 6.3)), ("life", EU): s(("2013", 7.0), ("2025", 7.2)),
              ("life_low", "BG"): s(("2025", 36.1)), ("life_low", EU): s(("2025", 15.8))}
        lead, rest = q.sentences(by)
        self.assertEqual(lead, "People in Bulgaria rated their satisfaction with life at 6.3 out of 10 in 2025, against an EU average of 7.2.")
        self.assertIn("risen from 4.8 in 2013, when the EU average was 7.0", " ".join(rest))

    def test_trust_is_not_compared_across_a_break(self):
        by = {("trust", "BG"): s(("2013", 4.2), ("2018", 4.5, "b"), ("2025", 5.4)), ("trust", EU): s(("2025", 5.8))}
        self.assertIn("In 2018 the average was 4.5.", q.trust_text(by))

    def test_emissions(self):
        by = {("total", "BG"): s(("1990", 100.0), ("2023", 50.0), ("2024", 40.0)), ("total", EU): s(("1990", 200.0), ("2024", 100.0))}
        lead, rest = em.sentences(by)
        self.assertEqual(lead, "Bulgaria released 40.0 million metric tons of greenhouse gases in 2024, 60.0% less than in 1990.")
        self.assertIn("20.0% less than the year before", " ".join(rest))

    def test_core_inflation(self):
        by = {("core", "BG"): s(("2025-11", 4.0), ("2026-11", 4.8)), ("core", "EA"): s(("2026-11", 2.4)), ("core", "RO"): s(("2026-11", 7.1))}
        self.assertEqual(ci.sentence(by, s(("2026-11", 6.0))),
                         "Without energy, food, alcohol and tobacco, prices in Bulgaria were 4.8% higher in November 2026 than a year "
                         "earlier. Inflation for all goods and services was 6.0%. In the euro area, core inflation was 2.4%. "
                         "Bulgaria's rate was the second highest of the 2 EU countries with data, after Romania. "
                         "A year earlier, in November 2025, Bulgaria's rate was 4.0%.")

    def test_jobless(self):
        self.assertIn("lowest since at least 2009", jobless.long_text({("long_term", "BG"): s(("2009", 3.5), ("2025", 1.5))}))

    def test_crime_so_far_needs_every_month(self):
        m = [{"period": f"{y}-{n:02d}", "registered": 10, "drug_crimes": "" if (y, n) == (2024, 1) else 2}
             for y in (2024, 2025) for n in (1, 2)]
        self.assertEqual(cr.so_far(m, "registered"), {"2024": 20.0, "2025": 20.0})
        self.assertEqual(cr.so_far(m, "drug_crimes"), {"2025": 4.0})


if __name__ == "__main__":
    unittest.main()
