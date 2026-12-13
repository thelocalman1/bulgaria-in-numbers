"""Tests for the population and GDP per person pipelines. All values here are
SYNTHETIC and only exercise the code; none of it is published."""
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
import eurostat as es  # noqa: E402
import fetch_population as fp  # noqa: E402
import fetch_gdp as fg  # noqa: E402
import text_population as tp  # noqa: E402
import text_gdp as tg  # noqa: E402
import page_population  # noqa: E402
from test_unemp_minwage import jsonstat  # noqa: E402

YEARS = [str(y) for y in range(2014, 2027)]


def pop_doc(last_jan=6_400_000):
    geos = ["EU27_2020", "BG", "LV", "US"]
    dims = {"freq": ["A"], "indic_de": fp.INDICATORS, "geo": geos, "time": YEARS}
    vals = {}
    for g in geos:
        for i, t in enumerate(YEARS):
            base = {"BG": 7_000_000, "LV": 2_000_000}.get(g, 400_000_000)
            jan = base - i * 50_000
            if g == "BG" and t == YEARS[-1]:
                jan = last_jan
            vals[("A", "JAN", g, t)] = jan
            if t != YEARS[-1]:
                vals.update({("A", "LBIRTH", g, t): 60_000, ("A", "DEATH", g, t): 100_000,
                             ("A", "NATGROW", g, t): -40_000, ("A", "CNMIGRAT", g, t): -10_000,
                             ("A", "NATGROWRT", g, t): -6.0, ("A", "CNMIGRATRT", g, t): -1.5})
    return jsonstat(dims, vals)


class Population(unittest.TestCase):
    def test_select_drops_non_eu(self):
        data = fp.select(es.rows(pop_doc()))
        self.assertEqual({r["geo"] for r in data}, {"EU27_2020", "BG", "LV"})

    def test_validate_ok_and_jump(self):
        data = fp.select(es.rows(pop_doc()))
        fp.validate(data, [], date(2026, 12, 12))
        old = [r for r in data if r["period"] != YEARS[-1]]
        jumped = fp.select(es.rows(pop_doc(last_jan=5_000_000)))
        with self.assertRaises(fp.ValidationError):
            fp.validate(jumped, old, date(2026, 12, 12))

    def test_stale(self):
        data = fp.select(es.rows(pop_doc()))
        with self.assertRaises(fp.ValidationError):
            fp.validate(data, [], date(2030, 1, 1))

    def test_sentences(self):
        s = tp.headline_sentence({"period": "2026", "value": 6_423_207}, {"period": "2025", "value": 6_437_360})
        self.assertIn("14,153 fewer", s)
        self.assertNotIn("—", s)
        b = tp.balance_sentence({"period": "2025", "value": 50_000}, {"period": "2025", "value": 99_000},
                                {"period": "2025", "value": -49_000}, {"period": "2025", "value": 35_000})
        self.assertIn("deaths outnumbered births by 49,000", b)
        self.assertIn("made up for part", b)

    def test_rank_and_heading(self):
        r = [{"geo": "LV", "change": -9.0}, {"geo": "BG", "change": -7.0}, {"geo": "DE", "change": 2.0}]
        self.assertIn("second largest fall", tp.rank_sentence(r, 10, es.COUNTRY))
        births = [{"period": p, "value": 60} for p in ("2020", "2021", "2022")]
        deaths = [{"period": "2020", "value": 50}, {"period": "2021", "value": 70}, {"period": "2022", "value": 80}]
        self.assertEqual(page_population.first_gap_year(births, deaths), "2021")


def index_doc(bg_last=68.0):
    geos = ["EU27_2020", "BG", "EL", "LU"]
    years = [str(y) for y in range(2015, 2026)]
    dims = {"freq": ["A"], "indic_ppp": ["VI_PPS_EU27_2020_HAB"], "ppp_cat18": ["GDP", "A01"],
            "geo": geos, "time": years}
    vals = {}
    for g in geos:
        for c in ("GDP", "A01"):
            for i, t in enumerate(years):
                v = {"EU27_2020": 100.0, "BG": 50.0 + i, "EL": 68.0, "LU": 240.0}[g]
                if g == "BG" and c == "GDP" and t == years[-1]:
                    v = bg_last
                vals[("A", "VI_PPS_EU27_2020_HAB", c, g, t)] = v
    doc = jsonstat(dims, vals)
    doc["dimension"]["ppp_cat18"]["category"]["label"] = {
        "GDP": "Gross domestic product", "A01": "Actual individual consumption"}
    return doc


def money_doc():
    dims = {"freq": ["A"], "unit": ["CP_EUR_HAB", "CP_PPS_EU27_2020_HAB"], "na_item": ["B1GQ"],
            "geo": ["BG", "EU27_2020"], "time": ["2024", "2025"]}
    vals = {("A", u, "B1GQ", g, t): (18000.0 if g == "BG" else 40000.0)
            for u in dims["unit"] for g in dims["geo"] for t in dims["time"]}
    return jsonstat(dims, vals)


class Gdp(unittest.TestCase):
    def test_categories_by_label(self):
        dim, codes = fg.category_codes(index_doc())
        self.assertEqual(dim, "ppp_cat18")
        self.assertEqual(codes, {"GDP": "GDP", "A01": "A01"})

    def test_validate(self):
        doc = index_doc()
        dim, codes = fg.category_codes(doc)
        idx = fg.select_index(es.rows(doc), dim, codes)
        money = fg.select_money(es.rows(money_doc()))
        fg.validate(idx, money, [], date(2026, 12, 12))
        old = [r for r in idx if r["period"] != "2025"]
        jumped = fg.select_index(es.rows(index_doc(bg_last=90.0)), dim, codes)
        with self.assertRaises(fg.ValidationError):
            fg.validate(jumped, money, old, date(2026, 12, 12))

    def test_rank_tie(self):
        r = [{"geo": "BG", "value": 68.0}, {"geo": "EL", "value": 68.0}, {"geo": "LU", "value": 240.0}]
        self.assertEqual(tg.rank_sentence(r, es.COUNTRY), "That was the lowest of the 3 EU countries, shared with Greece.")
        r = [{"geo": "EL", "value": 60.0}, {"geo": "BG", "value": 68.0}, {"geo": "LU", "value": 240.0}]
        self.assertIn("second lowest", tg.rank_sentence(r, es.COUNTRY))
        self.assertIn("Only Greece", tg.rank_sentence(r, es.COUNTRY))


if __name__ == "__main__":
    unittest.main()
