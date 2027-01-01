"""Reading the yearly road report and NSI's court tables, and the wording built on them. The values are SYNTHETIC."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_justice as fj  # noqa: E402
import fetch_road_nsi as fr  # noqa: E402
import fetch_road_police as fp  # noqa: E402
import justice as ju  # noqa: E402
import road_police as rp  # noqa: E402
import road_report as rr  # noqa: E402


class RoadReport(unittest.TestCase):
    def test_mixed_alphabets_and_dashes(self):
        # "Oбщo" has Latin letters; a dash means no case; the capital must not be read as the province.
        lines = [fr.norm(x) for x in ("Oбщo   30  5", "София (столица)   20   4", "София   10  -")]
        got = fr.rows(lines, {"общо": "Total", "софия": "Sofia province", "софия (столица)": "Sofia city"}, 2)
        self.assertEqual(got, {"Total": [30, 5], "Sofia city": [20, 4], "Sofia province": [10, 0]})

    def test_missing_row_stops(self):
        with self.assertRaises(fr.ValidationError):
            fr.rows(["общо 1 2"], {"общо": "Total", "варна": "Varna"}, 2)

    def test_tables_end_at_the_next_title(self):
        t = fr.tables("1. Пътнотранспортни произшествия по области\nОбщо 1\nФиг. 1. ПТП\n8000\n2. Загинали по пол\nЖени 2")
        self.assertEqual([x[1] for x in t], [["общо 1"], ["8000"], ["жени 2"]])

    def test_totals_must_add_up(self):
        row = lambda t, k, a: {"year": "2030", "table": t, "key": k, "accidents": a, "killed": 400.0, "injured": 9000.0}  # noqa: E731
        with self.assertRaises(fr.ValidationError):
            fr.check([row("province", "Total", 7000.0), row("province", "Varna", 6000.0)], 2030)

    def test_newest_address_for_each_year(self):
        page = '<a href="/en/file/9/PTP_2030.pdf"><a href="/en/file/8/ptp_2029.pdf"><a href="/en/file/7/Other.pdf">'
        self.assertEqual(fr.listed(page), {2030: "https://www.nsi.bg/en/file/9/PTP_2030.pdf", 2029: "https://www.nsi.bg/en/file/8/ptp_2029.pdf"})

    def test_page_sections(self):
        by, meta = rr.load()
        rates, _py = rr.province_rates(by, meta["latest"])
        self.assertEqual(len(rates), 28)
        new = [{"period": "2099-12", "accidents": 1.0, "killed": 2.0, "injured": 3.0}]
        self.assertIn('<th scope="row">2099</th><td>1</td><td>2</td><td>3</td><td>n/a</td>', rr.whole_years(new))


class RoadPolice(unittest.TestCase):
    TABLE = """ до м. ноември 2030 г.    1 010   900   8   993   110
 до м. ноември 2029 г.    568   423   4   461   145
 Разпределение на ПТП по ОДМВР
 СОФИЙСКА   10   8   0   11
 СОФИЯ    1000   26   1   26
 ОБЩО   1010   900   8   993"""

    def test_scooter_table(self):
        now, was = fp.parse_scooters(self.TABLE, 2030)
        self.assertEqual((now["scooters", "Accidents"], now["scooters", "Injured"], was["scooters", "Killed"]), (1010, 993, 4))
        self.assertEqual(now["scooters by province", "Sofia province"], 10)

    def test_scooter_provinces_must_add_up(self):
        with self.assertRaises(fp.ValidationError):
            fp.parse_scooters(self.TABLE.replace("СОФИЙСКА   10", "СОФИЙСКА   11"), 2030)

    def test_missing_fine_stops(self):
        with self.assertRaises(fp.ValidationError):
            fp.parse_checks("- 1 484 263 издадени електронни фиша за скорост;")

    def test_reports_to_read(self):
        docs = dict.fromkeys([(2030, 11), (2030, 10), (2029, 12), (2029, 11), (2029, 10), (2021, 12)], "x")
        self.assertEqual(fp.wanted(docs, 2022), [(2029, 11), (2029, 12), (2030, 11)])

    def test_periods(self):
        self.assertEqual([rp.period(p) for p in ("2030-01", "2030-11", "2030-12")], ["January 2030", "January to November 2030", "2030"])
        self.assertEqual(rp.heads("x", "2030-11"), ["x", "Jan to Nov 2030", "Jan to Nov 2029"])


class Justice(unittest.TestCase):
    def test_years_with_footnotes(self):
        self.assertEqual([fj.year_of(x) for x in (2022.0, "2022 2", "2022", "Total", None)], [2022, 2022, 2022, None, None])

    def test_moved_columns_stop(self):
        fj.in_order("Total | Fine | Probation", ["Total", "Fine"], "x")
        with self.assertRaises(fj.ValidationError):
            fj.in_order("Total | Probation | Fine", ["Total", "Fine", "Probation"], "x")

    def test_stored_years_may_not_vanish(self):
        rows = fj.load()
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        fj.check(rows, rows, now)
        with self.assertRaises(fj.ValidationError):
            fj.check([r for r in rows if r["table"] != "children acts"], rows, now)

    def test_sentence(self):
        s = ju.sentence({("convicted", "Total"): {"2028": 300.0, "2029": 200.0, "2030": 150.0}})
        self.assertEqual(s, "Courts in Bulgaria convicted and punished 150 people in 2030, 25.0% fewer than in 2029. In 2028 the number was 300.")


if __name__ == "__main__":
    unittest.main()
