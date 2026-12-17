"""Tests for the NSI CPI fetcher. All workbook content here is SYNTHETIC."""
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
import fetch_cpi as fc  # noqa: E402
import text_templates as tt  # noqa: E402
from test_wages import make_xlsx  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

MONTHS = [m.capitalize() for m in fc.MONTHS]


def sheet(values, flash_last=True):
    months = MONTHS * 2
    if flash_last:
        months[len(values) - 1] = f"Flash estimate for {months[len(values) - 1]}"
    years = [2025.0] * 12 + [2026.0] * 12
    return {"annual rates": [
        ["CPI, corresponding month of the previous year = 100"], [], [],
        ["ECOICOP ver.2 Code", "Commodity groups "] + months,
        [None, None] + years, [],
        [None, "Total CPI"] + values,
        ["01", "Food and non-alcoholic beverages"] + [9.9] * len(values),
    ]}


class ParseTest(unittest.TestCase):
    def test_reads_total_row_and_flash(self):
        vals = [4.0 + i / 10 for i in range(23)]
        rows = fc.parse(read_workbook(make_xlsx(sheet(vals))))
        self.assertEqual(len(rows), 23)
        self.assertEqual(rows[0], {"period": "2025-01", "value": 4.0, "status": ""})
        self.assertEqual(rows[-1], {"period": "2026-11", "value": 6.2, "status": "p"})

    def test_missing_total_row_fails(self):
        s = sheet([1.0] * 3)
        s["annual rates"][6][1] = "Something else"
        with self.assertRaises(fc.ValidationError):
            fc.parse(read_workbook(make_xlsx(s)))

    def test_validation(self):
        rows = [{"period": "2026-10", "value": 6.0, "status": ""},
                {"period": "2026-11", "value": 5.9, "status": "p"}]
        fc.validate(rows, rows, date(2026, 12, 15))
        with self.assertRaises(fc.ValidationError):   # stale
            fc.validate(rows, [], date(2027, 4, 1))
        jump = rows[:1] + [{"period": "2026-11", "value": 9.5, "status": "p"}]
        with self.assertRaises(fc.ValidationError):
            fc.validate(jump, rows[:1], date(2026, 12, 15))
        revised = [{"period": "2026-10", "value": 7.5, "status": ""}] + rows[1:]
        with self.assertRaises(fc.ValidationError):
            fc.validate(revised, rows, date(2026, 12, 15))

    def test_sentence(self):
        s = tt.cpi_sentence({"period": "2026-11", "value": 5.9, "status": "p"},
                            {"period": "2026-11", "value": 6.0, "status": "e"})
        self.assertIn("0.1 percentage points below", s)
        self.assertIn("flash estimate", s)



class ReleaseTest(unittest.TestCase):
    def test_table_and_chain(self):
        s = sheet([10.0] * 23, flash_last=False)
        s["annual rates"][6][1] = "Total CPI"
        t = fc.parse_table(read_workbook(make_xlsx(s)), "total cpi")
        self.assertEqual([r["code"] for r in t["rows"]], ["TOTAL", "01"])
        self.assertEqual(fc.chained(t["rows"][0], "2026-11", 1), 10.0)
        self.assertEqual(fc.chained(t["rows"][0], "2026-11", 2), 21.0)   # 1.1 * 1.1
        self.assertIsNone(fc.chained(t["rows"][0], "2026-11", 3))        # no 2024 data


if __name__ == "__main__":
    unittest.main()


class DropFlash(unittest.TestCase):
    def test_only_trailing_flash_months_go(self):
        from common import drop_flash
        rows = [{"geo": "BG", "period": "2026-10", "status": "e"},
                {"geo": "BG", "period": "2026-11", "status": ""},
                {"geo": "BG", "period": "2026-12", "status": "e"},
                {"geo": "EA", "period": "2026-12", "status": ""}]
        out = drop_flash(rows)
        self.assertEqual([(r["geo"], r["period"]) for r in out],
                         [("BG", "2026-10"), ("BG", "2026-11"), ("EA", "2026-12")])
        nsi = [{"period": "2026-11", "status": ""}, {"period": "2026-12", "status": "p"}]
        self.assertEqual(drop_flash(nsi, flag="p", keys=()), nsi[:1])
