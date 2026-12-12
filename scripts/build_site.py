"""Build the static site from data/ into site/."""
from __future__ import annotations

import csv
import html
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, SITE_DIR, STATIC_DIR, month_name, month_short  # noqa: E402
from chart import line_chart  # noqa: E402
import text_templates as tt  # noqa: E402

SITE_URL = "https://bulgariainnumbers.eu"
CHART_MONTHS = 60
TABLE_MONTHS = 24
GEO_NAMES = {"BG": "Bulgaria", "EA": "Euro area", "EU27_2020": "EU"}
DATABROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"


def load():
    with (DATA_DIR / "hicp_annual_rate.csv").open(newline="") as f:
        rows = [{"geo": r["geo"], "period": r["period"], "value": float(r["value"]),
                 "status": r["status"]} for r in csv.DictReader(f)]
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by_geo = {}
    for r in rows:
        by_geo.setdefault(r["geo"], []).append(r)
    for s in by_geo.values():
        s.sort(key=lambda r: r["period"])
    return by_geo, meta


def year_before(period: str) -> str:
    y, m = period.split("-")
    return f"{int(y) - 1}-{m}"


def fmt_date(iso: str) -> str:
    """'2026-12-11' or ISO timestamp -> 'December 11, 2026'."""
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")) if iso else None
    return d.strftime("%B %-d, %Y") if d else "[NEEDS SOURCE]"


def asset_version() -> str:
    """Short hash of the static assets, added to their URLs so browsers fetch new versions."""
    import hashlib
    h = hashlib.sha256()
    for f in sorted(STATIC_DIR.rglob("*")):
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


ASSET_V = asset_version()

# Runs in <head> before the page paints, so a saved choice never flashes the wrong colors.
# With no saved choice the CSS follows the system setting (prefers-color-scheme).
THEME_BOOT = ("try{var t=localStorage.getItem('theme');"
              "if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}")
THEME_BUTTON = (
    '<button class="theme-toggle" type="button" aria-label="Switch between light and dark mode" '
    'title="Light or dark mode">'
    '<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>'
    '<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'
    '</svg></button>')


def page(title: str, description: str, path: str, body: str) -> str:
    e = html.escape
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{SITE_URL}{path}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#FAFAF7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#141416" media="(prefers-color-scheme: dark)">
<script>{THEME_BOOT}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Merriweather:wght@400;700;900&display=swap" rel="stylesheet">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" href="/assets/logo.svg?v={ASSET_V}" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/style.css?v={ASSET_V}">
</head>
<body>
<header class="site-head wrap">
  <a class="brand" href="/"><img src="/assets/logo.svg?v={ASSET_V}" width="28" height="28" alt=""><b>Bulgaria</b> <span>in Numbers</span></a>
  <nav><a href="/inflation/">Inflation</a>{THEME_BUTTON}</nav>
</header>
<main class="wrap">
{body}
</main>
<footer class="site-foot wrap">
  <p>Bulgaria in Numbers explains Bulgaria through official statistics. Every figure is pulled
  by code from the source named beside it. <a href="/corrections/">Corrections</a></p>
</footer>
<script src="/assets/theme.js?v={ASSET_V}" defer></script>
<script src="/assets/chart.js?v={ASSET_V}" defer></script>
</body>
</html>
"""


def inflation_page(by_geo, meta) -> tuple[str, dict]:
    bg, ea, eu = by_geo["BG"], by_geo.get("EA", []), by_geo.get("EU27_2020", [])
    cur = bg[-1]
    ya = year_before(cur["period"])
    ea_cur = next((r for r in reversed(ea) if r["period"] == cur["period"]), None)
    eu_last = eu[-1] if eu else None
    flash = cur["status"] == "e"

    lead = tt.headline_sentence(cur, ya)
    paras = [lead + " " + tt.trend_sentence(bg), tt.basket_sentence(cur, ya),
             tt.comparison_sentence(cur, ea_cur, eu_last)]
    paras = [p.strip() for p in paras if p.strip()]

    start = bg[-CHART_MONTHS]["period"] if len(bg) >= CHART_MONTHS else bg[0]["period"]
    chart_series = [
        {"name": "Bulgaria", "key": "bg",
         "points": [r for r in bg if r["period"] >= start]},
        {"name": "Euro area", "key": "ea",
         "points": [r for r in ea if r["period"] >= start]},
    ]
    chart_title = f"Annual inflation, Bulgaria and euro area, {month_name(start)} to {month_name(cur['period'])}"
    chart = (line_chart(chart_series, chart_title, 720, 360, "wide")
             + line_chart(chart_series, chart_title, 360, 300, "narrow"))

    idx = {g: {r["period"]: r for r in s} for g, s in by_geo.items()}

    def cell(g, p):
        r = idx.get(g, {}).get(p)
        if not r:
            return '<td class="na">n/a</td>'
        star = '<span class="flag" title="Flash estimate">*</span>' if r["status"] == "e" else ""
        return f"<td>{tt.fmt_pct(r['value'])}{star}</td>"

    trows = "\n".join(
        f"<tr><th scope=\"row\">{month_short(r['period'])}</th>{cell('BG', r['period'])}"
        f"{cell('EA', r['period'])}{cell('EU27_2020', r['period'])}</tr>"
        for r in reversed(bg[-TABLE_MONTHS:]))
    any_flash = any(r["status"] == "e" for s in by_geo.values() for r in s[-TABLE_MONTHS:])

    flash_note = ('<p class="badge">Flash estimate. Eurostat publishes the final figure '
                  'around the middle of the following month.</p>') if flash else ""
    e = html.escape
    body = f"""
<article class="indicator">
  <p class="kicker">Prices</p>
  <h1>Inflation in Bulgaria</h1>
  <section class="hero">
    <div class="figure">
      <span class="num">{tt.fmt_pct(cur['value'])}</span>
      <span class="num-label">Annual inflation, {month_name(cur['period'])}</span>
      {flash_note}
    </div>
    <div class="explain">
      {''.join(f'<p>{e(p)}</p>' for p in paras)}
    </div>
  </section>

  <section class="block">
    <h2>Five years of price growth compared with the euro area</h2>
    <p class="legend"><span class="key s-bg"></span>Bulgaria
       <span class="key s-ea"></span>Euro area
       <span class="hint">Annual rate of change, %. A hollow dot marks a flash estimate.</span></p>
    <div class="chart-wrap">{chart}<div class="tip" hidden></div></div>
  </section>

  <section class="block two">
    <div>
      <h2>Why we use the EU's harmonized index</h2>
      <p>This page uses the Harmonised Index of Consumer Prices (HICP), which every EU country
      calculates the same way so that rates can be compared. Bulgaria's National Statistical
      Institute also publishes a national consumer price index (CPI). The CPI weights goods and
      services by what Bulgarian households spend, while the HICP counts all consumer spending
      inside the country, including by foreign tourists. Because of this the two rates often
      differ, and news reports in Bulgaria usually quote the CPI.</p>
    </div>
    <div>
      <h2>What the inflation rate measures</h2>
      <p>The annual rate compares the price of a fixed basket of goods and services with the
      same month a year earlier. It is an average. Your own costs can rise faster or slower
      depending on how much of your budget goes on food, energy or rent.</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month for the last two years</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria</th><th scope="col">Euro area</th><th scope="col">EU</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    {'<p class="note"><span class="flag">*</span> Flash estimate, subject to revision.</p>' if any_flash else ''}
    <p class="download"><a href="/data/inflation-hicp-annual-rate.csv" download>Download the full series as CSV</a> (from {month_name(bg[0]['period'])})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union</dd>
      <dt>Dataset</dt><dd><a href="{DATABROWSER}">{e(meta.get('dataset_label') or 'HICP, monthly data (annual rate of change)')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>All items (coicop18 TOTAL), annual rate of change (RCH_A). Euro area is the changing composition aggregate (EA). EU is EU27_2020.</dd>
      <dt>Latest period</dt><dd>{month_name(cur['period'])}{' (flash estimate)' if flash else ''}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
    <p>Text is generated from the data by code. Figures are rounded to one decimal place, as Eurostat publishes them.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": cur["period"], "flash": flash, "lead": lead}
    title = f"Inflation in Bulgaria: {tt.fmt_pct(cur['value'])} in {month_name(cur['period'])}"
    return page(title, lead, "/inflation/", body), summary


def home_page(inf: dict) -> str:
    e = html.escape
    body = f"""
<section class="qotm">
  <p class="kicker">Question of the month</p>
  <h1>How fast are prices rising in Bulgaria?</h1>
  <p class="answer">{e(inf['lead'])}</p>
  <p><a class="more" href="/inflation/">See the inflation figures and how they compare with the euro area</a></p>
</section>
<section class="block numbers">
  <h2>Numbers to know</h2>
  <a class="tile" href="/inflation/">
    <span class="num">{tt.fmt_pct(inf['value'])}</span>
    <span class="num-label">Annual inflation, {month_name(inf['period'])}{' (flash)' if inf['flash'] else ''}</span>
  </a>
</section>
"""
    return page("Bulgaria in Numbers", "Bulgaria explained through official statistics, in plain English.", "/", body)


def corrections_page() -> str:
    body = """
<article class="indicator">
  <h1>Corrections</h1>
  <p>When we get something wrong, we fix it and record the change here with the date.</p>
  <p>No corrections so far.</p>
</article>
"""
    return page("Corrections | Bulgaria in Numbers", "Dated record of corrections.", "/corrections/", body)


def main() -> int:
    by_geo, meta = load()
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    shutil.copytree(STATIC_DIR, SITE_DIR)
    inf_html, summary = inflation_page(by_geo, meta)
    for path, content in [("inflation/index.html", inf_html), ("index.html", home_page(summary)),
                          ("corrections/index.html", corrections_page())]:
        out = SITE_DIR / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content)
    (SITE_DIR / "data").mkdir(exist_ok=True)
    shutil.copy(DATA_DIR / "hicp_annual_rate.csv", SITE_DIR / "data" / "inflation-hicp-annual-rate.csv")
    print(f"Built site at {SITE_DIR} ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
