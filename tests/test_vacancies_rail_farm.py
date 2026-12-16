"""Parsers and checks for the job vacancies, rail safety and farm productivity fetchers."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_farm  # noqa: E402
import fetch_rail  # noqa: E402
import fetch_vacancies  # noqa: E402
import ranks  # noqa: E402


def nsi_vacancy_sheet():
    rows = [["JOB VACANCIES"], []]
    for vals in ([20000.0, 18000.0, 19000.0], [2300000.0, 2310000.0, 2320000.0], [0.9, 0.8, 0.8]):
        rows += [["Economic activity"], [None, "2025*", None, None, None, "2026*"],
                 [None, "III", "IV", None, None, "I"], ["Total", vals[0], vals[1], None, None, vals[2]],
                 ["Mining", 1.0, 1.0, None, None, 1.0], []]
    return rows


class Vacancies(unittest.TestCase):
    def test_parse_nsi(self):
        d = fetch_vacancies.parse_nsi(nsi_vacancy_sheet())
        self.assertEqual([r["period"] for r in d], ["2025-Q3", "2025-Q4", "2026-Q1"])
        self.assertEqual(d[-1]["vacancies"], 19000.0)
        self.assertEqual(d[-1]["rate"], 0.8)
        self.assertEqual(d[0]["status"], "p")

    def rates(self, last=0.7):
        out = []
        for g in ("BG", "EU27_2020", "EA21"):
            out += [{"geo": g, "period": "2026-Q2", "value": 0.8, "status": ""},
                    {"geo": g, "period": "2026-Q3", "value": last if g == "BG" else 2.0, "status": ""}]
        return out

    def test_validate_ok(self):
        fetch_vacancies.validate(self.rates(), [], [], date(2026, 12, 16))

    def test_jump_in_new_quarter(self):
        old = [r for r in self.rates() if r["period"] == "2026-Q2"]
        with self.assertRaises(fetch_vacancies.ValidationError):
            fetch_vacancies.validate(self.rates(last=3.0), old, [], date(2026, 12, 16))

    def test_stale(self):
        with self.assertRaises(fetch_vacancies.ValidationError):
            fetch_vacancies.validate(self.rates(), [], [], date(2027, 12, 16))


class Rail(unittest.TestCase):
    def test_parse_nsi(self):
        acc = [[None, None, None, None, None, None, None],
               [None, 2024.0, None, None, 2025.0, None, None],
               [None, "Accidents", "Persons killed", "Injured", "Accidents", "Persons killed", "Injured"],
               ["Total", 34.0, 15.0, 30.0, 30.0, 19.0, 24.0],
               ["Collisions", "-", "-", "-", 2.0, 2.0, 6.0]]
        tkm = [["thousand km"], [None, 2023.0, 2024.0, 2025.0], ["Goods trains"],
               ["trainkilometres", 1.0, 8420.8, 9083.0], ["Passenger trains"],
               ["trainkilometres", 2.0, 18573.5, 17925.0]]
        d = fetch_rail.parse_nsi(acc, tkm)
        self.assertEqual(d[-1], {"period": "2025", "accidents": 30.0, "killed": 19.0, "injured": 24.0,
                                 "goods_train_km": 9083.0, "passenger_train_km": 17925.0})

    def test_validate_revision(self):
        acc = [{"geo": g, "accident": "TOTAL", "period": "2025", "value": v, "status": ""}
               for g, v in (("BG", 60.0), ("EU27_2020", 1468.0))]
        tkm = [{"geo": "BG", "period": "2025", "value": 26986.0, "status": ""}]
        vic = [{"geo": "BG", "victim": "KIL", "pers_cat": "TOTAL", "period": "2025", "value": 19.0, "status": ""}]
        old = [{"geo": "BG", "accident": "TOTAL", "period": "2025", "value": 36.0, "status": ""}]
        with self.assertRaises(fetch_rail.ValidationError):
            fetch_rail.validate(acc, tkm, vic, old, 2026)


class Farm(unittest.TestCase):
    def test_validate_range(self):
        ind = [{"geo": g, "unit": u, "period": "2026", "value": v, "status": "e"}
               for g in ("BG", "EU27_2020") for u, v in (("I15", 146.7), ("I_N_1", 117.1))]
        val = [{"geo": "BG", "item": "output", "period": "2026", "value": 6193.8, "status": "e"}]
        fetch_farm.validate(ind, val, [], 2026)
        ind[1]["value"] = 900.0
        with self.assertRaises(fetch_farm.ValidationError):
            fetch_farm.validate(ind, val, [], 2026)


class Ranks(unittest.TestCase):
    def test_phrase(self):
        r = ranks.order({"RO": 0.5, "BG": 0.7, "PL": 0.8})
        self.assertEqual(ranks.phrase(r, "lowest"), "the second lowest of the 3 EU countries with data, after Romania")


if __name__ == "__main__":
    unittest.main()
