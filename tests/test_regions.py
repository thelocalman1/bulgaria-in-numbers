"""Checks for the province fetcher and page helpers."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_regions as fr  # noqa: E402
import page_provinces as pp  # noqa: E402


def pop_rows(year="2025", scale=1.0, drop=None):
    rows = [{"geo": g, "period": year, "value": 100_000.0 * scale, "status": ""}
            for g in fr.PROVINCES if g != drop]
    rows.append({"geo": "BG", "period": year, "value": 100_000.0 * scale * len(fr.PROVINCES), "status": ""})
    return rows


def other(year="2025"):
    change = [{"geo": g, "indic_de": "GROWRT", "period": year, "value": -5.0, "status": ""} for g in fr.PROVINCES]
    gdp = [{"geo": g, "unit": "PPS_HAB_EU27_2020", "period": "2024", "value": 40.0, "status": ""}
           for g in fr.PROVINCES]
    lab = [{"geo": g, "indicator": i, "period": "2025", "value": 5.0, "status": ""}
           for g in fr.REGIONS for i in ("unemployment_rate", "employment_rate")]
    return change, gdp, lab


class Validate(unittest.TestCase):
    def test_ok(self):
        fr.validate(pop_rows(), *other(), {}, 2026)

    def test_missing_province(self):
        with self.assertRaises(fr.ValidationError):
            fr.validate(pop_rows(drop="BG411"), *other(), {}, 2026)

    def test_big_revision(self):
        old = {"pop": pop_rows(scale=0.5)}
        with self.assertRaises(fr.ValidationError):
            fr.validate(pop_rows(), *other(), old, 2026)

    def test_stale(self):
        with self.assertRaises(fr.ValidationError):
            fr.validate(pop_rows(), *other(), {}, 2030)


class Breaks(unittest.TestCase):
    def test_break_moves_base(self):
        rows = []
        for y in range(2015, 2026):
            for g in fr.PROVINCES:
                v = 100.0 if g != "BG412" or y >= 2021 else 150.0
                rows.append({"geo": g, "period": str(y), "value": v})
        self.assertEqual(pp.series_breaks(rows, fr.PROVINCES, "2025"), [("2021", ["BG412"])])

    def test_grid_covers_every_province(self):
        self.assertEqual(sorted(pp.GRID), sorted(fr.PROVINCES))
        self.assertEqual(len(set(pp.GRID.values())), len(pp.GRID))


if __name__ == "__main__":
    unittest.main()
