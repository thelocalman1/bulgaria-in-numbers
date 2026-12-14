"""The wages page (/wages/): the average wage and the minimum wage on one page.

Each half is built by its own module (page_wages.py, page_minwage.py) from its own data,
and this module only arranges the pieces. It also writes small redirect pages for the old
addresses /average-wage/ and /minimum-wage/, so links shared before the merge still work.
"""
from __future__ import annotations

import nav

import html
from datetime import date

import page_minwage
import page_wages
import text_minwage as tm
import text_wages as tw

PATH = "/wages/"
# Old address -> section of the new page. The .htaccess file sends a permanent (301)
# redirect where the server allows it; the HTML page is the fallback if it does not.
OLD_PATHS = {"average-wage": "average", "minimum-wage": "minimum"}


def build(page, fmt_date, hicp_bg: list[dict], today: date | None = None) -> tuple[str, dict, dict]:
    avg = page_wages.parts(fmt_date, hicp_bg)
    mw = page_minwage.parts(fmt_date, avg["summary"], tw.quarter_months, today)
    e = html.escape
    paras = avg["paras"] + mw["paras"]

    body = f"""
<article class="indicator">
  {nav.kicker("wages")}
  <h1>Wages in Bulgaria</h1>
  <section class="hero">
    <div class="figures">
      {avg['figure']}
      {mw['figure']}
    </div>
    <div class="explain">
      {''.join(f'<p>{e(p)}</p>' for p in paras)}
    </div>
  </section>

  <section class="part" id="average">
    <h2 class="part-title">The average wage</h2>
  </section>
{avg['sections']}

  <section class="part" id="minimum">
    <h2 class="part-title">The minimum wage</h2>
  </section>
{mw['sections']}

  <section class="block source">
    <h2>Sources and method</h2>
    <h3>Average wage</h3>
{avg['source']}
    <h3>Minimum wage</h3>
{mw['source']}
    <p>Text is generated from the data by code.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The average wage data is published by the
    National Statistical Institute of Bulgaria. The EU comparisons and the minimum wage history are
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    a, m = avg["summary"], mw["summary"]
    title = f"Wages in Bulgaria: average {tw.eur(a['value'])}, minimum {tm.eur(m['value'])} a month"
    return page(title, a["lead"], PATH, body), a, m


def redirects(site_url: str) -> dict[str, str]:
    """Files for the old addresses: a 301 rule for Apache and an HTML fallback."""
    out = {}
    for old, anchor in OLD_PATHS.items():
        target = f"{PATH}#{anchor}"
        out[f"{old}/.htaccess"] = (
            "# This page moved to /wages/ in December 2026.\n"
            "<IfModule mod_rewrite.c>\n"
            "RewriteEngine On\n"
            f"RewriteRule ^ {site_url}{target} [R=301,NE,L]\n"
            "</IfModule>\n")
        out[f"{old}/index.html"] = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved to Wages in Bulgaria</title>
<link rel="canonical" href="{site_url}{PATH}">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={target}">
<script>location.replace("{target}")</script>
</head>
<body>
<p>This page has moved to <a href="{target}">Wages in Bulgaria</a>.</p>
</body>
</html>
"""
    return out
