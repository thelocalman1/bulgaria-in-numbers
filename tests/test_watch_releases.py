"""Tests for the release watcher. All feed and page content here is SYNTHETIC."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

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


class WatchTest(unittest.TestCase):
    def getter(self, url):
        return {"https://ex/a": PAGE_A, "https://ex/b": PAGE_B, w.NSI_FEED: RSS}.get(url, ATOM)

    def test_collect(self):
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        text = "\n".join(w.collect({"https://nsi/seen"}, now=now, getter=self.getter, pause=0))
        self.assertIn("[Test news A](https://ex/a) · data: `une_rt_m` · **on the site:** /unemployment/", text)
        self.assertIn("> Lowest in Romania (1.0%) and Bulgaria (2.0%).", text)
        self.assertIn("only in the release's tables", text)
        self.assertNotIn("Old news", text)
        self.assertNotIn("Estonia", text)
        self.assertIn("**on the site:** /inflation/", text)
        self.assertIn("**not on the site yet**", text)
        self.assertNotIn("Seen before", text)

    def test_nothing_new(self):
        now = datetime(2027, 3, 1, tzinfo=timezone.utc)
        self.assertEqual(w.collect(set(), now=now, getter=self.getter, pause=0), [])


if __name__ == "__main__":
    unittest.main()
