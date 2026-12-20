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


class MinfinReminder(unittest.TestCase):
    def test_reminds_once_then_stops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.csv"
            p.write_text("period\n2026-10\n", encoding="utf-8")
            state = {}
            now = datetime(2026, 12, 29, tzinfo=timezone.utc)
            lines = wr.minfin_reminder(state, now, str(p))
            self.assertIn("November 2026", "".join(lines))
            self.assertEqual(wr.minfin_reminder(state, now, str(p)), [])
            # Second reminder on the 5th if still missing, then nothing once it is stored.
            self.assertIn("November 2026", "".join(wr.minfin_reminder(state, datetime(2027, 1, 5, tzinfo=timezone.utc), str(p))))
            p.write_text("period\n2026-10\n2026-11\n", encoding="utf-8")
            self.assertEqual(wr.minfin_reminder({}, datetime(2027, 1, 5, tzinfo=timezone.utc), str(p)), [])


if __name__ == "__main__":
    unittest.main()
