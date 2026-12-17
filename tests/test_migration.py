"""Parsers and checks for the migration fetcher and page sentences."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_migration as fm  # noqa: E402
import page_migration as pm  # noqa: E402

HEAD = ["Immigrants in the country", "Emigrants from the country", "Migration increase"]


def age_sheet():
    return [[], ["INTERNATIONAL MIGRATION* BY AGE AND SEX"], [],
            ["Sex", 2024.0, None, None, 2025.0, None, None],
            ["Age"] + HEAD + HEAD,
            ["Total", 52189.0, 13002.0, 39187.0, 44640.0, 9555.0, 35085.0],
            ["0 - 4", 2933.0, 277.0, 2656.0, 2511.0, 123.0, 2388.0],
            ["80 +", 300.0, 500.0, -200.0, 307.0, 526.0, -219.0],
            ["Male", 27000.0, 7000.0, 20000.0, 23459.0, 4975.0, 18484.0],
            ["Female", 25189.0, 6002.0, 19187.0, 21181.0, 4580.0, 16601.0],
            ["*Data on international migration include persons who have declared ..."]]


def cit_book():
    return {"2025": [[], ["INTERNATIONAL MIGRATION IN 2025"], [], ["Age", "Immigrants"], [],
                     [], ["Total", 44640.0, 17369.0, 27271.0, 6772.0, 20499.0,
                          9555.0, 4532.0, 5023.0, 949.0, 4074.0]]}


class Migration(unittest.TestCase):
    def test_parse(self):
        totals, ages = fm.parse_by_age(age_sheet())
        t = [r for r in totals if r["sex"] == "total"]
        self.assertEqual([r["year"] for r in t], [2024, 2025])
        self.assertEqual(t[-1]["net"], 35085.0)
        self.assertEqual({a["age"] for a in ages if a["year"] == 2025}, {"0-4", "80+"})
        cit = fm.parse_citizenship(cit_book())
        self.assertEqual(cit[0]["bulgarian"], 17369.0)
        self.assertEqual(fm.validate(totals, cit, [], date(2026, 12, 17)), [])

    def test_validate_rejects_mismatch(self):
        totals, _ = fm.parse_by_age(age_sheet())
        cit = fm.parse_citizenship(cit_book())
        cit[0]["total"] = 40000.0
        with self.assertRaises(fm.ValidationError):
            fm.validate(totals, cit, [], date(2026, 12, 17))

    def test_positive_since(self):
        s = [{"year": y, "net": n} for y, n in [(2018, -5), (2019, -2), (2020, 3), (2021, 4)]]
        self.assertEqual(pm.positive_since(s), 2020)
        self.assertIsNone(pm.positive_since(s[:2]))


if __name__ == "__main__":
    unittest.main()
