"""List new Eurostat and NSI releases that concern Bulgaria.

Reads Eurostat's Atom feeds (news articles and euro indicators) and NSI's press
release RSS feed, keeps items from the last few days, and for each Eurostat item
opens the page to find the sentences that name Bulgaria and the source datasets.
NSI items are all about Bulgaria, so every new one is listed.

Writes a Markdown list to the path given as the first argument (nothing is
written when there is nothing new). Items whose link appears in the text file
given as the second argument (bodies of earlier alert issues) are skipped, so a
release is reported once. No figures are published from here; this only alerts.
"""
import html
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
DAYS_BACK = 4

_ES = ("https://ec.europa.eu/eurostat/en/search?p_p_id=estatsearchportlet_WAR_estatsearchportlet"
       "&p_p_lifecycle=2&p_p_state=maximized&p_p_mode=view&p_p_resource_id=atom"
       "&_estatsearchportlet_WAR_estatsearchportlet_collection=")
EUROSTAT_FEEDS = [("Eurostat news", _ES + "CAT_EURNEW"),
                  ("Euro indicators", _ES + "CAT_PREREL")]
NSI_FEED = "https://www.nsi.bg/en/pressreleases.xml"

# Dataset code prefixes that feed an existing page, so the alert can say where it fits.
PAGES = [
    ("prc_hicp", "/inflation/"), ("teicp", "/inflation/"),
    ("une_", "/unemployment/"), ("ei_lmhr", "/unemployment/"),
    ("earn_mw", "/wages/"), ("nama_10_fte", "/wages/"), ("earn_", "/wages/"),
    ("demo_", "/population/"), ("tps000", "/population/"),
    ("prc_ppp", "/gdp-per-person/"), ("nama_10_pc", "/gdp-per-person/"),
    ("hsw_", "/analysis/plant-explosions-bulgaria/"),
]
NSI_PAGES = [
    ("inflation and consumer price", "/inflation/"),
    ("wages", "/wages/"), ("unemploy", "/unemployment/"),
    ("labour force", "/unemployment/"),
    ("population", "/population/"),
]

ATOM = "{http://www.w3.org/2005/Atom}"


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"retry {url}: {e}")
            time.sleep(5 * (i + 1))


def parse_atom(text):
    out = []
    for e in ET.fromstring(text).iter(ATOM + "entry"):
        link = e.find(ATOM + "link").get("href")
        out.append({"title": (e.findtext(ATOM + "title") or "").strip(), "link": link,
                    "date": datetime.fromisoformat(e.findtext(ATOM + "published").replace("Z", "+00:00"))})
    return out


def parse_rss(text):
    out = []
    for it in ET.fromstring(text).iter("item"):
        out.append({"title": (it.findtext("title") or "").strip(),
                    "link": (it.findtext("link") or "").strip(),
                    "summary": html.unescape(it.findtext("description") or "").strip(),
                    "date": parsedate_to_datetime(it.findtext("pubDate"))})
    return out


def page_facts(page_html):
    """Sentences naming Bulgaria (outside tables), whether BG is in a table, dataset codes."""
    datasets = []
    for code in re.findall(r"Source dataset:\s*(?:<[^>]+>\s*)*([a-z][a-z0-9_]+)", page_html):
        if code not in datasets:
            datasets.append(code)
    in_table = any("Bulgaria" in t for t in re.findall(r"<table.*?</table>", page_html, re.S | re.I))
    body = re.sub(r"<table.*?</table>", " ", page_html, flags=re.S | re.I)
    body = re.sub(r"<(script|style).*?</\1>", " ", body, flags=re.S | re.I)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    body = re.sub(r"\s+", " ", body)
    sentences = []
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", body):
        s = s.strip()
        # Skip boilerplate such as "The euro area includes Belgium, Bulgaria, Germany, ..."
        if "Bulgaria" in s and len(s) < 600 and s.count(",") < 8 and s not in sentences:
            sentences.append(s)
    return sentences, in_table, datasets


def fits(datasets):
    pages = []
    for code in datasets:
        for prefix, page in PAGES:
            if code.startswith(prefix) and page not in pages:
                pages.append(page)
                break
    return pages


def nsi_fits(title):
    t = title.lower()
    return [p for k, p in NSI_PAGES if k in t][:1]


def status(pages):
    if pages:
        return " · **on the site:** " + ", ".join(pages) + " (updates automatically)"
    return " · **not on the site yet**"


def fmt_date(d):
    return d.astimezone(timezone(timedelta(hours=2))).strftime("%d %b")


def collect(seen, now=None, getter=fetch, pause=2.0):
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=DAYS_BACK)
    lines = []
    for name, url in EUROSTAT_FEEDS:
        items = [i for i in parse_atom(getter(url)) if i["date"] >= since and i["link"] not in seen]
        found = []
        for it in sorted(items, key=lambda i: i["date"]):
            time.sleep(pause)  # Eurostat slows down fast callers
            sentences, in_table, datasets = page_facts(getter(it["link"]))
            if not sentences and not in_table:
                continue
            line = f"- {fmt_date(it['date'])}: [{it['title']}]({it['link']})"
            if datasets:
                line += " · data: " + ", ".join(f"`{d}`" for d in datasets)
            line += status(fits(datasets))
            if sentences:
                for s in sentences[:2]:
                    line += f"\n  > {s}"
            else:
                line += "\n  > Bulgaria appears only in the release's tables."
            found.append(line)
        if found:
            lines += [f"### {name}", ""] + found + [""]
    found = []
    for it in sorted(parse_rss(getter(NSI_FEED)), key=lambda i: i["date"]):
        if it["date"] < since or it["link"] in seen:
            continue
        line = f"- {fmt_date(it['date'])}: [{it['title']}]({it['link']})"
        line += status(nsi_fits(it["title"]))
        if it["summary"]:
            line += f"\n  > {it['summary']}"
        found.append(line)
    if found:
        lines += ["### NSI", ""] + found + [""]
    return lines


def main():
    out = sys.argv[1]
    seen_text = open(sys.argv[2], encoding="utf-8").read() if len(sys.argv) > 2 else ""
    seen = set(re.findall(r"\((https?://[^)\s]+)\)", seen_text))
    lines = collect(seen)
    if not lines:
        print("Nothing new about Bulgaria.")
        return
    body = ["New official releases that mention Bulgaria. \"On the site\" means the daily "
            "pipeline already picks this data up by itself. \"Not on the site yet\" means it "
            "could become a new page, a line on an existing page or an article. Nothing here "
            "is published automatically.", ""]
    body += lines
    text = "\n".join(body)
    open(out, "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    main()
