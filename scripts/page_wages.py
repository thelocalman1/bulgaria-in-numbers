"""The average wage half of the wages page (/wages/). page_pay.py puts it together
with the minimum wage half; this module only returns HTML fragments."""
from __future__ import annotations

import csv
import html
import json

from common import ROOT
from chart import line_chart
import embed
import viz
import text_wages as tw

DATA_DIR = ROOT / "data" / "wages"
TABLE_QUARTERS = 8
EUROSTAT_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/nama_10_fte/default/table?lang=en"
COUNTRY = {"AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CY": "Cyprus", "CZ": "Czechia",
           "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EL": "Greece", "ES": "Spain",
           "FI": "Finland", "FR": "France", "HR": "Croatia", "HU": "Hungary", "IE": "Ireland",
           "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "MT": "Malta",
           "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden",
           "SI": "Slovenia", "SK": "Slovakia"}


def _csv(name):
    with (DATA_DIR / name).open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def load():
    q = sorted(_csv("average_wage_quarterly.csv"), key=lambda r: r["period"])
    eu = _csv("eu_salary_fte.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return q, eu, meta


def hicp_quarter_average(hicp_bg: list[dict], period: str) -> float | None:
    """Mean of the three monthly annual HICP rates in a quarter, or None if a month is missing."""
    y, q = period[:4], int(period[-1])
    months = {f"{y}-{m:02d}" for m in range(3 * q - 2, 3 * q + 1)}
    vals = [r["value"] for r in hicp_bg if r["period"] in months]
    return round(sum(vals) / 3, 1) if len(vals) == 3 else None


def eu_ranking(eu: list[dict]):
    bg_years = [r["period"] for r in eu if r["geo"] == "BG"]
    year = max(bg_years)
    ranked = sorted((r for r in eu if r["period"] == year), key=lambda r: -r["value"])
    return year, ranked


def parts(fmt_date, hicp_bg: list[dict]) -> dict:
    q, eu, meta = load()
    nsi, es = meta["nsi"], meta["eurostat"]
    by_p = {r["period"]: r for r in q}
    cur = q[-1]
    prev = by_p.get(tw.year_before(cur["period"]))
    infl = hicp_quarter_average(hicp_bg, cur["period"])
    lead = tw.headline_sentence(cur, prev)
    paras = [lead, tw.inflation_sentence(cur, prev, infl), tw.spread_sentence()]
    paras = [p for p in paras if p]
    year, ranked = eu_ranking(eu)
    e = html.escape

    series = [{"name": "Bulgaria", "key": "bg", "points": q}]
    title = (f"Average monthly gross wage in Bulgaria, euros, {tw.quarter_short(q[0]['period'])} "
             f"to {tw.quarter_short(cur['period'])}")
    opts = dict(tick_fmt=lambda t: f"€{t:,.0f}", value_fmt=tw.eur,
                x_label=lambda p: p[:4] if p.endswith("Q1") else None, hover_label=tw.quarter_short)
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow", **opts))

    def growth_cell(r):
        g = tw.growth(r, by_p.get(tw.year_before(r["period"])))
        return '<td class="na">n/a</td>' if g is None else f"<td>{'+' if g >= 0 else ''}{tw.pct(g)}</td>"

    trows = "\n".join(
        f'<tr><th scope="row">{tw.quarter_short(r["period"])}</th><td>{tw.eur(r["value"])}</td>{growth_cell(r)}</tr>'
        for r in reversed(q[-TABLE_QUARTERS:]))

    top = ranked[0]["value"]
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
        f'<span class="v">{tw.eur(r["value"])}</span></li>' for r in ranked)
    missing = sorted(set(COUNTRY) - {r["geo"] for r in ranked})
    missing_note = (f" Eurostat has no {year} figure yet for " + ", ".join(COUNTRY[g] for g in missing) + "."
                    if missing else "")

    _chips = []
    if prev:
        _d = viz.pct_change(cur["value"], prev["value"])
        _chips.append(viz.chip(_d, f"{viz.signed(_d)}% on a year earlier"))
    _trend = viz.trend(_chips, [r["value"] for r in q],
                       caption=f"Quarterly, {tw.quarter_short(q[0]['period'])} to {tw.quarter_short(cur['period'])}")
    figure = embed.headline("average-wage-headline", "/wages/", "Average wage in Bulgaria", f"""
      <span class="num">{tw.eur(cur['value'])}</span>
      <span class="num-label">Average monthly wage before tax, {tw.quarter_months(cur['period'])}</span>
      {_trend}""",
                            like="average-wage",
                            after='\n      <a class="fig-link" href="#average">Average wage figures</a>')
    sections = f"""
  <section class="block">
    <h3>How the average monthly wage has grown since {q[0]['period'][:4]}</h3>
    {embed.block("average-wage", "/wages/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="hint">Average gross wage per month, euros, by quarter.</span>""",
                 chart, f"{nsi['institution']}, {nsi['file']}, retrieved {fmt_date(nsi['retrieved'])}",
                 nsi["page_url"])}
  </section>

  <section class="block two">
    <div>
      <h3>What the figure counts</h3>
      <p>The National Statistical Institute (NSI) averages the gross pay of everyone working under
      an employment contract, before income tax and the employee's social security contributions
      are taken off. People who work for themselves or are paid under civil contracts are not
      included. Bulgaria adopted the euro in January 2026, and NSI converts the wages paid in
      earlier years from leva at the fixed rate of 1.95583 leva to the euro.</p>
    </div>
    <div>
      <h3>Why the fourth quarter leaves out bonuses</h3>
      <p>Many employers pay annual bonuses in December, and NSI publishes the October to December
      average twice, once with these bonuses and once without. This page uses the figure without
      them, so that every quarter is measured the same way and the chart does not jump each
      winter.</p>
    </div>
  </section>

  <section class="block">
    <h3>Quarter by quarter for the last two years</h3>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">Average monthly wage</th><th scope="col">Change on a year earlier</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/average-wage-quarterly.csv" download>Download the full series as CSV</a> (from {tw.quarter_short(q[0]['period'])})</p>
  </section>

  <section class="block">
    <h3>Full-time pay in Bulgaria and the rest of the EU, {year}</h3>
    <p>{e(tw.eu_sentence(year, ranked, COUNTRY))}</p>
    <p>These are amounts in euros. Prices in Bulgaria are lower than in most of the EU, so the gap in
    what a salary buys is smaller than the gap shown here. Eurostat's yearly figure is calculated
    differently from NSI's monthly average, which is why the two do not match exactly.</p>
    {embed.visual("salaries-eu", "/wages/", f"Full-time pay across the EU, {year}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Average yearly salary per employee, adjusted to a full-time job, euros.",
                  source=f"Eurostat, dataset {es['dataset']}, retrieved {fmt_date(es['retrieved'])}", source_url=EUROSTAT_BROWSER)}
    <p class="note">Average yearly salary per employee, adjusted to a full-time job, euros.{missing_note}</p>
    <p class="download"><a href="/data/eu-salary-full-time.csv" download>Download the EU figures as CSV</a> (from {min(r['period'] for r in eu)})</p>
  </section>
"""
    source = f"""
    <dl>
      <dt>Institution</dt><dd>{e(nsi['institution'])}</dd>
      <dt>Table</dt><dd><a href="{e(nsi['page_url'])}">Average monthly wages and salaries of employees under labour contract</a>, quarterly, in euros. Total for all economic activities, from the time series file <a href="{e(nsi['file_url'])}">{e(nsi['file'])}</a></dd>
      <dt>Latest period</dt><dd>{tw.quarter_months(cur['period'])}</dd>
      <dt>File updated by NSI</dt><dd>{fmt_date(_http_date(nsi.get('file_last_modified', '')))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(nsi['retrieved'])}</dd>
      <dt>EU comparison</dt><dd>Eurostat, <a href="{EUROSTAT_BROWSER}">{e(es['dataset_label'])}</a>, code {e(es['dataset'])}, euros, latest year {year}. Updated by Eurostat {fmt_date(es.get('eurostat_updated', ''))}, retrieved {fmt_date(es['retrieved'])}, <a href="{e(es['query_url'])}">API query</a></dd>
      <dt>Inflation comparison</dt><dd>Average of the three monthly annual HICP rates for Bulgaria in the quarter, from Eurostat dataset prc_hicp_minr, as on the <a href="/inflation/">inflation page</a></dd>
    </dl>
    <p>Wages are shown in whole euros, as NSI publishes them. Year-on-year changes are calculated from the published figures.</p>
"""
    summary = {"value": cur["value"], "period": cur["period"], "lead": lead, "paras": paras,
               "source": {"label": f"{nsi['institution']}, {nsi['file']}", "url": nsi["page_url"],
                          "retrieved": nsi["retrieved"]}}
    return {"figure": figure, "paras": paras, "sections": sections, "source": source,
            "summary": summary}


def _http_date(s: str) -> str:
    """'Thu, 12 Nov 2026 11:19:40 GMT' -> '2026-11-12'."""
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(s).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""
