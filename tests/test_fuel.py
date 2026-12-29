"""Tests for the fuel price pipeline. All values here are SYNTHETIC and only exercise
the code; none of it is published."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import fetch_fuel as ff  # noqa: E402
import text_fuel as tf  # noqa: E402

GEOS = ["EU", "EUR", "BG", "GR", "RO", "DE"]
PRODS = ["euro95", "diesel", "heating_oil", "fuel_oil_1", "fuel_oil_2", "LPG"]
FIRST = date(2025, 12, 1)
SERIAL0 = (FIRST - date(1899, 12, 30)).days


def sheet(kind="with_tax", weeks=54, bg_last=None, drop=None):
    header, cols = ["title"], []
    for g in GEOS:
        header.append("CTR")
        if g in ("BG", "RO"):
            header.append(f"{g}_exchange_rate")
        for p in PRODS:
            if (g, p) == drop:
                header.append(f"{g}_price_{kind}_other")
            else:
                header.append(f"{g}_price_{kind}_{p}")
            cols.append((len(header) - 1, g, p))
    rows = [header, [None], ["Date"]]
    for w in reversed(range(weeks)):  # newest first, as in the workbook
        r = [None] * len(header)
        r[0] = float(SERIAL0 + 7 * w)
        for i, g, p in cols:
            base = {"euro95": 1500.0, "diesel": 1700.0, "LPG": 700.0}.get(p)
            if base is None:
                continue
            v = base + (100 if g in ("EU", "EUR", "DE") else 0) + w
            if kind == "wo_tax":
                v *= 0.55
            if g == "BG" and p == "euro95" and w == weeks - 1 and bg_last:
                v = bg_last
            r[i] = v
        rows.append(r)
    rows.append([None, "disclaimer text"])
    return rows


def book(**kw):
    return {ff.SHEET_TAX: sheet("with_tax", **kw), ff.SHEET_NOTAX: sheet("wo_tax")}


TODAY = FIRST + timedelta(days=7 * 53 + 3)


class Fuel(unittest.TestCase):
    def parsed(self, **kw):
        b = book(**kw)
        return ff.select(ff.parse_sheet(b[ff.SHEET_TAX], "with_tax"), ff.parse_sheet(b[ff.SHEET_NOTAX], "wo_tax"))

    def test_parse_units_dates_and_codes(self):
        weekly, snap, latest = self.parsed()
        self.assertEqual(latest, (FIRST + timedelta(days=7 * 53)).isoformat())
        bg = ff.series(weekly, "BG", "petrol")
        self.assertEqual(bg[0]["period"], FIRST.isoformat())
        self.assertAlmostEqual(bg[0]["value"], 1.5)  # 1500 per 1,000 l -> 1.50 per liter
        geos = {r["geo"] for r in weekly}
        self.assertTrue({"EU27_2020", "EA", "EL"} <= geos)
        self.assertNotIn("DE", geos)  # weekly history only for BG, neighbors and averages
        self.assertIn("DE", {r["geo"] for r in snap})
        self.assertNotIn("heating_oil", {r["product"] for r in weekly})
        ff.validate(weekly, snap, [], TODAY)

    def test_layout_change_stops(self):
        b = book(drop=("BG", "diesel"))
        with self.assertRaises(ff.ValidationError):
            ff.parse_sheet(b[ff.SHEET_TAX], "with_tax")

    def test_stale_stops(self):
        weekly, snap, _ = self.parsed()
        with self.assertRaises(ff.ValidationError):
            ff.validate(weekly, snap, [], TODAY + timedelta(days=40))

    def test_jump_in_new_week_stops(self):
        weekly, snap, _ = self.parsed(bg_last=2000.0)
        with self.assertRaises(ff.ValidationError):
            ff.validate(weekly, snap, [], TODAY)

    def test_revision_and_vanished(self):
        weekly, snap, _ = self.parsed()
        old = [dict(r) for r in weekly if r["period"] != weekly[-1]["period"]]
        ff.validate(weekly, snap, old, TODAY)
        bad = [dict(r) for r in old]
        for r in bad:
            if r["geo"] == "BG" and r["product"] == "petrol":
                r["value"] *= 1.2
                break
        with self.assertRaises(ff.ValidationError):
            ff.validate(weekly, snap, bad, TODAY)
        gone = old + [{"geo": "BG", "product": "petrol", "period": "2015-01-05", "value": 1.0}]
        with self.assertRaises(ff.ValidationError):
            ff.validate(weekly, snap, gone, TODAY)

    def test_find_link(self):
        page = '<a href="/document/download/abc_en?filename=Weekly_Oil%20Bulletin_Prices_History_x.xlsx">'
        self.assertEqual(ff.find_history_url(page),
                         "https://energy.ec.europa.eu/document/download/abc_en?filename=Weekly_Oil%20Bulletin_Prices_History_x.xlsx")
        self.assertIsNone(ff.find_history_url("<html></html>"))


class FuelText(unittest.TestCase):
    def test_sentences(self):
        s = [{"period": (FIRST + timedelta(days=7 * i)).isoformat(), "value": 1.5 + i / 1000} for i in range(54)]
        s[-1]["value"] = 1.7
        txt = tf.change_sentence(s, "petrol")
        self.assertIn("up", txt)
        self.assertIn("A year earlier", txt)
        self.assertEqual(tf.rank_phrase(0, 27), "the cheapest of the 27 EU countries that reported a price that week")
        self.assertEqual(tf.rank_phrase(2, 27), "the third cheapest of 27 EU countries")
        self.assertEqual(tf.rank_phrase(25, 27), "the second most expensive of 27 EU countries")
        t = tf.tax_sentence({"value": 1.5, "value_before_tax": "0.75"}, {"value": 2.0, "value_before_tax": "0.8"})
        self.assertIn("50.0%", t)
        self.assertIn("60.0%", t)
        self.assertNotIn("—", txt + t)


if __name__ == "__main__":
    unittest.main()


class RepeatedWeekTest(unittest.TestCase):
    def test_note_only_while_identical(self):
        import page_fuel as pf
        sep, nov = "2026-09-07", "2026-11-30"
        by = {("BG", p): [{"period": w, "value": v} for w in (sep, nov)]
              for p, v in (("petrol", 1.5895), ("diesel", 1.8155), ("lpg", 0.6491))}
        self.assertIn("November 30, 2026", pf.repeat_note(by, "2021-12-01"))
        self.assertEqual(pf.repeat_note(by, "2026-12-07"), "")
        by[("BG", "petrol")][1]["value"] = 1.45
        self.assertEqual(pf.repeat_note(by, "2021-12-01"), "")


class OddWeekTest(unittest.TestCase):
    def test_spike_is_skipped(self):
        import text_fuel as tf
        s = [{"period": p, "value": v} for p, v in
             [("2026-11-16", 1.52), ("2026-11-23", 1.48), ("2026-11-30", 1.59), ("2026-12-07", 1.43)]]
        self.assertEqual(tf.odd_weeks(s, "petrol"), {"2026-11-30"})
        out = tf.change_sentence(s, "petrol")
        self.assertIn("from €1.48 in the bulletin of November 23, 2026, two weeks earlier", out)
        self.assertIn("€1.59 on November 30, 2026, is out of line", out)

    def test_level_shift_is_not_a_spike(self):
        import text_fuel as tf
        s = [{"period": p, "value": v} for p, v in
             [("2026-11-16", 0.65), ("2026-11-23", 0.76), ("2026-11-30", 0.77), ("2026-12-07", 0.78)]]
        self.assertEqual(tf.odd_weeks(s, "lpg"), set())
