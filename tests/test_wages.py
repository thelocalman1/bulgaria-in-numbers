"""Tests for the wage pipeline. All workbook content here is SYNTHETIC and only
exercises the code; none of it is published."""
import io
import sys
import unittest
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import fetch_wages as fw  # noqa: E402
import text_wages as tw  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402


def col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def make_xlsx(sheets: dict) -> bytes:
    """Minimal workbook with inline strings and numbers."""
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, "w")
    m = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    names = list(sheets)
    z.writestr("xl/workbook.xml", f'<workbook xmlns="{m}" xmlns:r="{r}"><sheets>' + "".join(
        f'<sheet name="{escape(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(names))
        + "</sheets></workbook>")
    z.writestr("xl/_rels/workbook.xml.rels",
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                   f'<Relationship Id="rId{i + 1}" Target="worksheets/sheet{i + 1}.xml" Type="x"/>'
                   for i in range(len(names))) + "</Relationships>")
    for i, n in enumerate(names):
        rows = []
        for ri, row in enumerate(sheets[n]):
            cells = []
            for ci, v in enumerate(row):
                ref = f"{col(ci)}{ri + 1}"
                if v is None:
                    continue
                if isinstance(v, str):
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(v)}</t></is></c>')
                else:
                    cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            rows.append(f'<row r="{ri + 1}">{"".join(cells)}</row>')
        z.writestr(f"xl/worksheets/sheet{i + 1}.xml",
                   f'<worksheet xmlns="{m}"><sheetData>{"".join(rows)}</sheetData></worksheet>')
    z.close()
    return buf.getvalue()


def year_sheet(year, quarters, star=False):
    """Layout like NSI's: monthly block first, then the quarterly block."""
    return [
        [None],
        [f"SYNTHETIC WAGES IN {year}{'*' if star else ''}"],
        ["Economic activity", "Months"],
        [None, "I", "II", "III"],
        ["Total", 1.0, 2.0, 3.0],
        [None],
        ["Economic activity", f"Quarters {year}"],
        [None, " І", "ІІ", "III", "IV", "IV incl.annual bonuses"],
        ["Total"] + quarters + ([9999.0] if len(quarters) == 4 else []),
        ["Section A"] + [q / 2 for q in quarters],
    ]


class Workbook(unittest.TestCase):
    def setUp(self):
        self.sheets = read_workbook(make_xlsx({
            "2019-2026NaceRev2": [["ignore me"]],
            "2025NaceRev2": year_sheet(2025, [1000.0, 1010.0, 1020.0, 1030.0]),
            "2026NaceRev2": year_sheet(2026, [1100.0, 1110.0, 1105.0], star=True),
        }))

    def test_parse(self):
        rows = fw.parse_nsi(self.sheets)
        self.assertEqual([r["period"] for r in rows][:2], ["2025-Q1", "2025-Q2"])
        self.assertEqual(rows[-1], {"period": "2026-Q3", "value": 1105.0, "status": "p"})
        q4 = next(r for r in rows if r["period"] == "2025-Q4")
        self.assertEqual(q4["value"], 1030.0)  # not the bonus column

    def test_missing_block(self):
        bad = {"2026NaceRev2": [["Economic activity", "Months"], [None, "I"], ["Total", 5.0]]}
        with self.assertRaises(fw.ValidationError):
            fw.parse_nsi(bad)


class Validate(unittest.TestCase):
    rows = [{"period": p, "value": v, "status": ""} for p, v in
            [("2025-Q4", 1000.0), ("2026-Q1", 1020.0), ("2026-Q2", 1040.0), ("2026-Q3", 1050.0)]]

    def test_ok(self):
        fw.validate_nsi(self.rows, [], date(2026, 12, 12))

    def test_stale(self):
        with self.assertRaises(fw.ValidationError):
            fw.validate_nsi(self.rows, [], date(2027, 9, 1))

    def test_jump_in_new_quarter(self):
        rows = [dict(r) for r in self.rows]
        rows[-1]["value"] = 1400.0
        with self.assertRaises(fw.ValidationError):
            fw.validate_nsi(rows, self.rows[:-1], date(2026, 12, 12))

    def test_revision(self):
        new = [dict(r) for r in self.rows]
        new[0]["value"] = 1100.0
        with self.assertRaises(fw.ValidationError):
            fw.validate_nsi(new, self.rows, date(2026, 12, 12))

    def test_disappeared(self):
        with self.assertRaises(fw.ValidationError):
            fw.validate_nsi(self.rows[1:], self.rows, date(2026, 12, 12))


class Text(unittest.TestCase):
    def test_headline(self):
        s = tw.headline_sentence({"period": "2026-Q2", "value": 1100.0}, {"period": "2025-Q2", "value": 1000.0})
        self.assertIn("€1,100 a month", s)
        self.assertIn("second quarter of 2026, the three months from April to June.", s)
        self.assertIn("10.0% more", s)

    def test_inflation(self):
        cur, prev = {"period": "2026-Q2", "value": 1100.0}, {"period": "2025-Q2", "value": 1000.0}
        self.assertIn("more than made up", tw.inflation_sentence(cur, prev, 4.0))
        self.assertIn("did not keep up", tw.inflation_sentence(cur, prev, 12.0))
        self.assertEqual("", tw.inflation_sentence(cur, None, 4.0))


if __name__ == "__main__":
    unittest.main()
