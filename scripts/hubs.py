"""Site structure: a hub page for each topic, the "All numbers" index and the site search.

- Hub (/prices/, /work-and-pay/ ...): the topic's main figure at the top with its explanation,
  then each other page of the topic as a block that opens on click, then a table of every
  figure in the topic. Topics with no built page get no hub.
- All numbers (/all-numbers/): one table of every figure on the site with its latest value,
  what it measures and when, its source and a link, with a filter box. Also /data/all-numbers.csv.
- Search (/search/): searches /search-index.json, written at build time from the built pages
  and the figure list, in the reader's browser (assets/search.js). No outside service.

Every figure comes from figures.rows(), which reads the page summaries and data files.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
from pathlib import Path

import nav


def _src(sources: list[dict], fmt_date, short: bool = False) -> str:
    e = html.escape
    items = []
    for x in sources:
        s = f'<a href="{e(x["url"])}">{e(x["label"])}</a>'
        if x.get("retrieved") and not short:
            s += f", retrieved {fmt_date(x['retrieved'])}"
        items.append(s)
    return "; ".join(items)


def _lead(row: dict) -> list[str]:
    """The first one or two paragraphs of a page's explanation, for its block on the hub."""
    s = row["summary"] or {}
    paras = list(s.get("paras") or ([s["lead"]] if s.get("lead") else []))
    # Some pages point at their own table ("the foods below"); the hub has no such table.
    return [p.replace(" everyday foods below,", " everyday foods in our basket,") for p in paras[:2]]


def page_name(href: str) -> str:
    path = href.split("#")[0]
    for p in nav.PAGES.values():
        if p["path"] == path:
            return p["name"]
    return "full"


def figure_table(rows: list[dict], fmt_date, show_topic: bool) -> str:
    e = html.escape
    head = ("<th scope=\"col\">Topic</th>" if show_topic else "")
    body = []
    for r in rows:
        t = nav.HUBS[r["topic"]]
        topic = f'<td class="an-topic"><a href="{t["path"]}">{e(t["name"])}</a></td>' if show_topic else ""
        body.append(
            f'<tr data-topic="{r["topic"]}">{topic}'
            f'<th scope="row" class="an-name"><a href="{e(r["href"])}">{e(r["name"])}</a></th>'
            f'<td class="an-value">{e(r["value"])}</td>'
            f'<td class="an-label">{e(r["label"])}</td>'
            f'<td class="an-src">{_src(r["sources"], fmt_date)}</td></tr>')
    return (f'<div class="table-wrap"><table class="all-numbers"><thead><tr>{head}<th scope="col">Figure</th>'
            f'<th scope="col" class="an-value">Latest</th><th scope="col">What it measures</th>'
            f'<th scope="col">Source</th></tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def hub_page(page, fmt_date, topic: dict, pages: list[tuple], rows: list[dict]) -> str:
    e = html.escape
    mine = [r for r in rows if r["topic"] == topic["id"]]
    mains = [r for r in mine if r["main"]]
    lead_html = ""
    if mains:
        top = mains[0]
        paras = _lead(top)
        lead_html = f"""
  <section class="hero hub-hero">
    <div class="figure">
      <p class="tile-name">{nav.icon(top['icon'], "ico", 20)}{e(top['name'])}</p>
      <span class="num">{e(top['value'])}</span>
      <span class="num-label">{e(top['label'])}</span>
    </div>
    <div class="hub-lead">
      {''.join(f'<p>{e(p)}</p>' for p in paras)}
      <p class="home-src">Source: {_src(top['sources'], fmt_date)}.</p>
      <p><a class="more" href="{e(top['href'])}">Open the {e(page_name(top['href']))} page</a></p>
    </div>
  </section>"""
    blocks = []
    for r in mains[1:]:
        paras = _lead(r)
        blocks.append(f"""
    <details class="hub-item">
      <summary><span class="tile-name">{nav.icon(r['icon'], "ico", 20)}{e(r['name'])}</span>
        <span class="hub-fig"><b class="hub-num">{e(r['value'])}</b><span class="num-label">{e(r['label'])}</span></span></summary>
      <div class="hub-body">
        {''.join(f'<p>{e(p)}</p>' for p in paras)}
        <p class="home-src">Source: {_src(r['sources'], fmt_date)}.</p>
        <p><a class="more" href="{e(r['href'])}">Open the {e(page_name(r['href']))} page</a></p>
      </div>
    </details>""")
    more = (f"""
  <section class="block hub-more">
    <h2>More figures on {e(topic['name'].lower())}</h2>
    <p class="hub-note">Tap a figure to open its explanation.</p>
    {''.join(blocks)}
  </section>""" if blocks else "")
    page_links = "".join(f'<li><a href="{path}">{nav.icon(ic, "ico", 18)}{e(name)}</a></li>'
                         for _, name, path, ic in pages)
    body = f"""
<article class="indicator hub">
  <p class="kicker crumb"><span>Topics</span><span class="sep" aria-hidden="true">/</span><span>{e(topic['name'])}</span></p>
  <h1>{e(topic['name'])}</h1>
  <p class="lead hub-intro">{e(topic['intro'])}</p>
  {lead_html}
  {more}
  <section class="block">
    <h2>Every figure in this topic</h2>
    <p>The latest value of each figure we track on {e(topic['name'].lower())}, with its source.
    The <a href="/all-numbers/">All numbers</a> index lists the figures of every topic.</p>
    {figure_table(mine, fmt_date, show_topic=False)}
  </section>
  <section class="block">
    <h2>Pages in this topic</h2>
    <ul class="hub-pages">{page_links}</ul>
  </section>
</article>"""
    return page(f"{topic['name']} in Bulgaria: the latest official figures | Bulgaria in Numbers",
                topic["intro"], topic["path"], body)


def all_numbers_page(page, fmt_date, rows: list[dict], available: set[str], asset_v: str = "") -> str:
    e = html.escape
    chips = "".join(f'<button type="button" class="an-chip" data-topic="{t["id"]}" aria-pressed="false">'
                    f'{e(t["name"])}</button>'
                    for t, _ in nav.built_topics(available))
    body = f"""
<article class="indicator all-numbers-page">
  <p class="kicker crumb">{nav.icon("table", "ico", 18)}<span>All numbers</span></p>
  <h1>All numbers</h1>
  <p class="lead hub-intro">Every figure on this site in one table, for when you want to look through
  them all or compare a whole topic at a glance. To find one figure or an article, the search at the
  top of the page is quicker.</p>
  <section class="block an-tools">
    <label class="an-filter"><span>Filter the table</span>
      <input type="search" id="an-q" placeholder="For example: wage, diesel, births" autocomplete="off"></label>
    <div class="an-chips" role="group" aria-label="Show one topic">
      <button type="button" class="an-chip" data-topic="" aria-pressed="true">All topics</button>{chips}
    </div>
    <p class="an-count" aria-live="polite"><span id="an-n">{len(rows)}</span> figures</p>
  </section>
  <section class="block an-table">
    {figure_table(rows, fmt_date, show_topic=True)}
    <p class="fold-row an-more" hidden><button type="button" class="fold-btn">Show more figures</button></p>
    <p class="an-none" hidden>No figure matches. Try a shorter word, or <a href="/search/">search the whole site</a>.</p>
  </section>
  <section class="block reuse">
    <p>Download this table as <a href="/data/all-numbers.csv">CSV</a>. Free to reuse under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, credit Bulgaria in Numbers
    and the source named in each row.</p>
  </section>
</article>
<script src="/assets/all-numbers.js?v={asset_v}" defer></script>"""
    return page("All numbers: every official figure on Bulgaria in one table | Bulgaria in Numbers",
                "The latest value of every figure on Bulgaria in Numbers, with its period, official source "
                "and a link to the page that explains it.", "/all-numbers/", body)


def all_numbers_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["topic", "figure", "latest_value", "what_it_measures", "source", "source_url", "retrieved", "page"])
    for r in rows:
        s = r["sources"][0] if r["sources"] else {}
        w.writerow([nav.HUBS[r["topic"]]["name"], r["name"], r["value"], r["label"],
                    "; ".join(x["label"] for x in r["sources"]), s.get("url", ""), s.get("retrieved", ""),
                    "https://bulgariainnumbers.eu" + r["href"]])
    return buf.getvalue()


def search_page(page, asset_v: str = "") -> str:
    body = """
<article class="indicator search-page">
  <p class="kicker crumb">""" + nav.icon("search", "ico", 18) + """<span>Search</span></p>
  <h1>Search the site</h1>
  <form class="search-form" action="/search/" method="get" role="search">
    <label for="sq" class="visually-hidden">Search for a figure, topic or article</label>
    <input type="search" id="sq" name="q" placeholder="For example: inflation, minimum wage, Croatia" autocomplete="off">
    <button type="submit">Search</button>
  </form>
  <p class="search-status" aria-live="polite"></p>
  <ol class="search-results"></ol>
  <noscript><p>Search needs JavaScript. The <a href="/all-numbers/">All numbers</a> index lists every figure
  on one page.</p></noscript>
</article>
"""
    return page("Search | Bulgaria in Numbers", "Search every page, article and figure on Bulgaria in Numbers.",
                "/search/", body)


def build(page, fmt_date, summaries: dict, available: set[str], asset_v: str = "") -> tuple[dict[str, str], list[dict]]:
    """Files to write (path -> content) and the figure rows (for the search index)."""
    import figures
    rows = figures.rows(summaries)
    out = {}
    for t, pages in nav.built_topics(available):
        out[t["path"].strip("/") + "/index.html"] = hub_page(page, fmt_date, t, pages, rows)
    out["all-numbers/index.html"] = all_numbers_page(page, fmt_date, rows, available, asset_v)
    out["data/all-numbers.csv"] = all_numbers_csv(rows)
    out["search/index.html"] = search_page(page, asset_v)
    return out, rows


# --- search index ---

SKIP = ("latest/page/", "latest/figures/page/", "articles/page/", "embed/", "social/", "contact/sent/", "newsletter/confirm", "search/")
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")


def _text(fragment: str) -> str:
    fragment = re.sub(r"<(script|style|svg|noscript)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    # Share, PNG and embed controls repeat on every chart and say nothing about the page.
    fragment = re.sub(r'<div class="chart-tools">.*?</details>\s*</div>(?=\s*(<|$))', " ", fragment, flags=re.S)
    return SPACE.sub(" ", html.unescape(TAG.sub(" ", fragment))).strip()


def page_entry(rel: str, text: str) -> dict | None:
    if re.search(r'<meta name="robots" content="[^"]*noindex', text):
        return None
    title = re.search(r"<title>(.*?)</title>", text, re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', text)
    main = re.search(r"<main[^>]*>(.*?)</main>", text, re.S)
    body = main.group(1) if main else text
    # The newsletter and support boxes at the bottom of pages would match searches for "email" or "free".
    body = re.split(r'<aside[^>]*class="[^"]*(?:signup|support-note)', body)[0]
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
    heads = [_text(h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", body, re.S)]
    t = html.unescape(title.group(1)).split(" | ")[0] if title else rel
    path = "/" + rel[: -len("index.html")] if rel.endswith("index.html") else "/" + rel
    kind = ("Article" if path.startswith("/articles/") and path != "/articles/" else
            "Topic" if path in {x["path"] for x in nav.TOPICS} else "Page")
    return {"t": _text(h1.group(1)) if h1 else t, "u": path, "k": kind,
            "d": html.unescape(desc.group(1)) if desc else "",
            "h": " · ".join(h for h in heads if h)[:600],
            "x": _text(body)[:2500]}


def search_index(site_dir: Path, rows: list[dict]) -> str:
    entries = []
    for f in sorted(site_dir.rglob("index.html")):
        rel = f.relative_to(site_dir).as_posix()
        if rel.startswith(SKIP):
            continue
        ent = page_entry(rel, f.read_text(encoding="utf-8"))
        if ent:
            entries.append(ent)
    for r in rows:
        entries.append({"t": r["name"], "u": r["href"], "k": "Figure", "v": r["value"],
                        "d": r["label"], "h": nav.HUBS[r["topic"]]["name"],
                        "x": "; ".join(s["label"] for s in r["sources"])})
    return json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
