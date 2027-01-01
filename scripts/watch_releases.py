"""List new official releases that concern Bulgaria.

Sources: Eurostat (news articles and euro indicators, each page opened to find the
sentences that name Bulgaria and the source datasets), NSI press releases, BNB
statistics, the ECB and the European Commission (kept only when the title or
summary names Bulgaria), and the news or bulletin pages of the Employment Agency
and the energy regulator KEVR (pages without a feed: new links are reported).

Usage: watch_releases.py OUT.md STATE.json
Writes the email to OUT.md and its subject to OUT.md.title (nothing when there is nothing new), and the keys
of every item seen to STATE.json, so a release is reported once. A source that
fails is named in the run's log and does not stop the others; it is tried again
on the next run (three a day). If NSI's site is down, the NSI releases that the official
calendar listed as due are reported instead, marked as not confirmed. No figures
are published from here; this only alerts. The same email carries the ready-made X posts that
social_post.py saved (data/social/x_drafts.json).
"""
import csv
import json
import html
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import page_check
import run_plan

UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
DAYS_BACK = 4

_ES = ("https://ec.europa.eu/eurostat/en/search?p_p_id=estatsearchportlet_WAR_estatsearchportlet"
       "&p_p_lifecycle=2&p_p_state=maximized&p_p_mode=view&p_p_resource_id=atom"
       "&_estatsearchportlet_WAR_estatsearchportlet_collection=")
EUROSTAT_FEEDS = [("Eurostat news", _ES + "CAT_EURNEW"),
                  ("Euro indicators", _ES + "CAT_PREREL")]
NSI_FEED = "https://www.nsi.bg/en/pressreleases.xml"
# Official release dates (from the NSI and Eurostat calendars, Dec 2026 to Dec 2027).
# Used only when NSI's site cannot be reached, to say which NSI releases were due.
CALENDAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "releases", "calendar.ics")

# (name, feed URL, keep only items whose title or summary names Bulgaria)
OTHER_FEEDS = [
    ("BNB statistics", "https://www.bnb.bg/AboutUs/PressOffice/PORSS/index.htm"
     "?getRSS=1&lang=EN&dRubric=Statistics&cat=2", False),
    ("ECB press", "https://www.ecb.europa.eu/rss/press.html", True),
    ("ECB statistical releases", "https://www.ecb.europa.eu/rss/statpress.html", True),
    ("European Commission press corner",
     "https://ec.europa.eu/commission/presscorner/api/rss?language=en&pagesize=100", True),
]
# Pages without a feed: (name, page URL, regex for item links, label prefix)
LINK_PAGES = [
    ("Employment Agency monthly bulletins (BG)", "https://www.az.government.bg/stats/2/",
     r"/bg/stats/view/2/\d+/", "Monthly bulletin: "),
    ("KEVR energy regulator news (BG)", "https://www.dker.bg/novini",
     r"/news/\d+/\d+/[^\"'#?]+\.html", ""),
]
BG_WORDS = re.compile(r"Bulgari|България|българ", re.I)
LINK_CAP = 10

# Dataset code prefixes that feed an existing page, so the alert can say where it fits.
PAGES = [
    ("prc_hicp", "/inflation/"), ("teicp", "/inflation/"),
    ("une_", "/unemployment/"), ("ei_lmhr", "/unemployment/"),
    ("earn_mw", "/wages/"), ("nama_10_fte", "/wages/"), ("earn_", "/wages/"),
    ("demo_mlexp", "/health/"), ("demo_minf", "/health/"), ("hlth_", "/health/"),
    ("edat_", "/education/"), ("trng_", "/education/"), ("sdg_04_40", "/education/"), ("tour_", "/tourism/"),
    ("demo_", "/population/"), ("tps000", "/population/"),
    ("sts_inpr", "/industrial-production/"), ("sts_inpp", "/producer-prices/"), ("sts_sepp", "/producer-prices/"),
    ("env_air_gge", "/climate-and-emissions/"), ("sdg_13", "/climate-and-emissions/"), ("nrg_chdd", "/climate-and-emissions/"),
    ("ilc_pw", "/quality-of-life/"), ("sdg_03_11", "/quality-of-life/"), ("sdg_16", "/quality-of-life/"),
    ("sdg_08_40", "/unemployment/"), ("sdg_08_20", "/unemployment/"), ("une_ltu", "/unemployment/"),
    ("ext_lt_intratrd", "/trade-and-investment/"),
    ("ei_bs", "/business-climate/"), ("teibs", "/business-climate/"),
    ("tipsii", "/external-debt-and-reserves/"), ("bop_iip", "/external-debt-and-reserves/"),
    ("isoc_eb", "/innovation-and-ai/"), ("isoc_e_", "/innovation-and-ai/"), ("isoc_ec_e", "/innovation-and-ai/"),
    ("isoc_ec_ib", "/life-online/"), ("isoc_ci_", "/life-online/"), ("isoc_ciegi", "/life-online/"),
    ("isoc_sk", "/life-online/"), ("sdg_04_70", "/life-online/"),
    ("demo_find", "/births-and-families/"), ("demo_nind", "/births-and-families/"),
    ("demo_fasec", "/births-and-families/"), ("sdg_11_52", "/health/"), ("sdg_03_30", "/health/"),
    ("inn_cis", "/innovation-and-ai/"),
    ("jvs_", "/job-vacancies/"), ("tran_sf_rail", "/rail-safety/"),
    ("tran_sf_road", "/road-safety/"), ("sdg_11_40", "/road-safety/"), ("crim_", "/crime/"), ("rail_", "/rail-safety/"),
    ("aact_", "/farm-productivity/"),
    ("namq_10_gdp", "/economic-growth/"), ("nama_10_gdp", "/economic-growth/"), ("namq_10_pe", "/economic-growth/"),
    ("lc_lci", "/labor-costs/"), ("sts_copr", "/construction/"),
    ("prc_ppp", "/gdp-per-person/"), ("nama_10_pc", "/gdp-per-person/"),
    ("hsw_", "/articles/plant-explosions-bulgaria/"),
    ("gov_10a_taxag", "/taxes/"), ("cei_wm", "/waste-and-recycling/"), ("env_ac_cur", "/waste-and-recycling/"),
    ("env_wasmun", "/waste-and-recycling/"),
    ("gov_10", "/government-debt-and-budget/"), ("teina2", "/government-debt-and-budget/"),
    ("nrg_pc_202", "/natural-gas-prices/"), ("nrg_pc_203", "/natural-gas-prices/"), ("nrg_d_hhq", "/natural-gas-prices/"),
    ("nrg_pc_", "/electricity-prices/"), ("nrg_cb_pem", "/electricity-prices/"), ("nrg_ind_ren", "/electricity-prices/"),
    ("migr_asytp", "/migration/"),
    ("ilc_lv", "/housing-conditions/"), ("ilc_mdho", "/housing-conditions/"), ("ilc_mddw", "/housing-conditions/"),
    ("prc_hpi", "/house-prices/"), ("ilc_", "/poverty-and-inequality/"),
    ("nrg_pc_", "/electricity-prices/"), ("spr_exp_pens", "/pensions/"),
]
NSI_PAGES = [
    ("inflation and consumer price", "/inflation/"),
    ("wages", "/wages/"), ("unemploy", "/unemployment/"),
    ("labour force", "/unemployment/"),
    ("migration", "/migration/"),
    ("population", "/population/"),
    ("industrial production", "/industrial-production/"),
    ("business survey", "/business-climate/"), ("producer price", "/producer-prices/"),
    ("trips of bulgarian", "/tourism/"), ("tourist trips", "/tourism/"), ("arrivals of visitors", "/tourism/"),
    ("energy products", "/electricity-prices/"),
    ("job vacanc", "/job-vacancies/"), ("railway", "/rail-safety/"),
    ("road traffic accident", "/road-safety/"), ("crime", "/crime/"),
    ("agricultur", "/farm-productivity/"),
    ("tourism", "/tourism/"), ("accommodation", "/tourism/"),
    ("health", "/health/"), ("education", "/education/"),
    ("house price", "/house-prices/"), ("dwelling", "/house-prices/"),
    ("poverty", "/poverty-and-inequality/"), ("income and living", "/poverty-and-inequality/"),
]
BNB_PAGES = [
    ("balance of payments", "/trade-and-investment/"), ("direct investment", "/trade-and-investment/"),
    ("foreign trade", "/trade-and-investment/"),
    ("interest rate", "/interest-rates-and-loans/"), ("monetary statistics", "/interest-rates-and-loans/"),
    ("credit", "/interest-rates-and-loans/"), ("external debt", "/external-debt-and-reserves/"),
    ("international investment position", "/external-debt-and-reserves/"),
    ("reserve", "/external-debt-and-reserves/"),
]

ATOM = "{http://www.w3.org/2005/Atom}"


# The Employment Agency's server still uses an old, small key exchange that Python
# refuses by default. For that host only, accept it (the certificate is still checked).
OLD_TLS_HOSTS = {"www.az.government.bg"}


def fetch(url, tries=4):
    ctx = None
    if urllib.parse.urlparse(url).hostname in OLD_TLS_HOSTS:
        ctx = ssl.create_default_context()
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            wait = 5 * (i + 1)
            if (getattr(e, "code", None) or 0) >= 500:  # server down or timing out: give it longer
                wait = 20 * (i + 1)
            if getattr(e, "code", None) == 429:
                if "eurostat" not in url:
                    # NSI has answered GitHub's runners with 429 for days at a time (Dec 2026).
                    # Long waits only burned Actions minutes; the next run tries again.
                    if i >= 1:
                        raise
                    wait = 15
                else:  # Eurostat rate limit: back off properly
                    wait = int(e.headers.get("Retry-After") or 0) if e.headers else 0
                    wait = max(wait, 30 * (i + 1))
            print(f"retry in {wait}s {url}: {e}")
            time.sleep(wait)


def parse_atom(text):
    out = []
    for e in ET.fromstring(text).iter(ATOM + "entry"):
        link = e.find(ATOM + "link").get("href")
        out.append({"title": (e.findtext(ATOM + "title") or "").strip(), "link": link,
                    "date": datetime.fromisoformat(e.findtext(ATOM + "published").replace("Z", "+00:00"))})
    return out


def parse_rss(text):
    out = []
    for it in ET.fromstring(text.strip()).iter("item"):
        summary = html.unescape(re.sub(r"<[^>]+>", " ", it.findtext("description") or ""))
        out.append({"title": re.sub(r"\s+", " ", it.findtext("title") or "").strip(),
                    "link": (it.findtext("link") or "").strip(),
                    "summary": re.sub(r"\s+", " ", summary).strip(),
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


# Consumer price news about one group of goods belongs on that group's page.
HICP_TITLES = [(re.compile(r"\bfuels?\b|petrol|diesel", re.I), "/fuel-prices/"),
               (re.compile(r"\bfood\b", re.I), "/shopping-basket/")]


def fits(datasets, title=""):
    pages = [p for rx, p in HICP_TITLES if rx.search(title)
             and any(d.startswith("prc_hicp") for d in datasets)]
    if pages:
        return pages
    for code in datasets:
        for prefix, page in PAGES:
            if code.startswith(prefix) and page not in pages:
                pages.append(page)
                break
    return pages


def nsi_fits(title, pages=None):
    t = title.lower()
    return [p for k, p in (pages or NSI_PAGES) if k in t][:1]


RELATED = " · **related page:**"


def status(pages):
    if pages:
        return RELATED + " " + ", ".join(pages) + " (updates daily; check that this figure is on it)"
    return " · **not on the site yet**"


def fmt_date(d):
    return d.astimezone(timezone(timedelta(hours=2))).strftime("%d %b")


def item_line(date, title, link, pages=None, quotes=(), extra=""):
    line = f"- {fmt_date(date)}: " if date else "- "
    line += f"[{title}]({link}){extra}"
    if pages is not None:
        line += status(pages)
    for q in quotes:
        line += f"\n  > {q}"
    return line


def page_links(page_html, base, pattern):
    """New-style link list from a page without a feed: [(link, title)], page order."""
    found = {}
    for href, inner in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page_html, re.S | re.I):
        if not re.search(pattern, href):
            continue
        link = urllib.parse.urljoin(base, html.unescape(href))
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", inner))).strip()
        if len(title) > len(found.get(link, "")):
            found[link] = title
        else:
            found.setdefault(link, "")
    return [(link, t or link) for link, t in found.items()]


def eurostat_source(url, seen, since, getter, pause):
    keys, found = [], []
    for it in sorted(parse_atom(getter(url)), key=lambda i: i["date"]):
        if it["date"] < since or it["link"] in seen:
            keys.append(it["link"])
            continue
        time.sleep(pause)  # Eurostat slows down fast callers
        try:
            page = getter(it["link"])
        except Exception as e:  # noqa: BLE001
            print(f"skipped for now, will retry next run: {it['link']}: {e}")
            continue  # not added to keys, so the next run tries it again
        keys.append(it["link"])
        sentences, in_table, datasets = page_facts(page)
        if not sentences and not in_table:
            continue
        extra = " · data: " + ", ".join(f"`{d}`" for d in datasets) if datasets else ""
        quotes = sentences[:2] or ["Bulgaria appears only in the release's tables."]
        found.append(item_line(it["date"], it["title"], it["link"], fits(datasets, it["title"]), quotes, extra))
    return keys, found


def rss_source(url, seen, since, getter, filter_bg, nsi=False, pages=None):
    keys, found = [], []
    for it in sorted(parse_rss(getter(url)), key=lambda i: i["date"]):
        key = it["title"] + " " + it["link"]
        keys.append(key)
        if it["date"] < since or key in seen:
            continue
        if filter_bg and not BG_WORDS.search(it["title"] + " " + it["summary"]):
            continue
        quotes = [it["summary"][:300]] if it["summary"] and it["title"] not in it["summary"] else []
        found.append(item_line(it["date"], it["title"], it["link"],
                               nsi_fits(it["title"], pages) if nsi or pages else None, quotes))
    return keys, found


def calendar_events(path=CALENDAR):
    """[(uid, start datetime, summary)] from the hand-checked release calendar."""
    try:
        text = open(path, encoding="utf-8").read()
    except FileNotFoundError:
        return []
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        uid = re.search(r"^UID:(.+)$", block, re.M)
        start = re.search(r"^DTSTART[^:]*:(\d{8}T\d{4})", block, re.M)
        summary = re.search(r"^SUMMARY:(.+)$", block, re.M)
        if not (uid and start and summary):
            continue
        # calendar times are Sofia time; winter offset is enough for a "was it due" check
        when = datetime.strptime(start.group(1), "%Y%m%dT%H%M").replace(tzinfo=timezone(timedelta(hours=2)))
        out.append((uid.group(1).strip(), when, summary.group(1).strip().replace("\\,", ",")))
    return out


def nsi_calendar_source(seen, since, now, path=CALENDAR):
    """NSI releases the official calendar listed as due, for when NSI's site is down."""
    keys, found = [], []
    since = max(since, now - timedelta(hours=36))  # older ones were read from the feed in time
    for uid, when, summary in calendar_events(path):
        if not summary.startswith("NSI:") or not since <= when <= now:
            continue
        keys.append(uid)
        if uid not in seen:
            found.append(f"- {fmt_date(when)}: {summary[4:].strip()} · due per NSI's release calendar; "
                         "NSI's site could not be reached, so the release itself is not confirmed yet")
    return keys, found


def calendar_events(path=CALENDAR):
    """[(uid, start datetime, summary)] from the hand-checked release calendar."""
    try:
        text = open(path, encoding="utf-8").read()
    except FileNotFoundError:
        return []
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        uid = re.search(r"^UID:(.+)$", block, re.M)
        start = re.search(r"^DTSTART[^:]*:(\d{8}T\d{4})", block, re.M)
        summary = re.search(r"^SUMMARY:(.+)$", block, re.M)
        if not (uid and start and summary):
            continue
        # calendar times are Sofia time; winter offset is enough for a "was it due" check
        when = datetime.strptime(start.group(1), "%Y%m%dT%H%M").replace(tzinfo=timezone(timedelta(hours=2)))
        out.append((uid.group(1).strip(), when, summary.group(1).strip().replace("\\,", ",")))
    return out


def nsi_calendar_source(seen, since, now, path=CALENDAR):
    """NSI releases the official calendar listed as due, for when NSI's site is down."""
    keys, found = [], []
    since = max(since, now - timedelta(hours=36))  # older ones were read from the feed in time
    for uid, when, summary in calendar_events(path):
        if not summary.startswith("NSI:") or not since <= when <= now:
            continue
        keys.append(uid)
        if uid not in seen:
            found.append(f"- {fmt_date(when)}: {summary[4:].strip()} · due per NSI's release calendar; "
                         "NSI's site could not be reached, so the release itself is not confirmed yet")
    return keys, found


def link_source(url, pattern, prefix, seen, first_time, getter):
    links = page_links(getter(url), url, pattern)
    if not links:
        raise ValueError("no links found; the page layout may have changed")
    keys = [link for link, _ in links]
    if first_time:  # first look at this page: remember what is there, report nothing
        return keys, []
    found = [item_line(None, prefix + t, link) for link, t in links if link not in seen]
    return keys, found[:LINK_CAP]


# Releases found on the last collect(), for data/releases/hits.json. The data workflow
# (scripts/run_plan.py) reads that file to check the matching sources soon after a release.
LAST_HITS = []
HITS_KEEP_DAYS = 14


def hit_record(feed, line, now):
    """{day, feed, title, pages} for one found line."""
    title = re.search(r"\[(.*?)\]\(", line)
    on_site = line.split(RELATED, 1)[1].split("(updates", 1)[0] if RELATED in line else ""
    return {"day": now.astimezone(timezone(timedelta(hours=2))).date().isoformat(), "feed": feed,
            "title": title.group(1) if title else line[:120],
            "pages": re.findall(r"/[a-z0-9/-]*?/(?=[,\s]|$)", on_site.strip())}


def merge_hits(old, new, now):
    cutoff = (now - timedelta(days=HITS_KEEP_DAYS)).date().isoformat()
    return [h for h in old + new if h.get("day", "") >= cutoff]


def collect(state, now=None, getter=fetch, pause=4.0):
    """Returns (markdown lines, new state). state maps source name -> list of keys seen."""
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=DAYS_BACK)
    jobs = [(name, lambda s, u=url: eurostat_source(u, s, since, getter, pause))
            for name, url in EUROSTAT_FEEDS]
    jobs.append(("NSI", lambda s: rss_source(NSI_FEED, s, since, getter, False, nsi=True)))
    jobs += [(name, lambda s, u=url, f=flt, n=name: rss_source(
                 u, s, since, getter, f, pages=BNB_PAGES if n.startswith("BNB") else None))
             for name, url, flt in OTHER_FEEDS]
    jobs += [(name, lambda s, u=url, p=pat, x=pre, n=name: link_source(u, p, x, s, not state.get(n), getter))
             for name, url, pat, pre in LINK_PAGES]
    lines, failed, new_state = [], [], {}
    for name, job in jobs:
        seen = set(state.get(name, []))
        try:
            keys, found = job(seen)
        except Exception as e:  # noqa: BLE001
            print(f"{name} failed: {e}")
            failed.append(name)
            new_state[name] = state.get(name, [])
            continue
        # keep everything seen before plus what the source lists now, newest last, capped
        merged = [k for k in state.get(name, []) if k not in set(keys)] + keys
        new_state[name] = merged[-400:]
        if found:
            lines += [f"### {name}", ""] + found + [""]
            LAST_HITS.extend(hit_record(name, line, now) for line in found)
    if "NSI" in failed:
        name = "NSI calendar"
        keys, found = nsi_calendar_source(set(state.get(name, [])), since, now)
        new_state[name] = (state.get(name, []) + [k for k in keys if k not in state.get(name, [])])[-400:]
        if found:
            lines += [f"### {name}", ""] + found + [""]
    elif "NSI calendar" in state:
        new_state["NSI calendar"] = state["NSI calendar"]
    if failed and lines:
        lines += [f"_Could not read on this run: {', '.join(failed)}. The check runs three times a day, "
                  "so they will be tried again on the next run._", ""]
    return lines, new_state


MINFIN_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "minfin", "budget_monthly.csv")
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]
MONTH_NAMES_BG = ["януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември",
                  "октомври", "ноември", "декември"]


def minfin_reminder(state, now=None, csv_path=MINFIN_CSV):
    """minfin.bg cannot be read by the pipeline, so the email reminds Pesho to drop the monthly
    budget bulletin into inbox/minfin/. The bulletin for a month comes out in the last working
    days of the next month: one reminder from the 28th, one more on the 5th if still missing."""
    now = now or datetime.now(timezone.utc)
    if now.day >= 28:
        y, m, step = now.year, now.month - 1, "1"
    elif now.day >= 5:
        y, m, step = now.year, now.month - 2, "2"
    else:
        return []
    if m < 1:
        y, m = y - 1, m + 12
    period = f"{y}-{m:02d}"
    try:
        have = {r["period"] for r in csv.DictReader(open(csv_path, encoding="utf-8"))}
    except FileNotFoundError:
        have = set()
    key = f"minfin-{period}-{step}"
    if period in have or state.get("minfin_reminded") == key or (step == "2" and now.day > 7):
        return []
    state["minfin_reminded"] = key
    month_bg = MONTH_NAMES_BG[m - 1]
    # One string, because the email counts each item as one task.
    return ["", "\n".join([
        f"**Ministry of Finance:** the three files for {MONTH_NAMES[m - 1]} {y} should be out about now. "
        f"On minfin.bg, open **Статистика** and take one file from each of these pages:",
        "",
        f"1. **Месечен бюлетин „Дълг и гаранции на подсектор „Централно управление““**: "
        f"the PDF „за {month_bg} {y} г.“ (debt bulletin)",
        f"2. **Месечен бюлетин за изпълнението на бюджета**: "
        f"the PDF „{month_bg.capitalize()} {y} г.“ (budget bulletin)",
        f"3. **Консолидирана фискална програма**, then „Данни по консолидираната фискална програма "
        f"(месечни)“: the .xls with `{m:02d}{y % 100:02d}` in its name (the КФП table)",
        "",
        "Skip Месечен бюлетин „Държавен дълг“, which ended in 2016. If a page still stops at an earlier "
        "month, the new file is not out yet, so look again in a day or two.",
        "",
        "Drop the files into inbox/minfin/ on github.com and the site updates itself."])]


IBEX_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "ibex", "day_ahead_daily.csv")


def ibex_reminder(state, now=None, csv_path=IBEX_CSV):
    """ibex.bg blocks automatic downloads and keeps only the last three months, so the email
    reminds Pesho to export the finished month into inbox/ibex/: once from the 1st, once more
    on the 8th to 10th if the month's last day is still missing."""
    now = now or datetime.now(timezone.utc)
    if now.day <= 7:
        step = "1"
    elif now.day <= 10:
        step = "2"
    else:
        return []
    y, m = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    last_day = (datetime(now.year, now.month, 1) - timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        have = {r["date"] for r in csv.DictReader(open(csv_path, encoding="utf-8"))}
    except FileNotFoundError:
        have = set()
    key = f"ibex-{y}-{m:02d}-{step}"
    if last_day in have or state.get("ibex_reminded") == key:
        return []
    state["ibex_reminded"] = key
    return ["", f"**IBEX electricity prices:** {MONTH_NAMES[m - 1]} {y} is finished. On ibex.bg, export the "
                f"day-ahead market prices and volumes (historical data, CSV) for {MONTH_NAMES[m - 1]} "
                f"and drop the file into inbox/ibex/ on github.com. IBEX keeps only the last three months."]


X_DRAFTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "social", "x_drafts.json")


def x_posts(state, path=X_DRAFTS):
    """Ready-made X posts saved by social_post.py that no email has carried yet. Each has a link
    that opens X with the text filled in; posting by hand costs nothing."""
    try:
        drafts = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        return []
    mailed = set(state.get("x_mailed", []))
    new = [d for d in drafts if d["id"] not in mailed]
    state["x_mailed"] = [d["id"] for d in drafts]
    if not new:
        return []
    lines = []
    for d in new:
        url = "https://x.com/intent/post?text=" + urllib.parse.quote(d["text"], safe="")
        graph = d.get("graph")
        lines += ["\n".join(f"> {row}".rstrip() for row in d["text"].split("\n")), "",
                  f"**[Post on X]({url})**" + (f" · **[Open the graph]({graph})**" if graph else ""), ""]
        if graph:
            lines += [f'<a href="{graph}"><img src="{graph}" width="420"></a>', ""]
    return lines


SITE = "https://bulgariainnumbers.eu"


def split_news(lines):
    """Turn collect()'s lines into (new, covered): short plain entries for releases the site has
    no page for, and for those whose data a page already follows. Dataset codes and notes about
    sources that could not be read stay in the run's log."""
    new, covered, feed = [], [], ""
    for line in lines:
        if line.startswith("### "):
            feed = line[4:].replace(" (BG)", " (in Bulgarian)")
        if not line.startswith("- "):
            continue
        head, *quotes = line.split("\n")
        m = re.match(r"- (?:\d\d \w{3}: )?(\[.*?\]\([^)\s]+\))", head)
        what = m.group(1) if m else re.sub(r"^- (\d\d \w{3}: )?", "", head).split(" · ")[0]
        if feed == "NSI calendar":
            what += " (due by now, but NSI's website is down, so this is not confirmed)"
        pages = head.split(RELATED, 1)[1].split("(updates", 1)[0].strip().split(", ") if RELATED in head else []
        entry = f"- **{what}**, {'NSI' if feed == 'NSI calendar' else feed}"
        if pages:
            entry += ". On our page " + ", ".join(f"[{x}]({SITE}{x})" for x in pages)
        elif feed == "NSI calendar":
            pages = [""]
        if quotes and "only in the release's tables" not in quotes[0]:
            entry += "\n" + quotes[0]
        (covered if pages else new).append(entry)
    return new, covered


def count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def write_email(posts, tasks, behind, lines, day):
    """(subject, text) of the email: what Pesho has to do first, then what is only news."""
    n_posts = sum("[Post on X](" in x for x in posts)
    new, covered = split_news(lines)
    todo = ([count(n_posts, "X post to publish", "X posts to publish")] if n_posts else []) + \
           ([count(len(tasks), "file task", "file tasks")] if tasks else [])
    info = ([count(len(new), "new topic", "new topics")] if new else []) + \
           ([count(len(behind), "page to check", "pages to check")] if behind else [])
    subject = f"Bulgaria in Numbers, {day}: " + (", ".join(todo + info) or "nothing to do, just news")
    out = ["**To do today:** " + (" and ".join(todo) + "." if todo else "nothing."), ""]
    if posts:
        out += ["## Publish on X", "", "Open the graph and save or copy it. Then tap Post on X, where the text is filled in, "
                "add the graph and press Post.", ""] + posts
    if tasks:
        out += ["## Files to add", ""] + [x for t in tasks for x in (t, "")]
    if new:
        out += ["## Official news the site has no page for yet", "",
                "No action needed. If one looks interesting, tell Claude in the project chat and it can "
                "become a page or an article.", ""] + new + [""]
    if behind:
        out += ["## Pages that may be out of date", "",
                "The site noticed this by itself. Copy it to Claude in the project chat to have it checked.",
                ""] + behind + [""]
    if covered:
        out += ["## News on topics the site already follows", "",
                "Nothing to do. These pages update by themselves.", ""] + covered + [""]
    return subject, "\n".join(out)


def main():
    out, state_path = sys.argv[1], sys.argv[2]
    try:
        state = json.load(open(state_path, encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    lines, new_state = collect(state)
    # collect() returns only the sources' keys; keep what the reminders and X posts remember.
    for key in ("minfin_reminded", "ibex_reminded", "x_mailed", "page_check"):
        if key in state:
            new_state[key] = state[key]
    tasks = [x for x in minfin_reminder(new_state) + ibex_reminder(new_state) if x]
    try:
        toc = run_plan.fetch_toc()
    except Exception as e:  # noqa: BLE001
        print(f"Eurostat table of contents failed: {e}")
        toc = None
    behind = page_check.report(new_state, run_plan.sofia_now().date(), toc)
    print("Page check: " + ("problems found" if behind else "nothing new to report"))
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    hits_path = os.path.join(os.path.dirname(state_path) or ".", "hits.json")
    try:
        old_hits = json.load(open(hits_path, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        old_hits = []
    hits = merge_hits(old_hits, LAST_HITS, datetime.now(timezone.utc))
    if hits != old_hits:
        with open(hits_path, "w", encoding="utf-8") as f:
            json.dump(hits, f, ensure_ascii=False, indent=1)
    posts = x_posts(new_state)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(new_state, f, ensure_ascii=False, indent=1)
    print("\n".join(lines))  # the full list, with dataset codes and unreadable sources
    news = [x for x in lines if x.startswith("- ")]
    if not (news or posts or tasks or behind):
        print("Nothing to send.")
        return
    now = datetime.now(timezone(timedelta(hours=2)))
    subject, text = write_email(posts, tasks, [x for x in behind if x.startswith("- ")], lines,
                                f"{now:%b} {now.day}")
    open(out, "w", encoding="utf-8").write(text)
    open(out + ".title", "w", encoding="utf-8").write(subject)
    print(f"\n=== Email: {subject} ===\n{text}")


if __name__ == "__main__":
    main()
