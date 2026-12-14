"""The Latest page: one dated feed of new articles and of fresh figures on the topic pages.

Two kinds of entry, newest first:
- articles, taken from analysis.ARTICLES (same title, dek, photo and date as the Analysis list);
- short data entries, one per topic page, saying what the newest figure is. Their words come
  from the same headline sentences the social cards use, so nothing here is new text about the
  data. Each is dated by when the source last published the figure (Eurostat's update stamp,
  the NSI file date, the Oil Bulletin week, the State Gazette date or the KZP archive day).

PREVIEW: entries are built from the data as it is now. The live version would keep a log
(data/latest/updates.csv) that the daily run appends to when a page's newest period changes,
so the feed keeps past entries too.
"""
from __future__ import annotations

import csv
import html
import re
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import analysis
import nav
import social_cards as sc

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                      "August", "September", "October", "November", "December"], 1)}


def _meta(name: str) -> dict:
    import json
    return json.loads((DATA / name / "meta.json").read_text())


def _iso(stamp: str) -> str:
    return datetime.fromisoformat(stamp).date().isoformat()


def _gazette_date() -> str:
    with (DATA / "minimum-wage" / "decrees.csv").open(newline="") as f:
        last = list(csv.DictReader(f))[-1]
    m = re.search(r"of (\w+) (\d+), (\d{4})", last["gazette"])
    return date(int(m[3]), MONTHS[m[1]], int(m[2])).isoformat()


# slug of the social card -> (page name, icon, how to date it)
RELEASED = {
    "inflation": ("Inflation", "chart", lambda: _iso(_meta("inflation")["eurostat_updated"])),
    "unemployment": ("Unemployment", "job-search", lambda: _iso(_meta("unemployment")["eurostat_updated"])),
    "average-wage": ("Wages", "wallet",
                     lambda: parsedate_to_datetime(_meta("wages")["nsi"]["file_last_modified"]).date().isoformat()),
    "minimum-wage": ("Wages", "hand-coins", _gazette_date),
    "population": ("Population", "population", lambda: _iso(_meta("population")["eurostat_updated"])),
    "gdp-per-person": ("GDP per person", "factory", lambda: _iso(_meta("gdp")["index"]["eurostat_updated"])),
    "fuel-prices": ("Fuel prices", "fuel", lambda: _meta("fuel")["latest_bulletin"]),
    "shopping-basket": ("Shopping basket", "basket", lambda: _meta("basket")["latest_archive"]),
}


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def data_entries() -> list[dict]:
    out = []
    for fn in sc.CARDS:
        try:
            c = fn()
        except Exception:  # a page without data simply has no entry
            continue
        if not c or c["slug"] not in RELEASED:
            continue
        name, ico, when = RELEASED[c["slug"]]
        out.append({"kind": "data", "date": when(), "page": name, "icon": ico, "path": c["path"],
                    "figure": c["figure"] + (" " + c["unit"] if c.get("unit") else ""),
                    "label": c["label"], "text": next((p for p in c["post"] if p), c["sentence"]),
                    "source": c["source"]})
    return out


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
    return f"""<li class="l-item l-data">
      <p class="l-meta">{when}<span class="l-tag data">New figures</span><span>{e(x['page'])}</span></p>
      <div class="l-row">
        <p class="l-fig"><span class="l-num">{e(x['figure'])}</span><span class="l-label">{e(x['label'])}</span></p>
        <p class="l-text">{e(x['text'])} <a href="{x['path']}">See the {e(x['page'][0].lower() + x['page'][1:] if x['page'] != 'GDP per person' else x['page'])} page</a></p>
      </div>
    </li>"""


def build(page) -> dict[str, str]:
    entries = article_entries(page) + data_entries()
    # newest first; on the same day an article comes before data entries
    entries.sort(key=lambda x: (x["date"], x["kind"] == "article"), reverse=True)
    items = "\n".join(_item(x) for x in entries)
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
  <ol class="l-list">
{items}
  </ol>
</article>
"""
    return {"latest/index.html": page(
        "Latest | Bulgaria in Numbers",
        "New articles and the newest official figures on Bulgaria's prices, pay, jobs and population.",
        "/latest/", body)}
