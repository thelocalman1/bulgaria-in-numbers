"""Tests for the Ministry of Finance inbox reader and the release-email reminder.
The sentences below copy the bulletin's wording; the figures are SYNTHETIC."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import read_minfin_inbox as rm  # noqa: E402
import watch_releases as wr  # noqa: E402

TEXT = (
    "ИЗПЪЛНЕНИЕ НА ДЪРЖАВНИЯ БЮДЖЕТ МЕСЕЦ МАРТ 2027 г. "
    "приходите, помощите и даренията по консолидираната фискална програма (КФП) към март 2027 г. "
    "са в размер на 10 000,0 млн. евро, което представлява 20,0 % от разчетите. "
    "Постъпленията нарастват с 5,0 % (476,2 млн. евро) спрямо същия период. "
    "Данъчните постъпления (вкл. приходите от осигурителни вноски) са в размер на 8 000,0 млн. евро. "
    "Неданъчните приходи са в размер на 1 500,0 млн. евро. "
    "Приходите от помощи и дарения (основно постъпления по програмите и фондовете на ЕС) са в размер на 500,0 млн. евро. "
    "Разходите по КФП (вкл. вноската на Република България в бюджета на ЕС) към март 2027 г. "
    "възлизат на 11 000,0 млн. евро, което е 21,0 % от годишните разчети. За сравнение, разходите по "
    "КФП към март 2026 г. бяха в размер на 10 000,0 млн. евро. "
    "Капиталовите разходи (вкл. нетния прираст на държавния резерв) възлизат на 900,0 млн. евро. "
    "Лихвените плащания са в размер на 300,0 млн. евро. "
    "Бюджетното салдо по консолидираната фискална програма към март 2027 г. е отрицателно "
    "в размер на 1 000,0 млн. евро (0,8 % от прогнозния БВП). "
    "Размерът на фискалния резерв към 31.03.2027 г. е 9 000,5 млн. евро. "
    "пенсии, помощи и обезщетения по КСО в размер на 4 000,0 млн. евро")


class MinfinInbox(unittest.TestCase):
    def test_parse(self):
        r = rm.parse(TEXT)
        rm.check(r)
        self.assertEqual(r["period"], "2027-03")
        self.assertEqual(r["revenue"], 10000.0)
        self.assertEqual(r["balance"], -1000.0)
        self.assertEqual(r["balance_pct_gdp"], -0.8)
        self.assertEqual(r["fiscal_reserve_date"], "2027-03-31")
        self.assertEqual(r["revenue_growth_pct"], 5.0)

    def test_check_rejects_figures_that_do_not_add_up(self):
        r = rm.parse(TEXT.replace("11 000,0 млн. евро, което е", "12 000,0 млн. евро, което е"))
        with self.assertRaises(rm.ReadError):
            rm.check(r)

    def test_not_a_bulletin(self):
        with self.assertRaises(rm.ReadError):
            rm.parse("Some other PDF")


class KfpTable(unittest.TestCase):
    ROW = {"revenue": 100.0, "expenditure": 110.0, "transfers_net": 0.0, "eu_contribution": 5.0, "balance": -15.0,
           "staff": 30.0, "running_costs": 10.0, "interest": 5.0, "social": 40.0, "subsidies": 5.0,
           "transfers_abroad": 0.0, "capital": 20.0, "state_reserve": 0.0}

    def test_check_passes_when_it_adds_up(self):
        rm.check_kfp({**self.ROW, "revenue": 10000.0, "balance": 9885.0})

    def test_check_rejects_items_that_do_not_add_up(self):
        with self.assertRaises(rm.ReadError):
            rm.check_kfp({**self.ROW, "revenue": 10000.0, "balance": 9885.0, "capital": 30.0})


class DebtBulletin(unittest.TestCase):
    LAYOUT = """
     Структура                         31.12.2025      31.03.2026    30.09.2026   31.10.2026
     Вътрешен дълг                         8 909.5       8 339.7     8 760.7*      8 755.2
     Външен дълг                          25 293.8     25 299.6      28 655.4     30 914.6
     Общо дълг на подсектор ЦУ            34 203.2     33 639.3     37 416.1*     39 669.8
     Общо дълг на подсектор ЦУ/БВП, %         29.3          25.8         28.7         30.4
"""
    FLAT = "ДЪЛГ И ГАРАНЦИИ МЕСЕЧЕН БЮЛЕТИН ОКТОМВРИ 2026 гарантирания дълг на подсектор ЦУ възлиза на 740.7 млн. евро"

    def test_parse(self):
        month, rows = rm.parse_debt(self.LAYOUT, self.FLAT)
        rm.check_debt(rows)
        self.assertEqual(month, "2026-10")
        self.assertEqual([r["period"] for r in rows], ["2025-12", "2026-03", "2026-09", "2026-10"])
        self.assertEqual(rows[2]["revised"], "1")
        self.assertEqual(rows[-1]["guaranteed"], 740.7)

    def test_check_rejects_parts_that_do_not_add_up(self):
        _m, rows = rm.parse_debt(self.LAYOUT.replace("30 914.6", "31 914.6"), self.FLAT)
        with self.assertRaises(rm.ReadError):
            rm.check_debt(rows)


class MinfinReminder(unittest.TestCase):
    def test_reminds_once_then_stops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.csv"
            p.write_text("period\n2026-10\n", encoding="utf-8")
            state = {}
            now = datetime(2026, 12, 29, tzinfo=timezone.utc)
            lines = wr.minfin_reminder(state, now, str(p))
            self.assertIn("November 2026", "".join(lines))
            self.assertEqual(len([x for x in lines if x]), 1)  # the email counts it as one task
            for text in ("„за ноември 2026 г.“", "„Ноември 2026 г.“", "`1126`",
                         "Месечен бюлетин „Дълг и гаранции на подсектор „Централно управление““",
                         "Месечен бюлетин за изпълнението на бюджета", "Консолидирана фискална програма"):
                self.assertIn(text, lines[-1])
            self.assertEqual(wr.minfin_reminder(state, now, str(p)), [])
            # Second reminder on the 5th if still missing, then nothing once it is stored.
            self.assertIn("November 2026", "".join(wr.minfin_reminder(state, datetime(2027, 1, 5, tzinfo=timezone.utc), str(p))))
            p.write_text("period\n2026-10\n2026-11\n", encoding="utf-8")
            self.assertEqual(wr.minfin_reminder({}, datetime(2027, 1, 5, tzinfo=timezone.utc), str(p)), [])


if __name__ == "__main__":
    unittest.main()
