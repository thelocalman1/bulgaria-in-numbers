"""EU country inflation fetch (scripts/fetch_inflation_eu.py): parsing and validation."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_inflation_eu as f  # noqa: E402
from eurostat import EU_MEMBERS  # noqa: E402


def data(month="2026-11", n=27, bg=6.0):
    return [{"geo": g, "period": month, "value": bg if g == "BG" else 2.0, "status": ""}
            for g in EU_MEMBERS[:n]] + ([] if "BG" in EU_MEMBERS[:n] else
                                        [{"geo": "BG", "period": month, "value": bg, "status": ""}])


class TestInflationEU(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(f.validate(data(), [], date(2026, 12, 17)), [])

    def test_ranking_month_needs_most_countries(self):
        d = data("2026-10") + data("2026-11", n=5)
        self.assertEqual(f.ranking_month(d), "2026-10")

    def test_rejects_outliers_stale_and_revisions(self):
        with self.assertRaises(f.ValidationError):
            f.validate(data(bg=99.0), [], date(2026, 12, 17))
        with self.assertRaises(f.ValidationError):
            f.validate(data("2026-01"), [], date(2026, 12, 17))
        old = [{"geo": "BG", "period": "2026-11", "value": 4.0, "status": ""}]
        with self.assertRaises(f.ValidationError):
            f.validate(data(), old, date(2026, 12, 17))


if __name__ == "__main__":
    unittest.main()
