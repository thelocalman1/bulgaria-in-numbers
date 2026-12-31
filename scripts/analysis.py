"""The Analysis section: dated articles that look at one question with official data.

Indicator pages (inflation, wages and so on) update every day. Articles do not: each is
published on a date, reads its data only up to a fixed period, and changes afterwards only
through a dated correction. ARTICLES lists the article modules, newest first. Each module has
available() and build(page) -> (html, entry), where entry holds path, title, dek, topic,
published (ISO date) and sources.
"""
from __future__ import annotations

import html
import os
import re
from datetime import date, datetime, timezone

import analysis_births
import analysis_budget_debt
import analysis_current_account
import analysis_electricity
import analysis_eu20
import analysis_eu_money
import analysis_explosions
import analysis_home_prices
import analysis_inflation_nov
import analysis_food_prices
import analysis_labor_costs
import analysis_migration
import analysis_minimum_wage
import analysis_rail
import analysis_recycling
import analysis_renewables
import analysis_road_deaths
import analysis_year_2026
import embed
import seo
import nav

ARTICLES = [analysis_eu_money, analysis_labor_costs, analysis_recycling, analysis_road_deaths, analysis_home_prices, analysis_electricity, analysis_budget_debt, analysis_current_account, analysis_inflation_nov, analysis_rail, analysis_food_prices, analysis_explosions]

# Finished articles waiting for their date. The first build on or after PUBLISHED (UTC) adds them, so
# they go live without a merge that day. SHOW_SCHEDULED=1 shows them early in a local preview.
SCHEDULED = [analysis_renewables, analysis_year_2026, analysis_births, analysis_eu20, analysis_minimum_wage, analysis_migration]


def due(published: str, today: date | None = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    return bool(os.environ.get("SHOW_SCHEDULED")) or published <= today.isoformat()


ARTICLES += [m for m in SCHEDULED if due(m.PUBLISHED)]


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _thumb(x: dict) -> str:
    p = x.get("photo")
    if not p:
        return ""
    return (f'<a class="a-photo" href="{x["path"]}" tabindex="-1" aria-hidden="true">'
            f'<img src="{p["src"]}" alt="" width="300" height="169" loading="lazy"></a>')


def _share_row(entry: dict) -> str:
    """Share control for an article, shown at the right end of its byline."""
    chart = seo.ARTICLES.get(entry["path"], {}).get("chart")
    png = embed.png_path(chart) if chart else ""
    return f"""<div class="article-share chart-tools">
    {embed.share(entry["path"], entry["title"], png, "Share this article")}
    </div>"""


def redirects(pages: list[tuple[str, str]]) -> dict[str, str]:
    """Files under /analysis/, where the articles lived until December 29, 2026. One 301 rule sends
    every old address to the same one under /articles/, and each page gets an HTML fallback. Links
    in Novinite, on X and in search results use the old addresses, so these files must stay."""
    out = {"analysis/.htaccess": (
        "# The articles moved to /articles/ in December 2026.\n<IfModule mod_rewrite.c>\nRewriteEngine On\n"
        f"RewriteRule ^(.*)$ {seo.SITE_URL}/articles/$1 [R=301,L]\n</IfModule>\n")}
    for path, title in pages:
        t = html.escape(title)
        out[path.strip("/").replace("articles", "analysis", 1) + "/index.html"] = (
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="robots" content="noindex">\n<title>{t} | Bulgaria in Numbers</title>\n'
            f'<link rel="canonical" href="{seo.SITE_URL}{path}">\n'
            f'<meta http-equiv="refresh" content="0; url={path}">\n</head>\n'
            f'<body><p>This page has moved to <a href="{path}">{t}</a>.</p></body>\n</html>\n')
    return out


def build(page) -> dict[str, str]:
    """Return {site path: html} for the index and every article that has its data."""
    import latest  # latest imports this module, so not at the top
    e = html.escape
    out, entries = {}, []
    for mod in ARTICLES:
        if not mod.available():
            continue
        page_html, entry = mod.build(page)
        # Share control on the right of the byline (date and reading time on the left).
        page_html = re.sub(r'(<p class="byline">.*?</p>)',
                           lambda m: f'<div class="byline-row">{m.group(1)}{_share_row(entry)}</div>',
                           page_html, count=1, flags=re.S)
        out[entry["path"].strip("/") + "/index.html"] = page_html
        entries.append(entry)
    entries.sort(key=lambda x: x["published"], reverse=True)

    items = "\n".join(
        f"""<li class="a-item{' has-photo' if x.get('photo') else ''}">
      {_thumb(x)}<p class="a-meta"><time datetime="{x['published']}">{_date(x['published'])}</time><span>{e(x['topic'])}</span></p>
      <h2><a href="{x['path']}">{e(x['title'])}</a></h2>
      <p class="a-dek">{e(x['dek'])}</p>
    </li>""" for x in entries)

    body = f"""
<article class="indicator analysis-index">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}<a href="/latest/">Latest</a><span class="sep" aria-hidden="true">/</span><span>Articles</span></p>
  <h1>Articles</h1>
  <div class="a-intro">
    <p class="lead">Longer pieces that take one question about Bulgaria and answer it with official
    data, often from several sources at once.</p>
    <p>Each article is dated and keeps the figures it was written with. For the latest numbers,
    follow the links in each piece to the topic pages, which update every day. If we correct an
    article, the change is noted at the end of it and on the <a href="/corrections/">corrections page</a>.</p>
  </div>
  {latest.tabs("/articles/")}
  <ol class="a-list">
{items}
  </ol>
</article>
"""
    out["articles/index.html"] = page(
        "Articles | Bulgaria in Numbers",
        "Dated articles that answer one question about Bulgaria with official statistics, with charts "
        "and full sources.", "/articles/", body)
    out.update(redirects([("/articles/", "Articles")] + [(x["path"], x["title"]) for x in entries]))
    return out
