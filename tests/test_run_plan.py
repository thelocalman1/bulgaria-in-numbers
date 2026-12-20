"""Tests for the run planner (which sources each workflow run checks). Calendar, hits and
table-of-contents content here is SYNTHETIC."""
import re
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import run_plan as rp  # noqa: E402

NOW = datetime(2026, 12, 17, 12, 30, tzinfo=timezone.utc)  # 14:30 in Sofia, a Thursday
TODAY = "2026-12-17"
CAL = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;TZID=Europe/Sofia:20261217T120000
SUMMARY:Eurostat: HICP inflation\\, all EU countries\\, November 2026
END:VEVENT
BEGIN:VEVENT
DTSTART;TZID=Europe/Sofia:20261217T160000
SUMMARY:NSI: Average wage\\, Q3 2026
END:VEVENT
BEGIN:VEVENT
DTSTART;TZID=Europe/Sofia:20261210T110000
SUMMARY:NSI: Inflation\\, November 2026
END:VEVENT
END:VCALENDAR"""
TOC = ('"title"\t"code"\t"type"\t"last update of data"\t"last table structure change"\n'
       '"Unemployment"\t"une_rt_m"\t"dataset"\t"17.12.2026"\t"01.01.2026"\n'
       '"Industry"\t"sts_inpr_m"\t"dataset"\t"02.12.2026"\t"01.01.2026"\n')


def run(event="schedule", state=None, cal=CAL, hits=(), toc=None, scripts=None, now=NOW):
    state = {"full_check": TODAY} if state is None else state
    toc = rp.parse_toc(TOC) if toc is None else toc
    return rp.plan(event, now, state, cal, list(hits), toc, scripts)


class PlanTest(unittest.TestCase):
    def test_first_run_of_the_day_checks_everything(self):
        p = run(state={"full_check": "2026-12-16"})
        self.assertTrue(p["full"])
        self.assertEqual(set(p["due"]), set(rp.BY_ID))

    def test_later_runs_check_only_sources_with_a_reason(self):
        p = run()
        self.assertFalse(p["full"])
        due = p["due"]
        # calendar: Eurostat HICP release started at 12:00 Sofia
        for sid in ("inflation", "inflationeu", "food", "euro"):
            self.assertIn("calendar", due[sid])
        # the wage release at 16:00 has not started yet; NSI inflation was a week ago
        self.assertNotIn("wages", due)
        self.assertNotIn("cpi", due)
        # Eurostat table of contents: une_rt_m updated today, sts_inpr_m two weeks ago
        self.assertIn("une_rt_m", due["unemployment"])
        self.assertNotIn("industry", due)
        # Thursday is a weekly fuel check day; daily-only sources wait for tomorrow
        self.assertIn("fuel", due)
        self.assertIn("basket", due)
        self.assertNotIn("photos", due)
        self.assertNotIn("migration", due)

    def test_release_watch_hits(self):
        hits = [{"day": TODAY, "feed": "NSI", "title": "Industrial production - October 2026",
                 "pages": ["/industrial-production/"]},
                {"day": "2026-12-01", "feed": "NSI", "title": "Old", "pages": ["/migration/"]}]
        due = run(hits=hits)["due"]
        self.assertIn("release watch", due["industrynsi"])
        self.assertNotIn("industry", due)  # Eurostat source, the NSI hit is not its release
        self.assertNotIn("migration", due)

    def test_failed_source_is_retried_the_same_day_only(self):
        self.assertIn("retrying", run(state={"full_check": TODAY, "failed": {"cpi": TODAY}})["due"]["cpi"])
        self.assertNotIn("cpi", run(state={"full_check": TODAY, "failed": {"cpi": "2026-12-16"}})["due"])

    def test_unreadable_toc_checks_eurostat_sources_anyway(self):
        p = rp.plan("schedule", NOW, {"full_check": TODAY}, "", [], None, None)
        self.assertIn("industry", p["due"])
        self.assertNotIn("industrynsi", p["due"])
        self.assertTrue(p["notes"])

    def test_push_checks_only_changed_fetch_scripts(self):
        self.assertEqual(set(run("push", scripts={"scripts/fetch_trade.py", "scripts/page_trade.py"})["due"]),
                         {"trade"})
        self.assertEqual(run("push", scripts={"scripts/home.py", "data/x.csv"})["due"], {})
        self.assertEqual(set(run("push", scripts={"inbox/minfin/b.pdf"})["due"]), {"minfin"})
        self.assertEqual(set(run("push", scripts={"scripts/eurostat.py"})["due"]), set(rp.BY_ID))
        self.assertEqual(set(run("push", scripts=None)["due"]), set(rp.BY_ID))

    def test_manual_run_checks_everything(self):
        p = run("workflow_dispatch")
        self.assertTrue(p["full"])
        self.assertEqual(set(p["due"]), set(rp.BY_ID))


class RecordTest(unittest.TestCase):
    def test_record(self):
        today = date(2026, 12, 17)
        steps = {"cpi": {"outcome": "failure"}, "wages": {"outcome": "success"}}
        state = {"failed": {"wages": TODAY, "old": "2026-12-01"}}
        new = rp.record(state, ["cpi", "wages"], steps, True, today)
        self.assertEqual(new["failed"], {"cpi": TODAY})
        self.assertEqual(new["full_check"], TODAY)

    def test_cut_short_full_check_is_redone(self):
        new = rp.record({}, ["inflation", "cpi"], {"inflation": {"outcome": "failure"},
                                                   "cpi": {"outcome": "skipped"}}, True, date(2026, 12, 17))
        self.assertNotIn("full_check", new)
        self.assertEqual(set(new["failed"]), {"inflation", "cpi"})


class WorkflowTest(unittest.TestCase):
    """Every fetch step must be in the planner and gated by it, or minutes are wasted (an
    ungated step runs every time) or data goes stale (a gated step the planner never names)."""

    def test_fetch_steps_match_sources(self):
        text = rp.WORKFLOW.read_text()
        gated = set(re.findall(r"if: contains\(steps\.plan\.outputs\.due, ' (\w+) '\)", text))
        self.assertEqual(gated, set(rp.BY_ID))
        for block in re.split(r"\n      - ", text):
            if re.search(r"python scripts/(fetch_\w+|commons_photo|read_\w+_inbox)\.py", block):
                sid = re.search(r"\n\s+id: (\w+)", block)
                self.assertTrue(sid and sid.group(1) in rp.BY_ID, block[:80])
                self.assertIn(rp.BY_ID[sid.group(1)].script, block)


if __name__ == "__main__":
    unittest.main()
