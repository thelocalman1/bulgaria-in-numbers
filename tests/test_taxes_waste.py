"""Wording on the taxes and waste pages. The values are SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import page_health as ph  # noqa: E402
import page_taxes as pt  # noqa: E402
import page_waste as pw  # noqa: E402


def s(*pairs):
    return [{"period": p, "value": v, "status": ""} for p, v in pairs]


class Wording(unittest.TestCase):
    def test_taxes(self):
        lead, rest = pt.sentences({("total", "BG"): s(("2015", 28.0), ("2025", 30.0)),
                                   ("total", "EU27_2020"): s(("2025", 40.0)), ("vat", "BG"): s(("2025", 9.0))})
        self.assertIn("30.0% of the country's GDP in 2025, compared with 40.0% across the EU.", lead)
        self.assertIn("Ten years earlier, in 2015, it was 28.0%.", rest)
        self.assertIn("VAT alone brought in 9.0% of GDP, or 30% of the total.", rest)

    def test_waste(self):
        lead, rest = pw.sentences({(pw.RATE, "BG"): s(("2020", 35.0), ("2024", 21.0)),
                                   (pw.WASTE, "BG"): s(("2024", 496.0)), (pw.LANDFILL, "BG"): s(("2024", 213.0))})
        self.assertTrue(lead.startswith("In 2024, 21.0% of municipal waste in Bulgaria was recycled"))
        self.assertIn("The highest rate on record was 35.0%, in 2020.", rest)
        self.assertIn("Each person in Bulgaria accounted for 496 kg of municipal waste in 2024, "
                      "of which 213 kg went to landfill.", rest)

    def test_hospital_stays_per_100(self):
        t = ph.hospital_text({("hospital_stays", "BG"): s(("2024", 34900.0)), ("hospital_days", "BG"): s(("2024", 5.0))})
        self.assertIn("there were 34.9 hospital stays", t)
        self.assertIn("The average stay lasted 5.0 days.", t)


if __name__ == "__main__":
    unittest.main()
