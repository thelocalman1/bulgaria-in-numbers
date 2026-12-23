"""Tests for the KEVR decision reader and the household energy page's wording.

Excerpts follow the layout of KEVR's decisions; the network charges are those of Decision Ц-13 of 2026."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_household_energy as f  # noqa: E402
import page_household_energy as p  # noqa: E402

GRID = ("2.{n}. Битовите крайни клиенти, чиито обекти са присъединени към\n електроразпределителната мрежа на „{g}“ {l} –\n"
        "цена за достъп до електропреносната мрежа в размер на 0,00018 {c}/kWh (0,00035\n"
        "      София 1000, бул. „Княз Ал. Дондуков“ № 8-10\n                         стр. 63 от 64\n [TLP-WHITE]\n Ниво 0\n"
        "лв./kWh), цена за пренос на електрическа енергия през електропреносната мрежа в размер на 0,00801 {c}/kWh, "
        "цена за достъп до електроразпределителната мрежа в размер на 0,00499 {c}/kWh (0,00976 лв./kWh) и цена\n"
        "за пренос на електрическа енергия през електроразпределителната мрежа в размер на 0,02312 {c}/kWh;\n")


def power(cur="евро"):
    head = "евро/kWh лв./kWh" if cur == "евро" else "лв./kWh лв./МWh"
    return ("Мотиви Дневна 0,99999\n РЕШИ:\n I. Утвърждава, считано от 01.07.2026 г.:\n"
            "ЦЕНИ, КОИТО БИТОВИЯТ КРАЕН КЛИЕНТ ЗАПЛАЩА НА КРАЙНИЯ СНАБДИТЕЛ\n 1. Две скали " + head
            + "\n в т.ч. - Дневна   0,09297  0,18183\n - Нощна  0,04103 0,08025\n 2. Една скала 0,09297 0,18183\n"
            + "".join(GRID.format(n=n, g=g, l=l, c=cur) for n, (g, l) in enumerate(
                [("Електроразпределителни мрежи Запад", "ЕАД"), ("Електроразпределение Юг", "ЕАД"),
                 ("Електроразпределение Север", "АД"), ("Електроразпределение Златни пясъци", "АД")], 1)))


HEAT = "РЕШИ:\n считано от 01.07.2026 г., утвърждава\n" + "".join(
    f"{n}. На „Топлофикация {w}“ ЕАД\n 1. Преференциална цена на електрическата енергия – 400,11 евро/MWh;\n"
    f" 3. Еднокомпонентна цена на топлинната енергия с топлоносител гореща вода –\n 7{n % 10},30 евро/MWh (143,36 лв./MWh);\n"
    f" 4. Еднокомпонентна цена на топлинна енергия с топлоносител гореща вода за доставчици – 10,10 евро/MWh;\n"
    for n, w in enumerate(f.HEATERS, 1))


class Reader(unittest.TestCase):
    def test_electricity_matches_the_published_total(self):
        start, rows = f.parse_power(power())
        self.assertEqual(start, "2026-07-01")
        self.assertEqual({r["supplier"] for r in rows}, set(f.GRIDS.values()))
        # ENERGO-PRO's own notice for July 2026: 0.12927 by day and 0.07733 by night, before VAT
        r = next(r for r in rows if r["supplier"] == "energo-pro")
        self.assertAlmostEqual(f.total(r), 0.12927, places=5)
        self.assertAlmostEqual(f.total(r, "night"), 0.07733, places=5)

    def test_leva_are_converted(self):
        _s, rows = f.parse_power(power("лв."))
        self.assertAlmostEqual(f.total(rows[0]) * f.BGN_PER_EUR, 0.12927, places=5)

    def test_heating_takes_the_household_price(self):
        start, rows = f.parse_heat(HEAT)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0], {"company": "sofia", "eur_per_mwh": 71.30})

    def test_unreadable_decision_is_flagged(self):
        for fn, text in ((f.parse_power, "РЕШИ: считано от 01.07.2026 г."), (f.parse_heat, HEAT.replace("София", "X")),
                         (f.parse_power, power().replace("Нощна", ""))):
            with self.assertRaises(f.ReadError):
                fn(text)

    def test_large_change_is_flagged(self):
        old = [{"company": "sofia", "eur_per_mwh": "50"}]
        with self.assertRaises(f.ReadError):
            f.check([{"company": "sofia", "eur_per_mwh": 90.0}], old, "company", lambda r: float(r["eur_per_mwh"]), f.HEAT_RANGE)

    def test_titles(self):
        self.assertEqual(f.kind("Решение за утвърждаване на цени и определяне на базова стойност на електрическата енергия"), "power")
        self.assertEqual(f.kind("за изменение на утвърдените пределни цени на топлинната енергия на дружествата от сектор „Топлоенергетика“"), "heat")
        self.assertEqual(f.kind("за неоткриване на производство за изменение на цени за пренос през електроразпределителните мрежи"), "no-change")
        self.assertEqual(f.kind("за утвърждаване на цена за разпределение на тягова електрическа енергия"), "")
        self.assertEqual(f.kind("за утвърждаване на „Булгаргаз” ЕАД на цена за производство и пренос на топлинна енергия"), "")


class Page(unittest.TestCase):
    def rows(self, *starts):
        return [{"company": "sofia", "effective_from": s, "decision_date": s, "eur_per_mwh": "70"} for s in starts]

    def test_price_in_force(self):
        r = self.rows("2025-07-01", "2026-07-01", "2027-01-01")
        self.assertEqual(p.in_force(r, "company", "2026-12-31")["sofia"]["effective_from"], "2026-07-01")
        self.assertEqual(p.in_force(r, "company", "2027-01-01")["sofia"]["effective_from"], "2027-01-01")

    def test_outlook_before_and_after_the_decision(self):
        h = self.rows("2025-07-01", "2026-07-01")
        self.assertIn("final decisions are due", p.outlook(str, h, [], date(2026, 12, 23)))
        self.assertIn("not read its final decisions", p.outlook(str, h, [], date(2027, 1, 2)))
        rev = [{"date": "2027-01-01", "url": "u", "decision": "Ц-1"}]
        self.assertIn("left them unchanged", p.outlook(str, h + self.rows("2027-01-01"), rev, date(2027, 1, 3)))
        self.assertEqual(p.outlook(str, h + self.rows("2027-07-01"), rev, date(2027, 7, 2)), "")


if __name__ == "__main__":
    unittest.main()
