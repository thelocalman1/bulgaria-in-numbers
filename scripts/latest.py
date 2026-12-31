"""The Latest page: one dated feed of new articles and of fresh figures on the topic pages.

Two kinds of entry, newest first:
- articles, taken from analysis.ARTICLES (same title, dek, photo and date as the Analysis list);
- short figure entries, read from data/latest/updates.csv. scripts/log_updates.py appends a row
  there in the daily run whenever a topic page gets a new period, a revised headline figure or
  a final figure for an estimate, so old entries stay with the
  figures they had. Their words are the headline sentences the social cards use, so nothing here
  is new text about the data.

The lists are split over numbered pages (list_pages), 12 entries each, so nobody has to scroll
through months of entries. scripts/analysis.py uses the same for the articles list.
"""
from __future__ import annotations

import csv
import html
from datetime import date
from pathlib import Path

import analysis
import nav

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOG = DATA / "latest" / "updates.csv"
PAGES_LOG = DATA / "latest" / "pages.csv"

def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def data_entries() -> list[dict]:
    if not LOG.exists():
        return []
    with LOG.open(newline="") as f:
        return [{"kind": "data", **r} for r in csv.DictReader(f)]


def page_entries() -> list[dict]:
    """New topic pages, from data/latest/pages.csv (rows without a date predate the log)."""
    if not PAGES_LOG.exists():
        return []
    with PAGES_LOG.open(newline="") as f:
        return [{"kind": "page", **r} for r in csv.DictReader(f) if r["date"]]


def article_entries(page) -> list[dict]:
    out = []
    for mod in analysis.ARTICLES:
        if mod.available():
            _html, x = mod.build(page)
            out.append({"kind": "article", "date": x["published"], **x})
    return out


def _item(x: dict) -> str:
    e = html.escape
    when = f'<time datetime="{x["date"]}">{_date(x["date"])}</time>'
    if x["kind"] == "article":
        p = x.get("photo")
        thumb = (f'<a class="l-photo" href="{x["path"]}" tabindex="-1" aria-hidden="true">'
                 f'<img src="{p["src"]}" alt="" width="300" height="169" loading="lazy"></a>') if p else ""
        return f"""<li class="l-item l-article{' has-photo' if p else ''}">
      {thumb}<p class="l-meta">{when}<span class="l-tag">Article</span><span>{e(x['topic'])}</span></p>
      <h2><a href="{x['path']}">{e(x['title'])}</a></h2>
      <p class="l-dek">{e(x['dek'])}</p>
    </li>"""
    if x["kind"] == "page":
        return f"""<li class="l-item l-article">
      <p class="l-meta">{when}<span class="l-tag">New page</span><span>{e(nav.PAGES[x['id']]['topic']['name']) if x['id'] in nav.PAGES else ''}</span></p>
      <h2><a href="{x['path']}">{e(x['page'])}</a></h2>
      <p class="l-dek">{e(x['text'])}</p>
    </li>"""
    return f"""<li class="l-item l-data">
      <p class="l-meta">{when}<span class="l-tag data">New figures</span><span>{e(x['page'])}</span></p>
      <div class="l-row">
        <p class="l-fig"><span class="l-num">{e(x['figure'])}</span><span class="l-label">{e(x['label'])}</span></p>
        <p class="l-text">{e(x['text'])} <a href="{x['path']}">See the {e(x['page'][0].lower() + x['page'][1:] if x['page'] != 'GDP per person' else x['page'])} page</a></p>
      </div>
    </li>"""


def entries(page) -> list[dict]:
    """Articles, new pages and figure entries, newest first; on the same day articles come first."""
    out = article_entries(page) + page_entries() + data_entries()
    out.sort(key=lambda x: (x["date"], {"article": 2, "page": 1}.get(x["kind"], 0)), reverse=True)
    return out


TABS = [("/latest/", "Everything"), ("/articles/", "Articles"), ("/latest/figures/", "New figures")]


def tabs(active: str) -> str:
    """The switch between the full feed, articles only and figure updates only (plain links)."""
    cur = ' aria-current="page"'
    links = "".join(f'<a href="{path}"{cur if path == active else ""}>{label}</a>'
                    for path, label in TABS)
    return f'<nav class="l-tabs" aria-label="Show">{links}</nav>'


def lead_article(page) -> str:
    """The newest article for the top of the homepage, with links to all articles and to Latest."""
    e = html.escape
    x = next((x for x in entries(page) if x["kind"] == "article"), None)
    if not x:
        return ""
    d = date.fromisoformat(x["date"])
    p = x.get("photo")
    img = (f'<img src="{p["src"]}" alt="" width="640" height="360">' if p else "")
    return f"""
  <div class="front-lead" id="latest">
    <a class="fl-card" href="{x['path']}">{img}
      <span class="l-meta"><time datetime="{x['date']}">{d:%B} {d.day}, {d.year}</time><span>{e(x['topic'])}</span></span>
      <span class="hl-title">{e(x['title'])}</span>
      <span class="hl-dek">{e(x['dek'])}</span></a>
    <p class="more"><a href="/articles/">All articles</a><a href="/latest/">Everything new</a></p>
  </div>"""


PER_PAGE = 12


def split_pages(items: list[str], per_page: int = PER_PAGE) -> list[list[str]]:
    return [items[i:i + per_page] for i in range(0, len(items), per_page)] or [[]]


def page_path(base: str, n: int) -> str:
    """/latest/ is page 1, then /latest/page/2/ and so on."""
    return base if n == 1 else f"{base}page/{n}/"


def pager(base: str, n: int, total: int) -> str:
    """Newer / page numbers / Older under a list. Long runs of numbers are shortened with dots."""
    if total < 2:
        return ""
    shown = [i for i in range(1, total + 1) if i in (1, total) or abs(i - n) <= 1]
    nums, last = [], 0
    for i in shown:
        if i - last == 2:
            nums.append(f'<a href="{page_path(base, i - 1)}">{i - 1}</a>')
        elif i - last > 2:
            nums.append('<span class="pg-gap" aria-hidden="true">…</span>')
        nums.append(f'<span class="pg-now" aria-current="page">{i}</span>' if i == n
                    else f'<a href="{page_path(base, i)}" aria-label="Page {i}">{i}</a>')
        last = i
    newer = f'<a class="pg-step" rel="prev" href="{page_path(base, n - 1)}">Newer</a>' if n > 1 else ""
    older = f'<a class="pg-step" rel="next" href="{page_path(base, n + 1)}">Older</a>' if n < total else ""
    return f'<nav class="pager" aria-label="Pages">{newer}{"".join(nums)}{older}</nav>'


def list_pages(page, base: str, name: str, crumb: str, intro: str, items: list[str], description: str,
               classes: tuple[str, str], per_page: int = PER_PAGE) -> dict[str, str]:
    """A dated list split over numbered pages: {site path: html}. The intro is on page 1 only."""
    out, chunks = {}, split_pages(items, per_page)
    for n, chunk in enumerate(chunks, 1):
        rows = "\n".join(chunk)
        later = f", page {n}" if n > 1 else ""
        body = f"""
<article class="indicator {classes[0]}">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}{crumb}</p>
  <h1>{name}{f'<span class="pg-of">Page {n} of {len(chunks)}</span>' if n > 1 else ''}</h1>
  {intro if n == 1 else ''}
  {tabs(base)}
  <ol class="{classes[1]}">
{rows}
  </ol>
  {pager(base, n, len(chunks))}
</article>
"""
        path = page_path(base, n)
        out[path.strip("/") + "/index.html"] = page(
            f"{name}{later} | Bulgaria in Numbers",
            description + (f" Page {n} of {len(chunks)}." if n > 1 else ""), path, body)
    return out


def crumb(name: str) -> str:
    return f'<a href="/latest/">Latest</a><span class="sep" aria-hidden="true">/</span><span>{name}</span>'


def build(page) -> dict[str, str]:
    entries_ = entries(page)
    out = list_pages(
        page, "/latest/", "Latest", "<span>Latest</span>", """<div class="a-intro">
    <p class="lead">What is new on Bulgaria in Numbers: our articles, and every time a topic page
    gets fresh official figures.</p>
    <p>Articles are dated and keep the figures they were written with. Figure updates link to the
    topic page, which always shows the newest data and its source.</p>
  </div>""", [_item(x) for x in entries_],
        "New articles and the newest official figures on Bulgaria's prices, pay, jobs and population.",
        ("latest-index", "l-list"))
    out.update(list_pages(
        page, "/latest/figures/", "New figures", crumb("New figures"), """<div class="a-intro">
    <p class="lead">Every time a topic page gets fresh official figures, and every new topic page.</p>
    <p>Each entry links to its page, which always shows the newest data and its source.</p>
  </div>""", [_item(x) for x in entries_ if x["kind"] != "article"],
        "Every new official figure on Bulgaria's prices, pay, jobs and population, newest first.",
        ("latest-index", "l-list")))
    return out
