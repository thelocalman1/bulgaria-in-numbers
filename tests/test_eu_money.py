"""Reading the Commission's yearly sheets. The values are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_eu_money as f  # noqa: E402
import page_eu_money as p  # noqa: E402

CODES = f.EU_MEMBERS


def sheet(year: int, scale: float = 1.0) -> list[list]:
    new = year >= f.NGEU_FROM
    n = 3 if not new else 2
    head = [None] * (n - 1) + [f"{year} (EUR million)", "Total"] + [g + "*" if g == "LU" else g for g in CODES]

    def row(label, value):
        return [None] * (n - 1) + [label, 9e9] + [value * scale] * len(CODES)
    if not new:
        cohesion = "Cohesion for growth and employment" if year < 2014 else "Economic, social and territorial cohesion"
        natural = "SUSTAINABLE GROWTH: NATURAL RESOURCES" if year >= 2014 else "PRESERVATION AND MANAGEMENT OF NATURAL RESOURCES"
        return [[], [], head, [], row(cohesion, 400), row(natural, 500), row("ADMINISTRATION", 10),
                row("TOTAL EXPENDITURE", 1000), row("TOTAL national contribution", 300),
                row("Traditional own resources (TOR) (75%)", 50), row("TOTAL own resources", 350),
                row("Gross National Income (GNI), EUR million*", 40000)]
    return [[], head, [], row("Economic, Social and territorial cohesion", 400),
            row("Natural Resources and  Environment", 500), row("Other programmes of Natural Resources and Environment", 7),
            row("European Public Administration", 10), row("TOTAL EXPENDITURE", 1000),
            row("Natural Resources and Environment", 99), row("TOTAL NGEU", 200), row("Sugar levies", 1),
            row("Customs duties", 49), row("TOTAL Own resources", 350), row("TOTAL Balances and adjustments", -20),
            row("Gross National Income (GNI), EUR million****", 40000)]


BOOK = {str(y): sheet(y) for y in range(2006, 2026)}


class EuMoney(unittest.TestCase):
    def test_parse(self):
        rows = f.parse(BOOK)
        f.validate(rows, [])
        v = {(r["geo"], r["period"], r["item"]): r["value"] for r in rows}
        self.assertEqual((v[("BG", "2010", "paid")], v[("BG", "2010", "customs")], v[("BG", "2010", "recovery")]), (350, 50, 0))
        self.assertEqual((v[("LU", "2025", "paid")], v[("LU", "2025", "customs")], v[("LU", "2025", "recovery")]), (330, 50, 200))
        self.assertEqual(v[("BG", "2025", "natural")], 500)      # not the NextGenerationEU row
        self.assertNotIn(("HR", "2012", "paid"), v)
        self.assertNotIn(("BG", "2006", "paid"), v)

    def test_stops_on_changes(self):
        rows = f.parse(BOOK)
        with self.assertRaises(f.ValidationError):
            f.validate(f.parse({**BOOK, "2015": sheet(2015, 1.3)}), rows)
        with self.assertRaises(f.ValidationError):
            f.parse({**BOOK, "2015": [r for r in BOOK["2015"] if "TOTAL EXPENDITURE" not in r]})
        gap = {k: s for k, s in BOOK.items() if k != "2016"}
        with self.assertRaises(f.ValidationError):
            f.validate(f.parse(gap), [])

    def test_find_file(self):
        page = ('<p>Published 1 January 2020</p><div>29 September 2026</div><a href="/document/download/ab-1_en?'
                'filename=eu_budget_spending_and_revenue_2000-2025.xlsx&amp;x=1">Download</a>')
        self.assertEqual(f.find_file(page), (f.SITE + "/document/download/ab-1_en?filename="
                                             "eu_budget_spending_and_revenue_2000-2025.xlsx&x=1", "2026-09-29"))
        with self.assertRaises(f.ValidationError):
            f.find_file("<html></html>")

    def test_sums(self):
        v = {(r["geo"], r["period"], r["item"]): r["value"] for r in f.parse(BOOK)}
        years = [str(y) for y in range(2007, 2026)]
        t = p.totals(v, years)
        self.assertEqual(t["received"], 19 * 1000 + 5 * 200)
        self.assertAlmostEqual(t["natural"] + t["cohesion"] + t["recovery"] + t["other"], t["received"])
        self.assertAlmostEqual(p.net_share(v, years[-5:])["BG"], 100 * (1200 - 10 - 330) / 40000)


if __name__ == "__main__":
    unittest.main()
