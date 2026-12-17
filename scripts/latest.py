"""The Latest page: one dated feed of new articles and of fresh figures on the topic pages.

Two kinds of entry, newest first:
- articles, taken from analysis.ARTICLES (same title, dek, photo and date as the Analysis list);
- short figure entries, read from data/latest/updates.csv. scripts/log_updates.py appends a row
  there in the daily run whenever a topic page gets a new period, a revised headline figure or
  a final figure for an estimate, so old entries stay with the
  figures they had. Their words are the headline sentences the social cards use, so nothing here
  is new text about the data.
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


TABS = [("/latest/", "Everything"), ("/analysis/", "Articles"), ("/latest/figures/", "New figures")]


def tabs(active: str) -> str:
    """The switch between the full feed, articles only and figure updates only (plain links)."""
    cur = ' aria-current="page"'
    links = "".join(f'<a href="{path}"{cur if path == active else ""}>{label}</a>'
                    for path, label in TABS)
    return f'<nav class="l-tabs" aria-label="Show">{links}</nav>'


def home_block(page, n: int = 3) -> str:
    """The newest articles for the homepage (the figures are already there), with a link to Latest."""
    e = html.escape
    cards = []
    for x in [x for x in entries(page) if x["kind"] == "article"][:n]:
        d = date.fromisoformat(x["date"])
        p = x.get("photo")
        img = (f'<img src="{p["src"]}" alt="" width="300" height="169" loading="lazy">' if p else "")
        cards.append(f"""
      <li class="hl-item"><a href="{x['path']}">{img}
        <span class="l-meta"><time datetime="{x['date']}">{d:%B} {d.day}, {d.year}</time><span>{e(x['topic'])}</span></span>
        <span class="hl-title">{e(x['title'])}</span>
        <span class="hl-dek">{e(x['dek'])}</span></a></li>""")
    if not cards:
        return ""
    return f"""
<section class="home-topic home-latest" id="latest">
  <div class="hl-head">
    <h2 class="topic-head">{nav.icon("newspaper", "ico", 22)}Latest articles</h2>
    <p class="more"><a href="/analysis/">All articles</a><a href="/latest/">Everything new</a></p>
  </div>
  <ol class="hl-list n{len(cards)}">{''.join(cards)}
  </ol>
</section>"""


def build(page) -> dict[str, str]:
    entries_ = entries(page)
    items = "\n".join(_item(x) for x in entries_)
    figures = "\n".join(_item(x) for x in entries_ if x["kind"] != "article")
    body = f"""
<article class="indicator latest-index">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}<span>Latest</span></p>
  <h1>Latest</h1>
  <div class="a-intro">
    <p class="lead">What is new on Bulgaria in Numbers: our articles, and every time a topic page
    gets fresh official figures.</p>
    <p>Articles are dated and keep the figures they were written with. Figure updates link to the
    topic page, which always shows the newest data and its source.</p>
  </div>
  {tabs("/latest/")}
  <ol class="l-list">
{items}
  </ol>
</article>
"""
    fig_body = f"""
<article class="indicator latest-index">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}<a href="/latest/">Latest</a><span class="sep" aria-hidden="true">/</span><span>New figures</span></p>
  <h1>New figures</h1>
  <div class="a-intro">
    <p class="lead">Every time a topic page gets fresh official figures, and every new topic page.</p>
    <p>Each entry links to its page, which always shows the newest data and its source.</p>
  </div>
  {tabs("/latest/figures/")}
  <ol class="l-list">
{figures}
  </ol>
</article>
"""
    return {
        "latest/index.html": page(
            "Latest | Bulgaria in Numbers",
            "New articles and the newest official figures on Bulgaria's prices, pay, jobs and population.",
            "/latest/", body),
        "latest/figures/index.html": page(
            "New figures | Bulgaria in Numbers",
            "Every new official figure on Bulgaria's prices, pay, jobs and population, newest first.",
            "/latest/figures/", fig_body),
    }
