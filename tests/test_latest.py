"""Latest feed: new periods add one row each, nothing is added twice, the basket at most weekly."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import log_updates as lu  # noqa: E402


class LatestLogTest(unittest.TestCase):
    def test_status_notes_do_not_make_a_new_period(self):
        self.assertEqual(lu.period_key("Annual inflation, November 2026, flash estimate"),
                         "Annual inflation, November 2026")
        self.assertEqual(lu.period_key("Average monthly wage before tax, July to September 2026, provisional"),
                         "Average monthly wage before tax, July to September 2026")

    def test_second_run_adds_nothing(self):
        first = lu.new_rows([])
        self.assertTrue(first)
        for r in first:
            with self.subTest(slug=r["slug"]):
                self.assertTrue(r["text"])
                self.assertTrue(r["source"])
                self.assertTrue(r["path"].startswith("/"))
        self.assertEqual(lu.new_rows(first), [])

    def test_basket_waits_a_week(self):
        rows = [r for r in lu.new_rows([]) if r["slug"] == "shopping-basket"]
        if not rows:
            self.skipTest("no basket data")
        old = dict(rows[0], period="older day", date=rows[0]["date"])
        self.assertFalse([r for r in lu.new_rows([old]) if r["slug"] == "shopping-basket"])


if __name__ == "__main__":
    unittest.main()
