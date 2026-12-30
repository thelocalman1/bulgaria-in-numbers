"""The unemployment page. build_site passes in its shared page() wrapper."""
from __future__ import annotations

import nav
import viz

import html
import json

from common import ROOT, month_name, month_short
from chart import line_chart
import embed
import jobless
from eurostat import COUNTRY, EU_MEMBERS, load_csv
from text_templates import fmt_pct, trend_sentence
import text_unemployment as tu

DATA_DIR = ROOT / "data" / "unemployment"
CHART_MONTHS = 60
TABLE_MONTHS = 24
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/une_rt_m/default/table?lang=en"


def load():
    data = load_csv(DATA_DIR / "unemployment_rate.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in data:
        by.setdefault((r["geo"], r["age"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def ranking(by: dict, period: str) -> list[dict]:
    """EU countries with a 15-74 figure for the period, lowest first."""
    out = []
    for g in EU_MEMBERS:
        r = next((r for r in by.get((g, "TOTAL"), []) if r["period"] == period), None)
        if r:
            out.append(r)
    return sorted(out, key=lambda r: (r["value"], COUNTRY[r["geo"]]))


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    bg, ea, eu = by[("BG", "TOTAL")], by.get(("EA", "TOTAL"), []), by.get(("EU27_2020", "TOTAL"), [])
    bg_y, eu_y = by.get(("BG", "Y_LT25"), []), by.get(("EU27_2020", "Y_LT25"), [])
    cur = bg[-1]
    p = cur["period"]
    at = lambda s: next((r for r in s if r["period"] == p), None)  # noqa: E731
    ranked = ranking(by, p)
    pos = next(i for i, r in enumerate(ranked) if r["geo"] == "BG")
    ties = [COUNTRY[r["geo"]] for r in ranked if r["value"] == ranked[0]["value"]]
    lowest = " and ".join(ties)

    lead = tu.headline_sentence(cur)
    paras = [lead + " " + trend_sentence(bg),
             tu.comparison_sentence(cur, at(ea), at(eu), pos, len(ranked), lowest),
             tu.youth_sentence(at(bg_y) or (bg_y[-1] if bg_y else None), at(eu_y), cur)]
    paras = [x.strip() for x in paras if x.strip()]
    e = html.escape

    start = bg[-CHART_MONTHS]["period"] if len(bg) >= CHART_MONTHS else bg[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": [r for r in bg if r["period"] >= start]},
              {"name": "Euro area", "key": "ea", "points": [r for r in ea if r["period"] >= start]}]
    title = f"Unemployment rate, Bulgaria and euro area, {month_name(start)} to {month_name(p)}"
    chart = (line_chart(series, title, 720, 360, "wide", gap=("bg", "ea"))
             + line_chart(series, title, 360, 300, "narrow", gap=("bg", "ea")))

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(geo, age, period):
        r = idx.get((geo, age), {}).get(period)
        return f"<td>{fmt_pct(r['value'])}</td>" if r else '<td class="na">n/a</td>'

    trows = "\n".join(
        f'<tr><th scope="row">{month_short(r["period"])}</th>{cell("BG", "TOTAL", r["period"])}'
        f'{cell("EA", "TOTAL", r["period"])}{cell("EU27_2020", "TOTAL", r["period"])}'
        f'{cell("BG", "Y_LT25", r["period"])}</tr>'
        for r in reversed(bg[-TABLE_MONTHS:]))

    top = max(r["value"] for r in ranked)
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
        f'<span class="v">{fmt_pct(r["value"])}</span></li>' for r in ranked)
    missing = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in ranked}]
    missing_note = (f" Eurostat has no figure for {month_name(p)} yet for " + ", ".join(missing) + "."
                    if missing else "")

    _prev = bg[-2] if len(bg) > 1 else None
    _chips = []
    if _prev:
        _d = cur["value"] - _prev["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts on {month_short(_prev['period'])}"))
    if at(ea):
        _d = cur["value"] - at(ea)["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts vs euro area"))
    _trend = viz.trend(_chips, [r["value"] for r in bg[-24:]], note=viz.record_note(bg, month_name),
                       caption=f"Last two years, {month_short(bg[-24:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("unemployment")}
  <h1>Unemployment in Bulgaria</h1>
  <section class="hero">
    {embed.headline("unemployment-headline", "/unemployment/", "Unemployment in Bulgaria", f"""
      <span class="num">{fmt_pct(cur['value'])}</span>
      <span class="num-label">Unemployment rate, {month_name(p)}, seasonally adjusted</span>
      {_trend}""",
                    like="unemployment")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>Five years of unemployment compared with the euro area</h2>
    {embed.block("unemployment", "/unemployment/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area """ + viz.GAP_KEYS + f"""<span class="hint">Unemployed as a share of the labour force, ages 15 to 74, %, seasonally adjusted.</span>""",
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>Who counts as unemployed</h2>
      <p>Eurostat uses the definition of the International Labour Organization. A person aged 15
      to 74 is unemployed if they had no work at all during the survey week, could start a job
      within the next two weeks and had looked for work in the past four weeks. People who have
      stopped looking, students who are not seeking a job and retired people are outside the
      labour force, so they are not counted in either part of the rate.</p>
    </div>
    <div>
      <h2>Why the Employment Agency reports a different rate</h2>
      <p>The figures here come from the Labour Force Survey, which Bulgaria's National Statistical
      Institute carries out by interviewing households. The Employment Agency publishes its own
      monthly rate based on the people registered at its labour offices. Some registered people
      would not count as unemployed in the survey and many jobseekers never register, so the two
      rates do not match. This page uses the survey rate because it is measured the same way in
      every EU country.</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month for the last two years</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria</th><th scope="col">Euro area</th><th scope="col">EU</th><th scope="col">Bulgaria, under 25</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/unemployment-rate.csv" download>Download the full series as CSV</a> (from {month_name(bg[0]['period'])}, all EU countries)</p>
  </section>

{jobless.section("/unemployment/", fmt_date) if jobless.available() else ""}

  <section class="block">
    <h2>Unemployment across the EU in {month_name(p)}</h2>
    <p>Countries are listed from the lowest rate to the highest. Rates are seasonally adjusted, so
    a country with many summer jobs does not look better in July than in January.</p>
    {embed.visual("unemployment-eu", "/unemployment/", f"Unemployment across the EU, {month_name(p)}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Unemployed as a share of the labour force, ages 15 to 74, seasonally adjusted.",
                  like="unemployment")}
    <p class="note">Unemployed as a share of the labour force, ages 15 to 74, %.{missing_note}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from Labour Force Survey data supplied by the National Statistical Institute</dd>
      <dt>Dataset</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'Unemployment by sex and age, monthly data')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>Seasonally adjusted (SA), both sexes (T), percentage of the labour force (PC_ACT), ages 15 to 74 (TOTAL) and under 25 (Y_LT25). Euro area is Eurostat's {e(meta['euro_area_code'])} aggregate. EU is EU27_2020.</dd>
      {jobless.source_row(fmt_date) if jobless.available() else ""}
      <dt>Latest period</dt><dd>{month_name(p)}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
    <p>Text is generated from the data by code. Rates are shown to one decimal place, as Eurostat
    publishes them. Monthly figures are revised as new survey results come in, so earlier months
    on this page can change slightly from one update to the next.</p>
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
    summary = {"value": cur["value"], "period": p, "lead": lead, "paras": paras,
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"Unemployment in Bulgaria: {fmt_pct(cur['value'])} in {month_name(p)}"
    return page(page_title, lead, "/unemployment/", body), summary
