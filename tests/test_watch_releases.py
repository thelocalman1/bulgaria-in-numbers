"""Tests for the release watcher. All feed and page content here is SYNTHETIC."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import watch_releases as w  # noqa: E402

ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Test news A</title><link rel="alternate" href="https://ex/a"/>
<published>2026-12-15T10:00:00Z</published></entry>
<entry><title>Test news B</title><link rel="alternate" href="https://ex/b"/>
<published>2026-12-14T10:00:00Z</published></entry>
<entry><title>Old news</title><link rel="alternate" href="https://ex/old"/>
<published>2026-11-01T10:00:00Z</published></entry>
</feed>"""
PAGE_A = """<p>The euro area includes Belgium, Bulgaria, Germany, Estonia, Ireland, Greece, Spain, France, Croatia and Italy.</p>
<p>In 2026, 10.0% did X. Lowest in Romania (1.0%) and Bulgaria (2.0%).</p>
<p>Source dataset: <a href="x">une_rt_m</a></p><p>Other text.</p>"""
PAGE_B = """<p>No country named here.</p><table><tr><td>Bulgaria</td><td>1.0</td></tr></table>"""
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Inflation and Consumer Price Indices - November 2026</title>
<link>https://nsi/x</link><description>Annual inflation was 9.9%.</description>
<pubDate>Tue, 15 Dec 2026 11:00:00 +0200</pubDate></item>
<item><title>Seen before</title><link>https://nsi/seen</link><description></description>
<pubDate>Tue, 15 Dec 2026 11:00:00 +0200</pubDate></item>
</channel></rss>"""


LINKS_OLD = '<a href="/bg/stats/view/2/1/">Януари</a>'
LINKS_NEW = LINKS_OLD + '<a href="/bg/stats/view/2/2/">Февруари</a>'
EMPTY_RSS = '<?xml version="1.0"?><rss><channel></channel></rss>'


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.pages = {"https://ex/a": PAGE_A, "https://ex/b": PAGE_B, w.NSI_FEED: RSS,
                      w.LINK_PAGES[0][1]: LINKS_OLD}

    def getter(self, url):
        if url in self.pages:
            return self.pages[url]
        if url in [u for _, u, _ in w.OTHER_FEEDS]:
            return EMPTY_RSS
        if url == w.LINK_PAGES[1][1]:
            raise OSError("down")
        return ATOM

    def run_once(self, state, now=datetime(2026, 12, 15, 12, tzinfo=timezone.utc)):
        lines, new = w.collect(state, now=now, getter=self.getter, pause=0)
        return "\n".join(lines), new

    def test_collect(self):
        state = {"NSI": ["Seen before https://nsi/seen"]}
        text, new = self.run_once(state)
        self.assertIn("[Test news A](https://ex/a) · data: `une_rt_m` · **related page:** /unemployment/", text)
        self.assertIn("> Lowest in Romania (1.0%) and Bulgaria (2.0%).", text)
        self.assertIn("only in the release's tables", text)
        self.assertNotIn("Old news", text)
        self.assertNotIn("Estonia", text)
        self.assertIn("**related page:** /inflation/", text)
        self.assertIn("**not on the site yet**", text)
        self.assertNotIn("Seen before", text)
        self.assertIn("Could not read on this run: KEVR", text)
        self.assertNotIn("NSI calendar", text)
        # first look at a page without a feed reports nothing, the second reports new links
        self.assertNotIn("Monthly bulletin", text)
        self.pages[w.LINK_PAGES[0][1]] = LINKS_NEW
        text2, _ = self.run_once(new)
        self.assertIn("[Monthly bulletin: Февруари](https://www.az.government.bg/bg/stats/view/2/2/)", text2)
        self.assertNotIn("Януари", text2)
        self.assertNotIn("Test news A", text2)  # reported once

    def test_news_on_one_group_of_goods_goes_to_its_page(self):
        self.assertEqual(w.fits(["prc_hicp_minr"], "Evolution of fuel prices in November 2026"), ["/fuel-prices/"])
        self.assertEqual(w.fits(["prc_hicp_minr"], "Annual inflation up to 2.4%"), ["/inflation/"])
        self.assertEqual(w.fits(["nrg_pc_204"], "Fuel mix"), ["/electricity-prices/"])
        line = w.item_line(None, "T", "https://ex/a", ["/fuel-prices/"])
        rec = w.hit_record("Eurostat news", line, datetime(2026, 12, 22, tzinfo=timezone.utc))
        self.assertEqual(rec["pages"], ["/fuel-prices/"])

    def test_nothing_new(self):
        text, _ = self.run_once({}, now=datetime(2027, 3, 1, tzinfo=timezone.utc))
        self.assertEqual(text, "")

    def test_nsi_down_uses_calendar(self):
        def getter(url):
            if url == w.NSI_FEED:
                raise OSError("HTTP Error 522")
            return self.getter(url)
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        lines, new = w.collect({"NSI": ["kept"]}, now=now, getter=getter, pause=0)
        text = "\n".join(lines)
        self.assertIn("### NSI calendar", text)
        self.assertIn("Inflation, November 2026, full release · due per NSI's release calendar", text)
        self.assertIn("Could not read on this run: NSI", text)
        self.assertEqual(new["NSI"], ["kept"])  # NSI items are still reported once it is back
        lines2, _ = w.collect(new, now=now, getter=getter, pause=0)
        self.assertNotIn("due per NSI's release calendar", "\n".join(lines2))  # once only

    def test_x_posts_are_mailed_once_with_the_text_in_the_link(self):
        text = "Prices rose 6.0% & more.\n\n#Bulgaria #Euro\n\nhttps://bulgariainnumbers.eu/inflation/"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x_drafts.json")
            self.assertEqual(w.x_posts({}, path), [])
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"id": "old", "text": "Old."}, {"id": "new", "text": text, "graph": "https://ex/g.png"}], f)
            state = {"x_mailed": ["old"]}
            md = "\n".join(w.x_posts(state, path))
            url = md.split("[Post on X](")[1].split(")**")[0]
            self.assertEqual(parse_qs(urlsplit(url).query)["text"], [text])
            self.assertIn("**[Open the graph](https://ex/g.png)**", md)
            self.assertNotIn("Old.", md)
            self.assertEqual(w.x_posts(state, path), [])

    def test_email_puts_tasks_first_in_plain_words(self):
        lines = w.collect({"NSI": ["Seen before https://nsi/seen"]}, now=datetime(2026, 12, 15, 12, tzinfo=timezone.utc),
                          getter=self.getter, pause=0)[0]
        subject, body = w.write_email(["> Hi.", "", "**[Post on X](https://x.com/x)**", ""],
                                      ["**IBEX:** add the file."], [], lines, "Dec 22")
        self.assertTrue(subject.startswith("Bulgaria in Numbers, Dec 22: 1 X post to publish, 1 file task"))
        self.assertLess(body.index("## Publish on X"), body.index("## News on topics"))
        self.assertIn("[/unemployment/](https://bulgariainnumbers.eu/unemployment/)", body)
        for jargon in ("une_rt_m", "Could not read", "pipeline", "related page"):
            self.assertNotIn(jargon, body)
        subject, body = w.write_email([], [], [], [x for x in lines if "/unemployment/" in x], "Dec 22")
        self.assertIn("nothing to do", subject)
        self.assertIn("**To do today:** nothing.", body)


if __name__ == "__main__":
    unittest.main()
