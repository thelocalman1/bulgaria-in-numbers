"""Wording for the natural gas prices and housing conditions pages. The values are SYNTHETIC."""
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_gas_kevr as k  # noqa: E402
import page_gas as g  # noqa: E402
import page_housing as h  # noqa: E402
import watch_releases as wr  # noqa: E402

EU = "EU27_2020"


def s(*pairs):
    return [{"period": p, "value": v, "status": st[0] if st else ""} for p, v, *st in pairs]


class Gas(unittest.TestCase):
    by = {("home", "BG"): s(("2020-S2", 3.0), ("2021-S2", 7.0), ("2022-S2", 12.0), ("2025-S1", 8.0), ("2026-S1", 6.0)),
          ("home", EU): s(("2026-S1", 11.0))}

    def test_lead(self):
        lead, rest = g.sentences(self.by)
        self.assertEqual(lead, "Homes in Bulgaria paid 6.0 cents per kilowatt-hour of natural gas in the first half of 2026, "
                               "with all taxes included.")
        self.assertIn("cost 25% less than a year earlier", " ".join(rest))
        self.assertIn("10,000 kilowatt-hours a year would pay about €600.", rest[-1])

    def test_rounding(self):
        self.assertEqual((g.short(100 * 0.0765), g.short(100 * 0.0654)), ("7.7c", "6.5c"))

    def test_history_runs_forward(self):
        t = g.history_text(self.by)
        years = [t.index(x) for x in ("second half of 2020", "second half of 2022", "first half of 2026")]
        self.assertEqual(years, sorted(years))
        self.assertIn("100% higher than before the rise", t)

    def test_history_is_left_out_at_a_peak(self):
        self.assertEqual(g.history_text({("home", "BG"): s(("2020-S2", 3.0), ("2022-S2", 12.0))}), "")

    def test_parts_need_all_three(self):
        by = {(k, c): s(("2025", v)) for c in ("BG", EU) for k, v in zip(g.PARTS, (5.0, 3.0, 2.0))}
        self.assertEqual([round(r[2]) for r in g.parts(by)[0]], [50, 30, 20])
        del by[("part_taxes", EU)]
        self.assertEqual(g.parts(by)[0], [])


def decision(price, row, start="01.12.2026"):
    return (f"Мотиви 11,11 евро/MWh\n РЕШИ:\n I. Утвърждава, считано от {start} г.:\n 1. Цена, по която общественият доставчик "
            f"продава природен газ на крайните\n снабдители, в размер на {price}, без акциз и ДДС\n"
            f' "Овергаз Мрежи" АД – Столична община, територии "Изток" ****   {row}\n  стр. 6 oт 8\n 1  до 54 MWh/год., вкл. 1,00')


class Kevr(unittest.TestCase):
    def test_euro_only(self):
        self.assertEqual(k.parse(decision("60,00 евро/MWh", "80,00")), {"period": "2026-12", "bulgargaz": 60.0, "home": 80.0})

    def test_both_currencies_in_either_order(self):
        a = k.parse(decision("117,35 лв./MWh или 60,00 евро/MWh", "156,47  80,00", "01.01.2026"))
        b = k.parse(decision("60,00 евро/MWh (117,35 лв./MWh)", "80.00 156.47", "01.02.2026"))
        self.assertEqual((a["bulgargaz"], a["home"], b["bulgargaz"], b["home"]), (60.0, 80.0, 60.0, 80.0))

    def test_refund(self):
        rows = [{"period": "2025-12", "home": 5.5, "bulgargaz": 3.2}, {"period": "2026-12", "home": 9.0, "bulgargaz": 6.157}]
        self.assertIn("from 9.0 cents to 8.0 cents. That is still 45% more than a year earlier", g.refund_text(rows))
        low = [{"period": "2027-02", "home": 7.0, "bulgargaz": 4.0}]
        self.assertIn("no refund for the month", g.refund_text(low))
        for month in ("2026-10", "2027-04"):
            self.assertEqual(g.refund_text([{"period": month, "home": 9.0, "bulgargaz": 6.5}]), "")

    def test_leva_only(self):
        a = k.parse(decision("97,79 лв./MWh (без акциз и ДДС)", "136,91  3,13", "01.11.2023"))
        self.assertEqual((a["period"], round(a["bulgargaz"]), round(a["home"])), ("2023-11", 50, 70))

    def test_unclear_rows_are_refused(self):
        for row in ("80,00 95,00", "", "300,00"):
            with self.assertRaises(k.ReadError):
                k.parse(decision("60,00 евро/MWh", row))

    def test_jump_is_flagged(self):
        r = {"period": "2026-12", "bulgargaz": 30.0, "home": 50.0, "decision_date": "2026-12-01"}
        rows = {"2026-12": r}
        with self.assertRaises(k.ReadError):
            k.add(rows, {**r, "period": "2027-01", "bulgargaz": 60.0})
        k.add(rows, {**r, "period": "2027-01", "bulgargaz": 40.0})
        self.assertIn("2027-01", rows)

    def test_list(self):
        page = ('<a href="uploads/reshenia/2026/a.pdf">Решение № Ц-21 от 01.12.2026 г. на КЕВР за утвърждаване на „Булгаргаз” ЕАД на цена '
                'за месец декември 2026 г., по която</a><a href="uploads/reshenia/2026/b.pdf">Решение № Ц-22 от 02.12.2026 г. на КЕВР за '
                'утвърждаване на „Ситигаз България” ЕАД на цени за пренос</a>')
        self.assertEqual([d["decision"] for d in k.decisions(page)], ["Ц-21"])

    def test_words(self):
        rows = [{"period": p, "home": h, "bulgargaz": b} for p, h, b in (("2025-12", 5.0, 3.0), ("2026-06", 9.0, 7.0), ("2026-12", 8.0, 6.0))]
        lead, rest = g.monthly_sentences(rows)
        self.assertIn("In December 2026, homes that buy gas from Overgas, the supplier in Sofia, could be charged at most 8.0 cents per "
                      "kilowatt-hour before VAT, 60% more than a year earlier.", lead)
        self.assertIn("With 20% VAT that is 9.6 cents.", rest)
        self.assertIn("last this high in June 2026", rest[-1])


class Housing(unittest.TestCase):
    def test_lead(self):
        by = {("crowded", "BG"): s(("2006", 48.0), ("2025", 32.0)), ("crowded", EU): s(("2025", 17.0)),
              ("owner", "BG"): s(("2025", 86.0)), ("owner", EU): s(("2025", 68.0))}
        lead, rest = h.sentences(by)
        self.assertEqual(lead, "In 2025, 32.0% of people in Bulgaria lived in an overcrowded home, against 17.0% in the EU.")
        self.assertIn("fallen from 48.0% in 2006", " ".join(rest))

    def test_break_is_named(self):
        self.assertIn("in 2016,", h.break_note({("crowded", "BG"): s(("2015", 1), ("2016", 2, "b"))}, "crowded"))
        self.assertEqual(h.break_note({("crowded", "BG"): s(("2015", 1))}, "crowded"), "")

    def test_releases_point_to_the_right_page(self):
        self.assertEqual(wr.fits(["nrg_pc_202"]), ["/natural-gas-prices/"])
        self.assertEqual(wr.fits(["nrg_pc_204"]), ["/electricity-prices/"])
        self.assertEqual(wr.fits(["ilc_lvho05a"]), ["/housing-conditions/"])
        self.assertEqual(wr.fits(["ilc_li02"]), ["/poverty-and-inequality/"])


class GasArticle(unittest.TestCase):
    def test_text_follows_the_january_decision(self):
        import analysis_gas as ag
        home, gas, towns, meta = ag._read()
        home, gas = {p: v for p, v in home.items() if p <= ag.DEC}, {p: v for p, v in gas.items() if p <= ag.DEC}
        for price, supply, words in ((90.99, 67.91, "3.4% more than in December"), (84.00, 61.10, "4.6% less than in December")):
            new = ({**home, ag.JAN: price}, {**gas, ag.JAN: supply},
                   [(n, price if n == "Sofia" else v) for n, v in towns], meta)
            with mock.patch.object(ag, "_read", lambda new=new: new):
                text = ag.build(lambda title, desc, path, body: body)[0]
            self.assertIn(words, text)
            self.assertIn("January 2027", text)
            self.assertNotIn("was due to set", text)


if __name__ == "__main__":
    unittest.main()
