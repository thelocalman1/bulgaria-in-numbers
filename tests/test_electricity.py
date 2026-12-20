"""Tests for the IBEX inbox reader, the electricity page helpers and the IBEX reminder.
The prices below are SYNTHETIC."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import page_electricity as pe  # noqa: E402
import read_ibex_inbox as rib  # noqa: E402
import watch_releases as wr  # noqa: E402

HEAD = "Дата;Продукт;Период на доставка;Цена (EUR/MWh);Общо Количество (MW)\n"


def day(d: str, price: str = "100,00", n: int = 96) -> str:
    return "".join(f"{d};QH {i};00:00 - 00:15;{price};1 000,0\n" for i in range(1, n + 1))


class IbexFile(unittest.TestCase):
    def test_full_days_only(self):
        days = rib.parse(HEAD + day("2027-01-01", "80,50") + day("2027-01-02", "120,00", 40))
        self.assertEqual(list(days), ["2027-01-01"])
        r = days["2027-01-01"]
        self.assertEqual((r["base"], r["low"], r["high"], r["periods"]), (80.5, 80.5, 80.5, 96))
        self.assertEqual(r["volume_mwh"], 24000.0)  # 1,000 MW for 24 hours

    def test_clock_change_day_counts_as_full(self):
        self.assertIn("2027-10-31", rib.parse(HEAD + day("2027-10-31", n=100)))

    def test_rejects_other_files_and_wild_prices(self):
        with self.assertRaises(rib.ReadError):
            rib.parse("date,price\n2027-01-01,5\n")
        with self.assertRaises(rib.ReadError):
            rib.parse(HEAD + day("2027-01-01", "5000,00"))


class Wholesale(unittest.TestCase):
    def test_ibex_wins_for_complete_months(self):
        daily = [{"date": f"2027-02-{d:02d}", "base": 100.0} for d in range(1, 29)]
        daily += [{"date": "2027-03-01", "base": 500.0}]
        ember = {"BG": {"2027-01": 90.0, "2027-02": 99.9, "2027-03": 300.0}}
        bg, src = pe.wholesale(ember, daily)
        self.assertEqual((bg["2027-02"], src["2027-02"]), (100.0, "IBEX"))
        self.assertEqual(src["2027-03"], "Ember")  # one day is not a month
        self.assertEqual(src["2027-01"], "Ember")

    def test_sentences(self):
        lead, rest = pe.sentences({"2026-11": 100.0, "2027-10": 150.0, "2027-11": 120.0})
        self.assertIn("November 2027", lead)
        self.assertIn("€120.00/MWh", lead)
        self.assertIn("20% less than in October 2027", " ".join(rest))
        self.assertIn("20% higher", " ".join(rest))


class IbexReminder(unittest.TestCase):
    def test_reminds_then_stops_when_month_is_in(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "daily.csv"
            p.write_text("date\n2026-12-20\n", encoding="utf-8")
            state = {}
            now = datetime(2027, 1, 2, tzinfo=timezone.utc)
            self.assertIn("December 2026", "".join(wr.ibex_reminder(state, now, str(p))))
            self.assertEqual(wr.ibex_reminder(state, now, str(p)), [])
            self.assertIn("December 2026", "".join(wr.ibex_reminder(state, datetime(2027, 1, 9, tzinfo=timezone.utc), str(p))))
            self.assertEqual(wr.ibex_reminder({}, datetime(2027, 1, 15, tzinfo=timezone.utc), str(p)), [])
            p.write_text("date\n2026-12-31\n", encoding="utf-8")
            self.assertEqual(wr.ibex_reminder({}, now, str(p)), [])


if __name__ == "__main__":
    unittest.main()
