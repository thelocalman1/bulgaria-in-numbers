"""Wording and sums on the births, life online and health pages. The values are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import page_births as pb  # noqa: E402
import page_health as ph  # noqa: E402
import page_online as po  # noqa: E402
import watch_releases as wr  # noqa: E402
from fetch_births import WOMEN_GROUPS  # noqa: E402


def s(*pairs):
    return [{"period": p, "value": v, "status": ""} for p, v in pairs]


class Births(unittest.TestCase):
    def by(self):
        by = {("fertility", "BG"): s(("2024", 1.5)), ("births", "BG"): s(("2010", 70000), ("2025", 49000)),
              ("births_all", "BG"): s(("2024", 1000)), ("births_10_14", "BG"): s(("2024", 10)),
              ("births_15_19", "BG"): s(("2024", 90))}
        for a in WOMEN_GROUPS:
            by[(f"women_{a}", "BG")] = s(("2010", 250000), ("2025", 200000))
        return pb.derive(by)

    def test_derived(self):
        by = self.by()
        self.assertEqual(by[(pb.TEEN, "BG")][0]["value"], 10.0)
        self.assertEqual(by[(pb.WOMEN, "BG")][-1]["value"], 1400000)

    def test_text(self):
        by = self.by()
        lead, rest = pb.sentences(by)
        self.assertTrue(lead.startswith("At 2024 birth rates, a woman in Bulgaria would have 1.50 children"))
        self.assertIn("In 2025, 49,000 babies were born in the country, the fewest in Eurostat's records, "
                      "which go back to 2010.", rest)
        t = pb.fewer_births_text(by)
        self.assertIn("30% fewer births in 2025 than in 2010", t)
        self.assertIn("fell by 20% over the same years, from 1.75 million to 1.40 million", t)


class Online(unittest.TestCase):
    def test_text(self):
        lead, rest = po.sentences({(po.USE, "BG"): s(("2016", 50.0), ("2026", 80.0)),
                                   (po.USE, "EU27_2020"): s(("2026", 90.0)), ("internet_never", "BG"): s(("2026", 8.0))})
        self.assertEqual(lead, "In 2026, 80.0% of people aged 16 to 74 in Bulgaria had used the internet in the past "
                               "three months, against 90.0% across the EU.")
        self.assertIn("Ten years earlier, in 2016, it was 50.0%.", rest)


class Health(unittest.TestCase):
    def test_text(self):
        t = ph.causes_text({("cause_heart", "BG"): s(("2023", 900.0)), ("cause_heart", "EU27_2020"): s(("2023", 300.0))})
        self.assertIn("killed 900 of every 100,000 people in Bulgaria in 2023, 3.0 times the EU rate of 300.", t)
        self.assertIn("37% of people aged 15 and over", ph.smoking_text({("smokers_T", "BG"): s(("2023", 37.0))}))


class Watch(unittest.TestCase):
    def test_pages(self):
        def pages(code):
            return [p for prefix, p in wr.PAGES if code.startswith(prefix)]
        self.assertEqual(set(pages("isoc_ec_ib20")), {"/life-online/"})
        self.assertEqual(set(pages("isoc_e_aits")), {"/innovation-and-ai/"})
        self.assertIn("/births-and-families/", pages("demo_find"))


if __name__ == "__main__":
    unittest.main()
