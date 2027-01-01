"""Wording for the natural gas prices and housing conditions pages. The values are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import page_gas as g  # noqa: E402
import page_housing as h  # noqa: E402
import watch_releases as wr  # noqa: E402

EU = "EU27_2020"


def s(*pairs):
    return [{"period": p, "value": v, "status": st[0] if st else ""} for p, v, *st in pairs]


class Gas(unittest.TestCase):
    by = {("home", "BG"): s(("2020-S2", 3.0), ("2021-S2", 7.0), ("2022-S2", 12.0), ("2025-S1", 8.0), ("2026-S1", 6.0)),
          ("home", EU): s(("2026-S1", 11.0))}

    def test_lead(self):
        lead, rest = g.sentences(self.by)
        self.assertEqual(lead, "Homes in Bulgaria paid 6.0 cents per kilowatt-hour of natural gas in the first half of 2026, "
                               "with all taxes included.")
        self.assertIn("cost 25% less than a year earlier", " ".join(rest))
        self.assertIn("10,000 kilowatt-hours a year pays about €600.", rest[-1])

    def test_rounding(self):
        self.assertEqual((g.short(100 * 0.0765), g.short(100 * 0.0654)), ("7.7c", "6.5c"))

    def test_history_runs_forward(self):
        t = g.history_text(self.by)
        years = [t.index(x) for x in ("second half of 2020", "second half of 2022", "first half of 2026")]
        self.assertEqual(years, sorted(years))
        self.assertIn("100% higher than before the rise", t)

    def test_history_is_left_out_at_a_peak(self):
        self.assertEqual(g.history_text({("home", "BG"): s(("2020-S2", 3.0), ("2022-S2", 12.0))}), "")

    def test_parts_need_all_three(self):
        by = {(k, c): s(("2025", v)) for c in ("BG", EU) for k, v in zip(g.PARTS, (5.0, 3.0, 2.0))}
        self.assertEqual([round(r[2]) for r in g.parts(by)[0]], [50, 30, 20])
        del by[("part_taxes", EU)]
        self.assertEqual(g.parts(by)[0], [])


class Housing(unittest.TestCase):
    def test_lead(self):
        by = {("crowded", "BG"): s(("2006", 48.0), ("2025", 32.0)), ("crowded", EU): s(("2025", 17.0)),
              ("owner", "BG"): s(("2025", 86.0)), ("owner", EU): s(("2025", 68.0))}
        lead, rest = h.sentences(by)
        self.assertEqual(lead, "In 2025, 32.0% of people in Bulgaria lived in an overcrowded home, against 17.0% in the EU.")
        self.assertIn("fallen from 48.0% in 2006", " ".join(rest))

    def test_break_is_named(self):
        self.assertIn("in 2016,", h.break_note({("crowded", "BG"): s(("2015", 1), ("2016", 2, "b"))}, "crowded"))
        self.assertEqual(h.break_note({("crowded", "BG"): s(("2015", 1))}, "crowded"), "")

    def test_releases_point_to_the_right_page(self):
        self.assertEqual(wr.fits(["nrg_pc_202"]), ["/natural-gas-prices/"])
        self.assertEqual(wr.fits(["nrg_pc_204"]), ["/electricity-prices/"])
        self.assertEqual(wr.fits(["ilc_lvho05a"]), ["/housing-conditions/"])
        self.assertEqual(wr.fits(["ilc_li02"]), ["/poverty-and-inequality/"])


if __name__ == "__main__":
    unittest.main()
