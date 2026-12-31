"""Latest feed: new periods add one row each, nothing is added twice, the basket at most weekly."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import latest  # noqa: E402
import log_updates as lu  # noqa: E402
import support  # noqa: E402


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

    def test_revision_adds_one_row(self):
        first = [r for r in lu.new_rows([]) if r["slug"] not in lu.NO_REVISIONS and r["slug"] != "inflation-nsi-cpi"]
        if not first:
            self.skipTest("no data")
        old = dict(first[0], figure="999")
        rows = [r for r in lu.new_rows([old]) if r["slug"] == old["slug"]]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["period"].endswith(lu.REVISED))
        self.assertIn("revised this figure from 999", rows[0]["text"])
        self.assertEqual([r for r in lu.new_rows([old, rows[0]]) if r["slug"] == old["slug"]], [])

    def test_estimate_turning_final_adds_one_row(self):
        first = [r for r in lu.new_rows([]) if r["slug"] not in lu.NO_REVISIONS
                 and r["slug"] != "inflation-nsi-cpi" and not r["label"].endswith(lu.PRELIMINARY)]
        if not first:
            self.skipTest("no final figures")
        old = dict(first[0], label=first[0]["label"] + ", flash estimate")
        rows = [r for r in lu.new_rows([old]) if r["slug"] == old["slug"]]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["period"].endswith(lu.FINAL))
        self.assertEqual([r for r in lu.new_rows([old, rows[0]]) if r["slug"] == old["slug"]], [])


class PagesTest(unittest.TestCase):
    def test_every_entry_is_on_exactly_one_page(self):
        items = [f"<li>entry {i};</li>" for i in range(30)]
        files = latest.list_pages(lambda t, d, p, b: b, "/latest/", "Latest", "", "INTRO", items, "", ("c", "l"))
        self.assertEqual(list(files), ["latest/index.html", "latest/page/2/index.html", "latest/page/3/index.html"])
        together = "".join(files.values())
        for i in range(30):
            self.assertEqual(together.count(f"entry {i};"), 1)
        self.assertEqual(together.count("INTRO"), 1)

    def test_pager(self):
        self.assertEqual(latest.pager("/latest/", 1, 1), "")
        first, mid = latest.pager("/latest/", 1, 9), latest.pager("/latest/", 5, 9)
        self.assertNotIn("Newer", first)
        self.assertIn('rel="next" href="/latest/page/2/"', first)
        self.assertEqual(mid.count("pg-gap"), 2)
        self.assertNotIn("Older", latest.pager("/latest/", 9, 9))
        # A gap of a single page shows its number instead of dots.
        self.assertIn('href="/latest/page/2/"', latest.pager("/latest/", 4, 9))

    def test_support_note_only_on_site_pages(self):
        self.assertIn("/support/", support.note("/contact/"))
        self.assertEqual(support.note("/inflation/"), "")
        self.assertEqual(support.note("/contact/sent/"), "")


if __name__ == "__main__":
    unittest.main()
