"""The posting plan: what is suggested on a given day, and that nothing is suggested twice."""
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import post_plan as pp  # noqa: E402


def poster(slug, words="Highest in the EU", kind="ranking", big="6.0%", title="Inflation across the EU, 2026", path="/inflation/"):
    return {"slug": slug, "path": path, "kind": kind, "title": title, "words": words, "big": big, "small": "Bulgaria", "source": "Eurostat", "credit": "Eurostat", "svg": "", "label": ""}


def item(ident, tier, score=1, start="", until="", path="", topic=""):
    return {"id": ident, "slug": ident, "tier": tier, "score": score, "from": start, "until": until, "path": path or f"/{ident}/",
            "topic": topic, "text": ident, "title": ident, "images": [ident], "why": ""}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PickTest(unittest.TestCase):
    def run_js(self, call, items, log=(), day="2027-01-05", ahead=()):
        code = f"const p=require({json.dumps(str(pp.JS))}),d={json.dumps({'items': items, 'ahead': list(ahead)})},l={json.dumps(list(log))};" \
               f"console.log(JSON.stringify(p.{call}(d,l,{json.dumps(day)})))"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)

    def pick(self, *a, **k):
        x = self.run_js("pick", *a, **k)
        return x and x["id"]

    def test_order(self):
        items = [item("old", 4, 9), item("page", 3, 9, "2027-01-04", "2027-01-13"), item("figure", 2, 9, "2027-01-04", "2027-01-07"),
                 item("article", 1, 7, "2027-01-04", "2027-01-09"), item("big", 0, 1, "2027-01-04", "2027-01-07")]
        log, seen = [], []
        for _ in items:
            seen.append(self.pick(items, log))
            log.append({"id": seen[-1], "slug": seen[-1], "path": f"/{seen[-1]}/", "topic": "", "day": "2027-01-05", "did": "done"})
        self.assertEqual(seen, ["big", "article", "figure", "page", "old"])
        self.assertIsNone(self.pick(items, log))
        self.assertEqual(self.pick(items, day="2027-01-20"), "old")

    def test_rests_pages_and_changes_topic(self):
        items = [item("a1", 4, 6, path="/a/", topic="t"), item("a2", 4, 5, path="/a/", topic="t"), item("b", 4, 4, topic="t"),
                 item("c", 4, 3, topic="u")]
        log = [{"id": "a1", "slug": "a1", "path": "/a/", "topic": "t", "day": "2027-01-04", "did": "done"}]
        self.assertEqual(self.pick(items, log), "c")
        self.assertEqual(self.pick(items[:3], log), "b")
        self.assertEqual(self.pick(items[:2], log, day="2027-02-05"), "a2")
        self.assertIsNone(self.pick(items[:1], log, day="2027-02-05"))

    def test_skip_moves_to_another_page(self):
        items = [item("a1", 4, 6, path="/a/"), item("a2", 4, 5, path="/a/"), item("b", 4, 4)]
        log = [{"id": "a1", "slug": "a1", "path": "/a/", "topic": "", "day": "2027-01-05", "did": "skip"}]
        self.assertEqual(self.pick(items, log), "b")

    def test_waits_for_a_release(self):
        ahead = [{"day": "2027-01-07", "kind": "figure", "path": "/a/", "text": "Unemployment"}]
        self.assertEqual(self.pick([item("a", 4, 6), item("b", 4, 4)], ahead=ahead), "b")

    def test_week_has_five_weekdays(self):
        items = [item(f"x{i}", 4, i) for i in range(9)]
        w = self.run_js("week", items, day="2027-01-07", ahead=[{"day": "2027-01-11", "kind": "figure", "path": "/z/", "text": "New"}])
        self.assertEqual([x["day"] for x in w], ["2027-01-08", "2027-01-11", "2027-01-12", "2027-01-13", "2027-01-14"])
        self.assertEqual([x["text"] for x in w], ["x8", "New", "x7", "x6", "x5"])

    def test_scheduled_days_are_kept_and_not_suggested_again(self):
        items = [item(f"x{i}", 4, i) for i in range(9)]
        log = [{"id": "x7", "slug": "x7", "path": "/x7/", "topic": "", "day": "2027-01-08", "did": "done"}]
        w = self.run_js("week", items, log, day="2027-01-05")
        self.assertEqual([(x["kind"], x["text"]) for x in w], [("pick", "x8"), ("pick", "x6"), ("done", "x7"), ("pick", "x5"), ("pick", "x4")])


class ListTest(unittest.TestCase):
    def test_score_prefers_records(self):
        order = [poster("a"), poster("b", "Second lowest in the EU"), poster("c", "Third highest in the EU"),
                 poster("d", "12th highest in the EU"), poster("e", "Second highest of 4 countries", "bars")]
        got = [pp.score(p, 2026) for p in order]
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertGreater(pp.score(order[0], 2026), pp.score(poster("old", title="Smokers across the EU, 2020"), 2026))

    def test_new_figure_uses_a_picture_that_shows_it(self):
        row = {"date": "2027-01-19", "slug": "inflation", "path": "/inflation/", "figure": "6.0%", "label": "Annual inflation, December 2026", "text": "Prices rose."}
        pages = {"/inflation/": [poster("core", big="4.8%"), poster("inflation-eu", "Second highest in the EU"), poster("inflation-headline", "Annual", "figure")]}
        got = [x for x in pp.candidates(pages, [], [row], [], date(2027, 1, 20)) if x["tier"] < 4]
        self.assertEqual([(x["tier"], x["slug"], x["id"]) for x in got], [(0, "inflation-eu", "inflation:2027-01-19")])
        self.assertIn("#Inflation", got[0]["text"])
        self.assertEqual([x for x in pp.candidates(pages, [], [row], [], date(2027, 1, 23)) if x["tier"] < 4], [])

    def test_releases_ahead_leave_out_estimates(self):
        got = pp.ahead([("2027-01-01", "Twenty years")], pp.calendar(), date(2026, 12, 31))
        self.assertEqual([(x["day"], x["kind"]) for x in got][:2], [("2027-01-01", "article"), ("2027-01-07", "figure")])
        self.assertFalse([x for x in got if "flash" in x["text"].lower()])


if __name__ == "__main__":
    unittest.main()
