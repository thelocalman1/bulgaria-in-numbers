"""Tests for the unemployment and minimum wage pipelines. All values here are
SYNTHETIC and only exercise the code; none of it is published."""
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import eurostat as es  # noqa: E402
import fetch_unemployment as fu  # noqa: E402
import fetch_minimum_wage as fm  # noqa: E402
import text_minwage as tm  # noqa: E402
import text_unemployment as tu  # noqa: E402


def jsonstat(dims: dict, values: dict) -> dict:
    """dims: {name: [codes]} in order; values: {tuple_of_codes: value}."""
    ids, sizes = list(dims), [len(v) for v in dims.values()]
    out = {}
    for key, v in values.items():
        flat = 0
        for d, code in zip(ids, key):
            flat = flat * len(dims[d]) + dims[d].index(code)
        out[str(flat)] = v
    return {"id": ids, "size": sizes, "value": out, "status": {},
            "dimension": {d: {"category": {"index": {c: i for i, c in enumerate(cs)}}} for d, cs in dims.items()}}


MONTHS = [f"2026-{m:02d}" for m in range(1, 11)]


def unemp_doc(bg_last=3.4):
    geos = ["EU27_2020", "EA20", "EA21", "BG", "CZ", "US"]
    dims = {"freq": ["M"], "age": ["TOTAL", "Y_LT25"], "geo": geos, "time": MONTHS}
    vals = {}
    for g in geos:
        for a in ("TOTAL", "Y_LT25"):
            for i, t in enumerate(MONTHS):
                v = 3.0 + (3 if g.startswith("E") else 0) + (8 if a == "Y_LT25" else 0)
                if g == "BG" and a == "TOTAL" and t == MONTHS[-1]:
                    v = bg_last
                vals[("M", a, g, t)] = v
    return jsonstat(dims, vals)


class Unemployment(unittest.TestCase):
    def test_select_and_rename_ea(self):
        data, ea = fu.select(es.rows(unemp_doc()))
        self.assertEqual(ea, "EA21")
        geos = {r["geo"] for r in data}
        self.assertIn("EA", geos)
        self.assertNotIn("EA20", geos)
        self.assertNotIn("US", geos)

    def test_validate_ok_and_jump(self):
        data, _ = fu.select(es.rows(unemp_doc()))
        fu.validate(data, [], date(2026, 12, 12))
        old = [r for r in data if r["period"] != MONTHS[-1]]
        jumped, _ = fu.select(es.rows(unemp_doc(bg_last=6.0)))
        with self.assertRaises(fu.ValidationError):
            fu.validate(jumped, old, date(2026, 12, 12))

    def test_stale(self):
        data, _ = fu.select(es.rows(unemp_doc()))
        with self.assertRaises(fu.ValidationError):
            fu.validate(data, [], date(2027, 6, 1))

    def test_rank_phrase(self):
        self.assertIn("second lowest of the 26", tu.rank_phrase(1, 26))
        self.assertIn("the lowest of the 5", tu.rank_phrase(0, 5))
        self.assertIn("the highest of the 5", tu.rank_phrase(4, 5))


DECREES = [{"effective_from": "2026-01-01", "monthly_eur": 600.4, "hourly_eur": 3.6,
            "act": "Decree A", "gazette": "SG 1", "source_url": "https://x", "source_name": "X"},
           {"effective_from": "2027-01-01", "monthly_eur": 650.0, "hourly_eur": 3.9,
            "act": "Decree B", "gazette": "SG 2", "source_url": "https://x", "source_name": "X"}]


def mw_rows(bg_2026=600.0):
    rows = []
    for g in ["BG", "RO", "EL", "PL", "HR", "CZ", "SK", "HU", "LV", "EE", "LT", "SI", "ES", "PT", "MT", "CY"]:
        for c in ("EUR", "PPS"):
            for p, v in (("2025-S1", 550.0), ("2025-S2", 550.0), ("2026-S1", 600.0), ("2026-S2", 600.0)):
                val = (bg_2026 if g == "BG" and p.startswith("2026") else v) * (1.5 if g != "BG" else 1)
                rows.append({"geo": g, "currency": c, "period": p, "value": val, "status": ""})
    return rows


class MinimumWage(unittest.TestCase):
    def test_decree_matches(self):
        notes = fm.validate(mw_rows(), [], DECREES, date(2026, 12, 12))
        self.assertTrue(any("matches Eurostat" in n for n in notes))
        self.assertTrue(any("not in Eurostat yet" in n for n in notes))

    def test_decree_mismatch_stops(self):
        with self.assertRaises(fm.ValidationError):
            fm.validate(mw_rows(bg_2026=640.0), [], DECREES, date(2026, 12, 12))

    def test_half_of(self):
        self.assertEqual(fm.half_of(date(2027, 1, 1)), "2027-S1")
        self.assertEqual(fm.half_of(date(2026, 7, 1)), "2026-S2")

    def test_eur_format(self):
        self.assertEqual(tm.eur(620.2), "€620.20")
        self.assertEqual(tm.eur(660.0), "€660")
        self.assertEqual(tm.eur(3.9, True), "€3.90")

    def test_real_decree_file_loads(self):
        d = fm.load_decrees()
        self.assertTrue(all(r["source_url"].startswith("https://") for r in d))


if __name__ == "__main__":
    unittest.main()
