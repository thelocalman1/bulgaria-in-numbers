"""Temporary protection and renewables in all energy: wording. The figures are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import protection  # noqa: E402
import renewable_energy as ren  # noqa: E402


def series(**kw):
    return {(k, g): [{"period": p, "value": v, "status": s} for p, v, s in rows]
            for k, by in kw.items() for g, rows in by.items()}


class Protection(unittest.TestCase):
    def test_uses_the_newest_month_shared_with_the_eu(self):
        two = lambda a, b: [("2025-10", a, ""), ("2026-10", b, "")]  # noqa: E731
        by = series(people={"BG": two(90, 100) + [("2026-11", 999, "")], "EU27_2020": two(1, 1)},
                    ukrainians={"BG": two(80, 95), "EU27_2020": two(1, 1)},
                    rate={"BG": two(10, 12), "EU27_2020": [("2026-10", 9.7, "e")]})
        lead, rest = protection.sentences(by)
        self.assertIn("October 2026, 100 people", lead)
        text = " ".join(rest)
        self.assertIn("95.0% of them", text)
        self.assertIn("9.7 in the EU (estimate)", text)
        self.assertIn("grown by 10", text)


class Renewables(unittest.TestCase):
    def test_sentences(self):
        by = series(**{k: {"BG": [("2015", 10, ""), ("2025", 20, "")], "EU27_2020": [("2015", 11, ""), ("2025", 25, "")]}
                       for k, _n in ren.PARTS})
        lead, rest = ren.sentences(by)
        self.assertIn("20.0% of all the energy used in Bulgaria in 2025, compared with 25.0% in the EU", lead)
        self.assertIn("In 2015 it was 10.0% in Bulgaria and 11.0% in the EU.", rest[-1])


if __name__ == "__main__":
    unittest.main()
