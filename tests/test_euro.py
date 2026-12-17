"""Tests for the prices since the euro pipeline. All index values here are SYNTHETIC and only
exercise the code; none of it is published."""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
import eurostat as es  # noqa: E402
import fetch_euro_prices as fe  # noqa: E402
import text_euro as te  # noqa: E402
from test_unemp_minwage import jsonstat  # noqa: E402

PERIODS = [te.add_months("2022-01", i) for i in range(59)]  # 2022-01 .. 2026-11
CATS = ["TOTAL", "CP01", "CP04", "CP11", "CP111"]
LABELS = {"TOTAL": "All-items HICP", "CP01": "Food and non-alcoholic beverages",
          "CP04": "Housing, water, electricity, gas and other fuels",
          "CP11": "Restaurants and accommodation services", "CP111": "Food and beverage serving services"}


def doc(last_bg=None, flash=True):
    dims = {"freq": ["M"], "unit": ["I25"], "coicop18": CATS, "geo": ["BG", "EA", "HR", "DE"], "time": PERIODS}
    vals = {}
    for g_i, g in enumerate(dims["geo"]):
        for c_i, c in enumerate(CATS):
            for t_i, t in enumerate(PERIODS):
                if c != "TOTAL" and t == PERIODS[-1]:
                    continue  # flash month: all items only
                v = round(90 + t_i * (0.2 + 0.05 * c_i + 0.03 * g_i), 2)
                if g == "BG" and c == "TOTAL" and t == PERIODS[-1] and last_bg is not None:
                    v = last_bg
                vals[("M", "I25", c, g, t)] = v
    d = jsonstat(dims, vals)
    d["dimension"]["coicop18"]["category"]["label"] = LABELS
    if flash:
        last = len(PERIODS) - 1
        # BG TOTAL flash status on the last month
        flat = (((0 * 1 + 0) * len(CATS) + 0) * 4 + 0) * len(PERIODS) + last
        d["status"] = {str(flat): "e"}
    d["label"] = "SYNTHETIC"
    return d


def unit_doc():
    d = jsonstat({"freq": ["M"], "unit": ["RCH_A", "I15", "I25", "RCH_M"], "coicop18": ["TOTAL"],
                  "geo": ["BG"], "time": ["2026-11"]}, {("M", "I25", "TOTAL", "BG", "2026-11"): 103.0})
    d["dimension"]["unit"]["category"]["label"] = {
        "RCH_A": "Annual rate of change", "I15": "Index, 2015=100", "I25": "Index, 2025=100",
        "RCH_M": "Monthly rate of change"}
    return d


class Fetch(unittest.TestCase):
    def test_index_unit_prefers_newest(self):
        self.assertEqual(fe.index_unit(unit_doc())[0], "I25")

    def test_select_keeps_divisions_only(self):
        data = fe.select(es.rows(doc()))
        self.assertEqual({r["geo"] for r in data}, {"BG", "EA", "HR"})
        self.assertEqual({r["coicop"] for r in data}, {"TOTAL", "CP01", "CP04", "CP11"})

    def test_select_drops_flash(self):
        data = fe.select(es.rows(doc()))
        bg = [r["period"] for r in data if r["geo"] == "BG" and r["coicop"] == "TOTAL"]
        self.assertEqual(bg[-1], PERIODS[-2])  # the flash month is not stored
        self.assertNotIn("e", {r["status"] for r in data})

    def test_validate_ok_jump_and_revision(self):
        data = fe.select(es.rows(doc(flash=False)))
        fe.validate(data, [], date(2026, 12, 12))
        old = [r for r in data if r["period"] != PERIODS[-1]]
        with self.assertRaises(fe.ValidationError):
            fe.validate(fe.select(es.rows(doc(last_bg=130.0, flash=False))), old, date(2026, 12, 12))
        revised = [dict(r, value=r["value"] * 1.05) if r["geo"] == "BG" and r["period"] == "2026-03" else r
                   for r in old]
        with self.assertRaises(fe.ValidationError):
            fe.validate(data, revised, date(2026, 12, 12))

    def test_stale_and_missing_base(self):
        data = fe.select(es.rows(doc()))
        with self.assertRaises(fe.ValidationError):
            fe.validate(data, [], date(2027, 6, 1))
        with self.assertRaises(fe.ValidationError):
            fe.validate([r for r in data if r["period"] != "2025-12"], [], date(2026, 12, 12))


class Page(unittest.TestCase):
    def setUp(self):
        import page_euro
        self.pe = page_euro
        self.tmp = Path(tempfile.mkdtemp())
        self._csv, self._meta, self._dir = fe.CSV_PATH, fe.META_PATH, page_euro.DATA_DIR
        fe.CSV_PATH, fe.META_PATH = self.tmp / "hicp_index.csv", self.tmp / "meta.json"
        page_euro.DATA_DIR = self.tmp
        fe.run(unit_doc(), doc(flash=False), ("I25", "Index, 2025=100"), "https://example.invalid/q",
               datetime(2026, 12, 12, tzinfo=timezone.utc))

    def tearDown(self):
        fe.CSV_PATH, fe.META_PATH, self.pe.DATA_DIR = self._csv, self._meta, self._dir
        shutil.rmtree(self.tmp)

    def test_compute(self):
        idx, meta, _ = self.pe.load()
        c = self.pe.compute(idx, meta)
        self.assertEqual((c["bg_base"], c["cur"], c["n"]), ("2025-12", "2026-11", 11))
        self.assertFalse(c["flash"])
        self.assertEqual(c["cat_cur"], "2026-10")
        self.assertEqual(c["hr_cur"], "2023-11")
        bg = idx[("BG", "TOTAL")]
        self.assertAlmostEqual(c["total"], 100 * (bg["2026-11"]["value"] / bg["2025-12"]["value"] - 1))
        self.assertEqual(json.loads((self.tmp / "meta.json").read_text())["unit"], "I25")

    def test_build(self):
        html, summary = self.pe.build(lambda t, d, p, b: f"<title>{t}</title>{b}", lambda iso: iso)
        self.assertIn("Prices since the euro", html)
        self.assertIn("Croatia, 2023", html)
        self.assertIn("Restaurants and hotels", html)
        self.assertNotIn("—", html)
        self.assertTrue(summary["paras"][0].startswith("Consumer prices in Bulgaria were"))

    def test_chart_axis(self):
        idx, meta, _ = self.pe.load()
        s = self.pe.chart_series(idx, self.pe.compute(idx, meta))
        self.assertEqual(s[0]["points"][0], {"period": "00", "value": 0.0, "status": ""})
        self.assertEqual(len(s[2]["points"]), 12)  # Croatia runs as many months as Bulgaria


class Text(unittest.TestCase):
    def test_label_guard(self):
        self.assertEqual(te.label("CP11", "Restaurants and accommodation services"), "Restaurants and hotels")
        self.assertEqual(te.label("CP11", "Something renumbered"), "Something renumbered")

    def test_sentences(self):
        self.assertEqual(te.signed(2.345), "+2.3%")
        self.assertEqual(te.signed(-0.04), "0.0%")
        self.assertIn("€102.50", te.cost_sentence(2.5, "2025-12", "2026-11"))
        self.assertIn("fell 0.5%", te.euro_area_sentence(-0.5))
        s = te.study_sentence({"publisher": "European Central Bank's blog", "published": "2026-04-09",
                               "month": "2026-01", "low_pp": "0.3", "high_pp": "0.4"})
        self.assertIn("in April 2026", s)
        self.assertIn("in January 2026", s)
        self.assertEqual(te.add_months("2025-12", 1), "2026-01")
        self.assertEqual(te.months_between("2022-12", "2023-11"), 11)


if __name__ == "__main__":
    unittest.main()
