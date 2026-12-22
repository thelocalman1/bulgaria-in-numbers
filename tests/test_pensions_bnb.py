"""Tests for the NOI pensions and BNB money readers and the three pages' text.
All figures below are SYNTHETIC."""
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import fetch_bnb_money as fb  # noqa: E402
import fetch_pensions as fp  # noqa: E402
import page_extdebt as pe  # noqa: E402
import page_loans as pl  # noqa: E402
import page_pensions as pp  # noqa: E402


class NoiFiles(unittest.TestCase):
    PAGE = ('<a href="/wp-content/uploads/STATB42024.xls">x</a><a href="/wp-content/uploads/STATB22025.xls">x</a>'
            '<a href="/wp-content/uploads/STATB42025.xls">x</a><a href="/wp-content/uploads/STATB12026.xls">x</a>'
            '<a href="/wp-content/uploads/STATB42023.xls">x</a>')

    def test_q4_of_each_year_plus_newest(self):
        files = fp.bulletin_files(self.PAGE)
        self.assertEqual([(y, q) for y, q, _ in files], [(2024, 4), (2025, 4), (2026, 1)])
        self.assertTrue(files[-1][2].startswith("https://www.nssi.bg/wp-content/uploads/STATB12026"))

    def test_no_files(self):
        with self.assertRaises(fp.ValidationError):
            fp.bulletin_files("<html></html>")


class NoiMonthly(unittest.TestCase):
    def rows(self, currency="лева", note="Забележка: без еднократните добавки"):
        return [["Таблица 15. Среден размер на пенсията, " + currency, "", "", ""],
                ["Месец", "Пенсионери", "Пенсии", "Среден размер"],
                ["януари", 2000000, 2010000, 978.0],
                ["април", 2001000, 2011000, "1076.0*"],
                [note, "", "", ""],
                ["април", 980.0, "", ""]]

    def test_leva_converted_and_one_off_month_uses_note(self):
        out = fp.parse_monthly(self.rows(), 2025)
        self.assertEqual([r["period"] for r in out], ["2025-01", "2025-04"])
        self.assertEqual(out[0]["avg_eur"], round(978 / 1.95583, 2))
        self.assertEqual(out[0]["avg_with_extra_eur"], "")
        self.assertEqual(out[1]["avg_eur"], round(980 / 1.95583, 2))
        self.assertEqual(out[1]["avg_with_extra_eur"], round(1076 / 1.95583, 2))

    def test_euro_and_star_note(self):
        out = fp.parse_monthly(self.rows("евро", "* без добавките"), 2026)
        self.assertEqual(out[0]["avg_eur"], 978.0)
        self.assertEqual(out[1]["avg_eur"], 980.0)

    def test_starred_month_without_note_fails(self):
        rows = self.rows()[:4]
        with self.assertRaises(fp.ValidationError):
            fp.parse_monthly(rows, 2025)

    def test_validate_jump_and_staleness(self):
        ok = [{"period": "2026-08", "avg_eur": 550.0, "pensioners": 2_000_000},
              {"period": "2026-09", "avg_eur": 555.0, "pensioners": 2_000_000}]
        fp.validate(ok, date(2026, 12, 20))
        with self.assertRaises(fp.ValidationError):
            fp.validate(ok, date(2027, 6, 1))
        bad = ok + [{"period": "2026-10", "avg_eur": 700.0, "pensioners": 2_000_000}]
        with self.assertRaises(fp.ValidationError):
            fp.validate(bad, date(2026, 12, 20))


class PensionsText(unittest.TestCase):
    def test_sentences(self):
        monthly = [{"period": p, "avg_eur": v, "pensioners": 2_000_000} for p, v in
                   (("2025-09", 500.0), ("2026-06", 510.0), ("2026-07", 551.0), ("2026-09", 550.0))]
        meta = {"men_avg_eur": 600.0, "women_avg_eur": 480.0, "period_so_far": "January to September 2026"}
        lead, rest = pp.sentences(monthly, meta)
        self.assertIn("€550.00 a month", lead)
        self.assertIn("10.0% more than a year earlier", rest[0])
        self.assertIn("8.0% from June", rest[1])
        self.assertIn("20% less", rest[2])


class BnbReaders(unittest.TestCase):
    def test_excel_month(self):
        self.assertEqual(fb.excel_month(39113), "2007-01")
        self.assertIsNone(fb.excel_month("Total"))

    def test_loans_in_million(self):
        rows = [["EUR'000", 46022, 46053],
                ["LOANS TO NON-FINANCIAL CORPORATIONS", 29_000_000, 29_400_000],
                ["LOANS TO HOUSEHOLDS AND NPISHs", 33_000_000, 33_600_000],
                ["Consumer loans", 12_500_000, 12_600_000],
                ["Loans for house purchase", 19_800_000, 20_000_000]]
        out = fb.parse_loans(rows)
        self.assertEqual(out[-1], {"period": "2026-01", "companies": 29400.0, "households": 33600.0,
                                   "consumer": 12600.0, "housing": 20000.0})

    def test_debt_periods(self):
        self.assertEqual(fb.ged_period("IX.2026"), "2026-09")
        self.assertIsNone(fb.ged_period("2026"))

    def test_reserves(self):
        page = ("<table><tr><td>Отчетен период: 2026-11</td></tr>"
                "<tr><td>A. Официални резервни активи</td><td>1</td><td>7101.7</td></tr>"
                + "".join(f"<tr><td>{lab}</td><td>{v}</td></tr>" for k, lab in fb.RESERVE_ITEMS.items()
                          if k != "total" for v in ["100.0"]) + "</table>")
        row = fb.parse_reserves(page)
        self.assertEqual(row["period"], "2026-11")
        self.assertEqual(row["total"], 7101.7)

    def test_debt_sectors_must_add_up(self):
        rates = [{"period": "2026-10", "consumer": 8.6, "housing": 2.4, "business": 4.3, "deposits": 1.3}]
        loans = [{"period": "2026-10", "companies": 1.0, "households": 1.0, "consumer": 1.0, "housing": 1.0}]
        debt = [{"period": "2026-09", "total": 70000.0, "government": 18000.0, "central_bank": 9000.0,
                 "eurosystem": 8500.0, "banks": 8000.0, "other_sectors": 20000.0, "intercompany": 15000.0}]
        fb.validate(rates, loans, debt, date(2026, 12, 20))
        debt[0]["banks"] = 5000.0
        with self.assertRaises(fb.ValidationError):
            fb.validate(rates, loans, debt, date(2026, 12, 20))


class BnbText(unittest.TestCase):
    def test_loans_sentences(self):
        rates = [{"period": "2026-10", "consumer": 8.65, "housing": 2.43, "business": 4.37, "deposits": 1.36}]
        loans = [{"period": "2025-10", "companies": 100.0, "households": 200.0, "consumer": 100.0, "housing": 100.0},
                 {"period": "2026-10", "companies": 110.0, "households": 230.0, "consumer": 110.0, "housing": 125.0}]
        lead, rest = pl.sentences(rates, loans)
        self.assertIn("2.43% a year on new home loans", lead)
        self.assertIn("25.0% more than a year earlier", rest[0])

    def test_extdebt_without_technical_balances(self):
        debt = [{"period": "2025-09", "total": 50000.0, "eurosystem": 0.0, "government": 15000.0},
                {"period": "2026-09", "total": 63500.0, "eurosystem": 8500.0, "government": 18000.0}]
        gdp = [{"period": "2026-09", "pct_gdp": 56.0}]
        lead, rest = pe.sentences(debt, gdp)
        self.assertIn("€63.5 billion", lead)
        self.assertIn("56.0% of GDP", lead)
        self.assertIn("€55.0 billion", rest[0])
        self.assertIn("10.0% higher", rest[1])


if __name__ == "__main__":
    unittest.main()
