"""What to post next on Instagram and Facebook, for the private page /my-images/.

social_images.py calls build() with the posters it has just made. This file lists everything that could
be posted, each with a reason, a caption and a score, plus the articles and official releases ahead.
templates/post_plan.js picks from the list when the page is opened, because only the page knows what
the owner has really posted (posted.json, written by templates/my_images.php).

The order: a big new figure, a new article, any other new figure, a new page, and on quiet days the
strongest picture from a page that has not been used for a month. No posts are planned for weekends.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date, timedelta
from pathlib import Path

import analysis
import latest
import nav
import seo
import social_images as si
import social_post
import watch_releases

JS = Path(__file__).resolve().parent / "templates" / "post_plan.js"
# New figures that go before a new article: the ones readers ask about most.
BIG = {"inflation", "unemployment", "average-wage", "minimum-wage", "population", "gdp-per-person", "economic-growth",
       "house-prices", "births-and-families", "poverty"}
TIER = {"big": 0, "article": 1, "figure": 2, "page": 3, "archive": 4}
FRESH_DAYS = {"article": 6, "figure": 4, "page": 10}
ARTICLE_LIFE = 30   # after this an article's figures may be out of date, so it is not suggested
AHEAD_DAYS = 14
# Posted by hand before this list existed.
SEED = [{"id": "inflation-forecast-eu", "slug": "inflation-forecast-eu", "path": "/economic-forecasts/", "topic": "",
         "day": "2026-12-30", "did": "done"}]


def score(p: dict, year: int) -> float:
    """How striking a picture is, from its own words: a place at the top or bottom of the EU comes first."""
    w = p["words"].lower()
    m = re.search(r"of (\d+) ", w)
    s = 1.0
    if re.search(r"degree days|sentiment|investment position|purchasing power|per million train|long-term average", p["title"], re.I):
        return 0.0  # needs explaining before the number means anything
    if p["kind"] == "ranking" and p.get("small") == "Bulgaria":
        first = re.sub(r"^joint ", "", w).split()[0]
        s = {"highest": 6, "lowest": 6, "biggest": 6, "second": 5, "third": 4, "fourth": 3}.get(first, 1.5)
        s -= .5 if w.startswith("joint") else 0
    elif re.match(r"(highest|lowest) since at least", w):
        s = 3.5
    elif re.match(r"(highest|lowest) since", w):
        s = 4.0
    elif re.match(r"(above|below) the e", w):
        s = 2.5
    elif p["kind"] == "figure":
        s = 2.0
    if m and int(m.group(1)) < 15:
        s -= 2
    years = [int(y) for y in re.findall(r"\b20\d\d\b", p["title"])]
    if years and max(years) < year - 2:
        s -= 1
    return s


def tags(slug: str, path: str) -> str:
    for key in (slug, slug.removesuffix("-headline"), path.strip("/")):
        if key in social_post.TOPIC_TAGS:
            return social_post.hashtags({"tags": social_post.TOPIC_TAGS[key]})
    return social_post.hashtags({})


def finish(text: str, slug: str, path: str) -> str:
    return f"{text}\n\n{tags(slug, path)}\n\n{si.SITE_URL}{path}"


def _topic(path: str) -> str:
    return next((p["topic"]["id"] for p in nav.PAGES.values() if p["path"] == path), "")


def _name(path: str) -> str:
    return next((p["name"] for p in nav.PAGES.values() if p["path"] == path), path.strip("/"))


def _until(day: str, kind: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=FRESH_DAYS[kind] - 1)).isoformat()


def figure_poster(row: dict, posters: list[dict], year: int) -> dict | None:
    """The strongest picture that shows the new figure itself."""
    v = si.number(row["figure"])
    same = [p for p in posters if p.get("big") and v is not None and si.number(p["big"]) == v]
    head = [p for p in posters if p["slug"] == row["slug"] + "-headline"]
    return max(same or head, key=lambda p: score(p, year), default=None)


def candidates(pages: dict[str, list[dict]], articles: list[dict], updates: list[dict], new: list[dict],
               today: date) -> list[dict]:
    out, day = [], today.isoformat()

    def add(kind: str, ident: str, p: dict, why: str, text: str, points: float, start: str, until: str, also=()) -> None:
        out.append({"id": ident, "tier": TIER[kind], "slug": p["slug"], "path": p["path"], "topic": _topic(p["path"]),
                    "why": why, "text": text, "title": p["title"] + (f": {p['big']}" if p.get("big") else ""), "score": points, "from": start, "until": until, "images": [p["slug"], *also]})

    for a in articles:
        ps = pages.get(a["path"], [])
        main = next((p for p in ps if p["kind"] == "article"), None)
        end = (date.fromisoformat(a["published"]) + timedelta(days=ARTICLE_LIFE)).isoformat()
        if not main or end < day:
            continue
        chart = seo.ARTICLES.get(a["path"], {}).get("chart")
        second = [p for p in ps if p["slug"] == chart][:1]
        also = [p["slug"] for p in second]
        text = finish(si.caption([main, *second], ps), main["slug"], a["path"])
        add("article", main["slug"], main, "New article on the site.", text, 7, a["published"], _until(a["published"], "article"), also)
        add("archive", main["slug"], main, "A recent article you have not posted yet.", text, 5, a["published"], end, also)
    for r in updates:
        until = _until(r["date"], "figure")
        p = figure_poster(r, pages.get(r["path"], []), today.year) if until >= day else None
        if p:
            add("big" if r["slug"] in BIG else "figure", f"{r['slug']}:{r['date']}", p, f"New official figure: {r['label'][0].lower() + r['label'][1:]}.",
                finish(si.caption([p], pages[r["path"]]), r["slug"], r["path"]), score(p, today.year), r["date"], until)
    fresh = {r["path"]: r["date"] for r in new if r["date"] and _until(r["date"], "page") >= day}
    for path, ps in pages.items():
        if path.startswith("/articles/"):
            continue
        ranked = sorted(ps, key=lambda p: -score(p, today.year))
        for i, p in enumerate(ranked):
            text = finish(si.caption([p], ps), p["slug"], path)
            if i == 0 and path in fresh:
                add("page", p["slug"], p, f"New page on the site: {_name(path)}.", text, score(p, today.year), fresh[path], _until(fresh[path], "page"))
            add("archive", p["slug"], p, f"Nothing newer today, so this is a strong one from {_name(path)}.", text,
                score(p, today.year), "", "")
    return out


def ahead(scheduled: list[tuple[str, str]], events: list[tuple[str, str, str]], today: date) -> list[dict]:
    """Official releases that will change a page, and waiting articles without pictures, soonest first."""
    last = (today + timedelta(days=AHEAD_DAYS)).isoformat()
    out = [{"day": d, "kind": "article", "text": t} for d, t in scheduled]
    for day, summary, note in events:
        if re.search(r"flash|preliminary", summary, re.I) or "related to" in note:
            continue  # the site shows final figures only
        path = next((x for x in re.findall(r"/[a-z-]+/", note)), "")
        if summary.startswith("NSI: Inflation"):
            path = "/inflation/"
        if path:
            source, _, what = summary.partition(": ")
            out.append({"day": day, "kind": "figure", "path": path, "text": f"{what} ({source})"})
    return sorted((x for x in out if today.isoformat() < x["day"] <= last), key=lambda x: (x["day"], x["kind"]))


def calendar(path: str = watch_releases.CALENDAR) -> list[tuple[str, str, str]]:
    """(day, summary, note about our page) for each official release."""
    notes = {}
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", Path(path).read_text(encoding="utf-8"), re.S):
        uid, note = re.search(r"^UID:(.+)$", block, re.M), re.search(r"^DESCRIPTION:(.+)$", block, re.M)
        if uid and note:
            notes[uid.group(1).strip()] = note.group(1)
    return [(f"{when:%Y-%m-%d}", summary, notes.get(uid, "")) for uid, when, summary in watch_releases.calendar_events(path)]


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(pages: dict[str, list[dict]], src, today: date | None = None) -> str:
    """The top of /my-images/. src(slug) gives a picture's address on that page."""
    today = today or date.today()
    articles = []
    for mod in {m.__name__: m for m in [*analysis.ARTICLES, *analysis.SCHEDULED]}.values():
        if mod.available():
            articles.append(si.read_article(mod)[1])
    waiting = [(m.PUBLISHED, m.TITLE) for m in analysis.SCHEDULED if m.PUBLISHED > today.isoformat() and m.PATH not in pages]
    items = candidates(pages, articles, _rows(latest.LOG), _rows(latest.PAGES_LOG), today)
    data = {"items": items, "ahead": ahead(waiting, calendar(), today), "seed": SEED,
            "src": {s: src(s) for s in sorted({s for x in items for s in x["images"]})}}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<style>#plan{{margin:0 0 48px}}#plan .pp{{display:flex;flex-wrap:wrap;gap:24px;margin:16px 0}}#plan .pp-i{{flex:1 1 300px;max-width:420px}}
  #plan .pp-i img{{width:100%;height:auto;display:block;margin-bottom:12px}}#plan .pp-t{{flex:1 1 300px}}#plan h2{{margin-top:32px}}#plan textarea{{width:100%;font-family:inherit;font-size:16px;line-height:1.45;padding:10px}}
  #plan button{{font:inherit;padding:10px 16px;margin:10px 10px 0 0;cursor:pointer;border:1px solid currentColor;background:none;color:inherit}}
  #plan button.go{{background:{si.BLUE};border-color:{si.BLUE};color:#fff}}#plan ol{{list-style:none;padding:0;margin:0}}#plan li{{padding:12px 0;border-top:1px solid rgba(128,128,128,.35)}}
  #plan li b{{display:inline-block;min-width:6.5em}}#plan summary{{cursor:pointer}}</style>
  <div id="plan"><noscript>Turn on JavaScript to see what to post.</noscript></div>
  <script id="plan-data" type="application/json">{blob}</script>
  <script>{JS.read_text(encoding="utf-8")}</script>"""
