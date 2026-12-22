"""The GDP per person page. build_site passes in its shared page() wrapper."""
from __future__ import annotations

import nav
import viz

import html
import json

from common import ROOT
from chart import line_chart
import embed
import ranks
from eurostat import COUNTRY, EU_MEMBERS, load_csv
import text_gdp as tg

DATA_DIR = ROOT / "data" / "gdp"
TABLE_YEARS = 12
INDEX_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_ppp_ind_1/default/table?lang=en"
MONEY_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/nama_10_pc/default/table?lang=en"


def load():
    index = load_csv(DATA_DIR / "gdp_aic_pps_index.csv")
    money = load_csv(DATA_DIR / "gdp_per_person.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in index:
        by.setdefault((r["geo"], r["ppp_cat"]), []).append(r)
    for r in money:
        by.setdefault((r["geo"], r["unit"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def ranking(by: dict, period: str) -> list[dict]:
    out = [r for g in EU_MEMBERS for r in by.get((g, "GDP"), []) if r["period"] == period]
    return sorted(out, key=lambda r: (r["value"], r["geo"] != "BG", COUNTRY[r["geo"]]))


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    gdp, aic = by[("BG", "GDP")], by.get(("BG", "A01"), [])
    cur = gdp[-1]
    y = cur["period"]
    last = lambda k: by.get(k, [None])[-1]  # noqa: E731
    at = lambda s, p: next((r for r in s if r["period"] == p), None)  # noqa: E731
    ranked = ranking(by, y)
    e = html.escape

    lead = tg.headline_sentence(cur)
    paras = [lead + " " + tg.rank_sentence(ranked, COUNTRY) + " " + tg.history_sentence(gdp),
             tg.aic_sentence(at(aic, y) or (aic[-1] if aic else None), cur),
             tg.money_sentence(last(("BG", "CP_EUR_HAB")), last(("EU27_2020", "CP_EUR_HAB")),
                               last(("BG", "CP_PPS_EU27_2020_HAB")), last(("EU27_2020", "CP_PPS_EU27_2020_HAB")))]
    paras = [" ".join(x.split()) for x in paras if x.strip()]

    eu_line = [{"period": r["period"], "value": 100.0, "status": ""} for r in gdp]
    series = [{"name": "Bulgaria", "key": "bg", "points": gdp},
              {"name": "EU average", "key": "ea", "points": eu_line}]
    title = f"GDP per person in purchasing power standards, Bulgaria, EU = 100, {gdp[0]['period']} to {y}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}", value_fmt=lambda v: f"{v:.0f}", hover_label=str)
    chart = (line_chart(series, title, 720, 360, "wide",
                        x_label=lambda p: p if int(p) % 5 == 0 else None, **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          x_label=lambda p: p if int(p) % 10 == 0 else None, **opts))

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}
    provisional = False

    def cell(key, p, fmt):
        nonlocal provisional
        r = idx.get(key, {}).get(p)
        if not r:
            return '<td class="na">n/a</td>'
        star = ""
        if "p" in r["status"]:
            provisional = True
            star = '<span class="flag" title="Provisional">*</span>'
        return f"<td>{fmt(r['value'])}{star}</td>"

    years = sorted({r["period"] for r in gdp} | {r["period"] for r in by.get(("BG", "CP_EUR_HAB"), [])})
    trows = "\n".join(
        f'<tr><th scope="row">{p}</th>{cell(("BG", "GDP"), p, tg.idx)}{cell(("BG", "A01"), p, tg.idx)}'
        f'{cell(("BG", "CP_EUR_HAB"), p, tg.eur)}{cell(("EU27_2020", "CP_EUR_HAB"), p, tg.eur)}</tr>'
        for p in reversed(years[-TABLE_YEARS:]))

    top = max(r["value"] for r in ranked)
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
        f'<span class="v">{r["value"]:.0f}</span></li>' for r in ranked)
    missing = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in ranked}]
    missing_note = (f" Eurostat has no figure for {y} yet for " + ", ".join(missing) + "." if missing else "")
    im, mm = meta["index"], meta["money"]

    consumption = ""
    if aic:
        ay = aic[-1]["period"]
        ar = ranks.order({g: r["value"] for g in EU_MEMBERS for r in by.get((g, "A01"), []) if r["period"] == ay})
        if len(ar) >= 5:
            consumption = f"""
  <section class="block">
    <h2>Consumption per person across the EU in {ay}</h2>
    <p>{e(f"What people in Bulgaria use came to {tg.idx(aic[-1]['value'])} of the EU average, {ranks.phrase(ar, 'lowest')}. ")}This
    ranking says more about living standards than GDP does. Countries are listed from the lowest figure to the highest.</p>
    {embed.visual("consumption-eu", "/gdp-per-person/", f"Consumption per person across the EU, {ay}", f"""<ol class="ranking">
{ranks.bars(ar, lambda v: f"{v:.0f}")}
    </ol>""",
                  legend="Actual individual consumption in purchasing power standards, EU average = 100.",
                  like="gdp-per-person")}
    <p class="note">Actual individual consumption per person in purchasing power standards, EU average = 100.{ranks.missing(ar, ay)}</p>
  </section>
"""

    _chips = []
    if len(gdp) > 1:
        _d = cur["value"] - gdp[-2]["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d, 0)} pts on {gdp[-2]['period']}", 0))
    _chips.append(viz.chip(cur["value"] - 100, f"{viz.signed(cur['value'] - 100, 0)} pts vs EU average", 0))
    _trend = viz.trend(_chips, [r["value"] for r in gdp], note=viz.record_note(gdp, str),
                       caption=f"EU average = 100, {gdp[0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("gdp")}
  <h1>GDP per person in Bulgaria compared with the EU</h1>
  <section class="hero">
    {embed.headline("gdp-per-person-headline", "/gdp-per-person/", "GDP per person in Bulgaria", f"""
      <span class="num">{tg.idx(cur['value'])}</span>
      <span class="num-label">GDP per person as a share of the EU average, adjusted for prices, {y}{tg.prov(cur)}</span>
      {_trend}""",
                    like="gdp-per-person")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>How far Bulgaria has closed the gap since {gdp[0]['period']}</h2>
    {embed.block("gdp-per-person", "/gdp-per-person/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU average """ + viz.GAP_KEYS + f"""<span class="hint">GDP per person in purchasing power standards, EU average = 100.</span>""",
                 chart, f"Eurostat, dataset {meta['index']['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 INDEX_BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>What purchasing power standards are</h2>
      <p>A euro buys more in Sofia than in Paris or Copenhagen. To compare living standards,
      Eurostat converts each country's figures into purchasing power standards (PPS), an
      artificial currency in which one unit buys the same amount of goods and services in every
      country. A figure of 100 is the EU average, so 50 would mean half of it. The comparison
      shows how far apart countries are in a given year. It is less suited to tracking small
      changes from one year to the next, because the price surveys behind it carry some error.</p>
    </div>
    <div>
      <h2>Why GDP is not the same as household income</h2>
      <p>Gross domestic product (GDP) is the value of everything produced in the country in a
      year. Part of it goes to company profits, some of which leave the country, and part goes to
      investment, so GDP per person is not money that each resident receives. Actual individual
      consumption counts what households use, whether they pay for it themselves or the state pays,
      and Eurostat describes it as better suited to measuring the material well-being of
      households. Both are shown here.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year since {years[-TABLE_YEARS:][0]}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">GDP per person, EU = 100</th><th scope="col">Consumption per person, EU = 100</th><th scope="col">GDP per person, euros</th><th scope="col">EU, euros</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">The first two columns are adjusted for prices (PPS). The euro columns use
    current prices and market exchange rates.{' <span class="flag">*</span> Provisional.' if provisional else ''}</p>
    <p class="download"><a href="/data/gdp-aic-pps-index.csv" download>Download the EU comparison as CSV</a> (from {gdp[0]['period']}, all EU countries) &middot; <a href="/data/gdp-per-person.csv" download>Download GDP per person in euros and PPS as CSV</a></p>
  </section>

  <section class="block">
    <h2>GDP per person across the EU in {y}</h2>
    <p>Countries are listed from the lowest figure to the highest. Luxembourg and Ireland stand
    out because many people who work in Luxembourg live in neighboring countries, and because the
    profits of large multinational companies are booked in Ireland.</p>
    {embed.visual("gdp-eu", "/gdp-per-person/", f"GDP per person across the EU, {y}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="In purchasing power standards, EU average = 100.",
                  like="gdp-per-person")}
    <p class="note">GDP per person in purchasing power standards, EU average = 100.{missing_note}</p>
  </section>
{consumption}
  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, with national accounts data from the National Statistical Institute</dd>
      <dt>EU comparison</dt><dd><a href="{INDEX_BROWSER}">{e(im.get('dataset_label') or 'Purchasing power parities and real expenditures')}</a>, code {e(im['dataset'])}, volume index of real expenditure per person in PPS (VI_PPS_EU27_2020_HAB), EU27_2020 = 100, gross domestic product (GDP) and actual individual consumption (A01). Updated by Eurostat {fmt_date(im.get('eurostat_updated', ''))}. <a href="{e(im['query_url'])}">API query</a></dd>
      <dt>Euro amounts</dt><dd><a href="{MONEY_BROWSER}">{e(mm.get('dataset_label') or 'GDP and main components per capita')}</a>, code {e(mm['dataset'])}, GDP (B1GQ) in euros per person (CP_EUR_HAB) and PPS per person (CP_PPS_EU27_2020_HAB). Updated by Eurostat {fmt_date(mm.get('eurostat_updated', ''))}. <a href="{e(mm['query_url'])}">API query</a></dd>
      <dt>Latest period</dt><dd>{y}{tg.prov(cur)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Eurostat rounds the index to whole numbers. Its
    earlier comparison table, prc_ppp_ind, which used the older classification of consumer
    spending (COICOP 1999), stopped with 2024 data, and the series now comes from prc_ppp_ind_1.
    Shares of the EU figure in euros are our calculation.</p>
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
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead, "paras": paras,
               "source": {"label": f"Eurostat, dataset {im['dataset']}", "url": INDEX_BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"GDP per person in Bulgaria: {tg.idx(cur['value'])} of the EU average in {y}"
    return page(page_title, lead, "/gdp-per-person/", body), summary
