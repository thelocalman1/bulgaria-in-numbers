"""The population page. build_site passes in its shared page() wrapper."""
from __future__ import annotations

import nav
import viz

import html
import json

from common import ROOT
from chart import line_chart
import embed
from eurostat import COUNTRY, EU_MEMBERS, load_csv
import text_population as tp

DATA_DIR = ROOT / "data" / "population"
TABLE_YEARS = 15
RANK_YEARS = 10
BIRTHS_FROM = "1990"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/demo_gind/default/table?lang=en"


def load():
    data = load_csv(DATA_DIR / "population_change.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in data:
        by.setdefault((r["geo"], r["indic_de"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def ten_year_change(by: dict, year: str, years: int = RANK_YEARS) -> list[dict]:
    """Population change in % over `years` years to January 1 of `year`, EU countries with
    both figures, from the largest fall to the largest rise."""
    start = str(int(year) - years)
    out = []
    for g in EU_MEMBERS:
        s = {r["period"]: r["value"] for r in by.get((g, "JAN"), [])}
        if year in s and start in s:
            out.append({"geo": g, "change": 100 * (s[year] - s[start]) / s[start]})
    return sorted(out, key=lambda r: (r["change"], COUNTRY[r["geo"]]))


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    pop = by[("BG", "JAN")]
    births, deaths = by[("BG", "LBIRTH")], by[("BG", "DEATH")]
    nat, mig = by.get(("BG", "NATGROW"), []), by.get(("BG", "CNMIGRAT"), [])
    cur = pop[-1]
    prev = pop[-2] if len(pop) > 1 else None
    y = cur["period"]
    at = lambda s, p: next((r for r in s if r["period"] == p), None)  # noqa: E731
    by_year = births[-1]["period"]
    ranked = ten_year_change(by, y)
    e = html.escape

    lead = tp.headline_sentence(cur, prev)
    paras = [lead + " " + tp.peak_sentence(pop),
             tp.balance_sentence(births[-1], at(deaths, by_year), at(nat, by_year), at(mig, by_year)),
             tp.rank_sentence(ranked, RANK_YEARS, COUNTRY)]
    paras = [x.strip() for x in paras if x.strip()]

    mfmt = lambda t: f"{t / 1e6:g}M"  # noqa: E731
    opts = dict(tick_fmt=mfmt, value_fmt=lambda v: tp.num(v), hover_label=lambda p: f"Jan 1, {p}",
                floor_zero=False)
    series = [{"name": "Bulgaria", "key": "bg", "points": pop}]
    title = f"Population of Bulgaria on January 1, {pop[0]['period']} to {y}"
    chart = (line_chart(series, title, 720, 360, "wide",
                        x_label=lambda p: p if int(p) % 10 == 0 else None, **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          x_label=lambda p: p if int(p) % 20 == 0 else None, **opts))

    b_pts = [r for r in births if r["period"] >= BIRTHS_FROM]
    d_pts = [r for r in deaths if r["period"] >= BIRTHS_FROM]
    bd = [{"name": "Deaths", "key": "bg", "points": d_pts}, {"name": "Births", "key": "ea", "points": b_pts}]
    bd_title = f"Live births and deaths in Bulgaria, {b_pts[0]['period']} to {b_pts[-1]['period']}"
    kfmt = lambda t: f"{t / 1000:g}k"  # noqa: E731
    bd_opts = dict(tick_fmt=kfmt, value_fmt=lambda v: tp.num(v), hover_label=str)
    bd_chart = (line_chart(bd, bd_title, 720, 360, "wide",
                           x_label=lambda p: p if int(p) % 5 == 0 else None, **bd_opts)
                + line_chart(bd, bd_title, 360, 300, "narrow",
                             x_label=lambda p: p if int(p) % 10 == 0 else None, **bd_opts))

    idx = {k: {r["period"]: r for r in s} for k, s in by.items() if k[0] == "BG"}
    flags = set()

    def cell(ind, p):
        r = idx.get(("BG", ind), {}).get(p)
        if not r:
            return '<td class="na">n/a</td>'
        mark = ""
        if r["status"]:
            flags.update(r["status"])
            mark = f'<span class="flag" title="Eurostat flag: {e(r["status"])}">{e(r["status"])}</span>'
        return f"<td>{tp.num(r['value'])}{mark}</td>"

    years = [r["period"] for r in pop[-TABLE_YEARS:]]
    trows = "\n".join(
        f'<tr><th scope="row">{p}</th>{cell("JAN", p)}{cell("LBIRTH", p)}{cell("DEATH", p)}'
        f'{cell("NATGROW", p)}{cell("CNMIGRAT", p)}</tr>' for p in reversed(years))
    flag_words = {"b": "break in the series", "e": "estimated", "p": "provisional"}
    flag_note = ("<p class=\"note\">Letters next to a figure are Eurostat's flags: "
                 + ", ".join(f"{k} = {v}" for k, v in flag_words.items() if k in flags) + ".</p>"
                 if flags else "")

    top = max(abs(r["change"]) for r in ranked) if ranked else 1
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * abs(r["change"]) / top:.1f}%"></i></span>'
        f'<span class="v">{"+" if r["change"] > 0 else ""}{tp.pct(r["change"])}</span></li>' for r in ranked)
    missing = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in ranked}]
    missing_note = (" Eurostat has no figure yet for " + ", ".join(missing) + "." if missing else "")
    start = str(int(y) - RANK_YEARS)

    _chips = []
    if prev:
        _d = cur["value"] - prev["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d, 0)} people on {prev['period']}", 0))
    _trend = viz.trend(_chips, [r["value"] for r in pop], note=viz.record_note(pop, str),
                       caption=f"Residents on January 1, {pop[0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("population")}
  <h1>Population of Bulgaria</h1>
  <section class="hero">
    {embed.headline("population-headline", "/population/", "Population of Bulgaria", f"""
      <span class="num num-long">{tp.num(cur["value"])}</span>
      <span class="num-label">Residents on January 1, {y}</span>
      {_trend}""",
                    like="population")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>How the population has changed since {pop[0]['period']}</h2>
    {embed.block("population", "/population/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="hint">Residents on January 1 of each year, millions. The axis does not start at zero.</span>""",
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
  </section>

  <section class="block">
    <h2>{e(births_heading(births, deaths))}</h2>
    {embed.block("births-deaths", "/population/", bd_title,
                 f"""<span class="key s-bg"></span>Deaths <span class="key s-ea"></span>Births <span class="hint">Number per year, thousands.</span>""",
                 bd_chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>Who is counted as a resident</h2>
      <p>The figures cover people whose usual home is in Bulgaria, whatever their citizenship.
      Under the EU rules that Bulgaria follows, someone counts as a resident after living in the
      country for at least 12 months, or on arrival if they plan to stay that long. Bulgarians who
      have moved abroad for a year or more are not counted, and foreigners who live in Bulgaria are.
      Between censuses the National Statistical Institute estimates the population from births,
      deaths and migration, and it revises earlier years after each census, so figures here can
      differ from older publications.</p>
    </div>
    <div>
      <h2>Why migration is shown with adjustments</h2>
      <p>Many people who move abroad never tell the authorities, so migration is the hardest part
      of the population count to measure. Eurostat therefore works out the migration figure as the
      change in population minus births plus deaths. Any correction to the population count ends
      up in this figure as well, which is why Eurostat calls it net migration plus statistical
      adjustment. Arrivals and departures counted by the National Statistical Institute, with
      citizenship and age, are on the <a href="/migration/">migration page</a>.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year since {years[0]}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Residents on January 1</th><th scope="col">Births</th><th scope="col">Deaths</th><th scope="col">Births minus deaths</th><th scope="col">Net migration and adjustment</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Births, deaths and migration are totals for the whole year. The population on
    January 1 of the next year equals the figure for the year plus births minus deaths plus net
    migration and adjustment.</p>
    {flag_note}
    <p class="download"><a href="/data/population-change.csv" download>Download the full series as CSV</a> (from {pop[0]['period']}, all EU countries)</p>
  </section>

  <section class="block">
    <h2>Population change across the EU, {start} to {y}</h2>
    <p>Countries are listed from the largest fall to the largest rise between January 1, {start}
    and January 1, {y}.</p>
    {embed.visual("population-change-eu", "/population/", f"Population change across the EU, {start} to {y}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Change in the number of residents, %. Our calculation from Eurostat's figures.",
                  like="population")}
    <p class="note">Change in the number of residents, %. Our calculation from Eurostat's figures.{missing_note}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data supplied by the National Statistical Institute</dd>
      <dt>Dataset</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'Population change, demographic balance and crude rates at national level')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>Population on January 1 (JAN), live births (LBIRTH), deaths (DEATH), natural change (NATGROW), net migration plus statistical adjustment (CNMIGRAT)</dd>
      <dt>Latest period</dt><dd>Population on January 1, {y}; births and deaths for {by_year}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
    <p>Text is generated from the data by code. The population on January 1 is the same figure
    that the National Statistical Institute publishes for December 31 of the year before.
    Percentage changes and the EU ranking are our calculations.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": y, "lead": lead, "paras": paras,
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"Population of Bulgaria: {tp.millions(cur['value'])} on January 1, {y}"
    return page(page_title, lead, "/population/", body), summary


def births_heading(births: list[dict], deaths: list[dict]) -> str:
    start = first_gap_year(births, deaths)
    if start and start != deaths[-1]["period"]:
        return f"More deaths than births every year since {start}"
    return "Births and deaths each year"


def first_gap_year(births: list[dict], deaths: list[dict]) -> str | None:
    """First year of the current unbroken run of years with more deaths than births."""
    b = {r["period"]: r["value"] for r in births}
    run = None
    for r in deaths:
        p = r["period"]
        if p in b and r["value"] > b[p]:
            run = run or p
        elif p in b:
            run = None
    return run
