"""The Analysis section: dated articles that look at one question with official data.

Indicator pages (inflation, wages and so on) update every day. Articles do not: each is
published on a date, reads its data only up to a fixed period, and changes afterwards only
through a dated correction. ARTICLES lists the article modules, newest first. Each module has
available() and build(page) -> (html, entry), where entry holds path, title, dek, topic,
published (ISO date) and sources.
"""
from __future__ import annotations

import html
from datetime import date

import analysis_explosions
import nav

ARTICLES = [analysis_explosions]

# Shown under the list in the preview only, so the index can be judged with more than one entry.
# Remove before publishing, or replace with real articles.
PLANNED = [
    ("People", "Where did Bulgaria's young people go?",
     "Emigration and births by region since the 2011 census."),
    ("Prices", "What a month of electricity costs a Bulgarian household",
     "Regulated prices, the market and the EU average."),
]


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _thumb(x: dict) -> str:
    p = x.get("photo")
    if not p:
        return ""
    return (f'<a class="a-photo" href="{x["path"]}" tabindex="-1" aria-hidden="true">'
            f'<img src="{p["src"]}" alt="" width="300" height="169" loading="lazy"></a>')


def build(page) -> dict[str, str]:
    """Return {site path: html} for the index and every article that has its data."""
    e = html.escape
    out, entries = {}, []
    for mod in ARTICLES:
        if not mod.available():
            continue
        page_html, entry = mod.build(page)
        out[entry["path"].strip("/") + "/index.html"] = page_html
        entries.append(entry)
    entries.sort(key=lambda x: x["published"], reverse=True)

    items = "\n".join(
        f"""<li class="a-item{' has-photo' if x.get('photo') else ''}">
      {_thumb(x)}<p class="a-meta"><time datetime="{x['published']}">{_date(x['published'])}</time><span>{e(x['topic'])}</span></p>
      <h2><a href="{x['path']}">{e(x['title'])}</a></h2>
      <p class="a-dek">{e(x['dek'])}</p>
      <p class="a-src">Data: {e(x['sources'])}</p>
    </li>""" for x in entries)
    planned = "\n".join(
        f"""<li class="a-item planned">
      <p class="a-meta"><span>In preparation</span><span>{e(t)}</span></p>
      <h2>{e(title)}</h2>
      <p class="a-dek">{e(dek)}</p>
    </li>""" for t, title, dek in PLANNED)

    body = f"""
<article class="indicator analysis-index">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}<span>Analysis</span></p>
  <h1>Analysis</h1>
  <div class="a-intro">
    <p class="lead">Longer pieces that take one question about Bulgaria and answer it with official
    data, often from several sources at once.</p>
    <p>Each article is dated and keeps the figures it was written with. For the latest numbers,
    follow the links in each piece to the topic pages, which update every day. If we correct an
    article, the change is noted at the end of it and on the <a href="/corrections/">corrections page</a>.</p>
  </div>
  <ol class="a-list">
{items}
{planned}
  </ol>
</article>
"""
    out["analysis/index.html"] = page(
        "Analysis | Bulgaria in Numbers",
        "Dated articles that answer one question about Bulgaria with official statistics, with charts "
        "and full sources.", "/analysis/", body)
    return out
