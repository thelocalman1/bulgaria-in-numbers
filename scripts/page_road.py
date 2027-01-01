"""The road safety page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/road/ (Eurostat sdg_11_40 and
tran_sf_roadus, and the Ministry of Interior's monthly road accident reports)."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import ranks
import road_police
import road_report
import viz
from chart import line_chart
from common import ROOT, MONTHS
from eurostat import EU_MEMBERS

DATA_DIR = ROOT / "data" / "road"
PATH = "/road-safety/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
PERSON_NAMES = {"DRIV": "Drivers", "PAS": "Passengers", "PED": "Pedestrians"}
AGE_NAMES = [("Y_LT15", "Under 15"), ("Y15-17", "15 to 17"), ("Y18-24", "18 to 24"),
             ("Y25-49", "25 to 49"), ("Y50-64", "50 to 64"), ("Y_GE65", "65 and over")]
NOTE_ESTIMATE = {"e", "ep", "be", "bep", "p"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists() and (DATA_DIR / "road_deaths.csv").exists()


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            if k not in ("geo", "unit", "period", "status", "age", "pers_cat", "url") and v not in (None, ""):
                r[k] = float(v)
    return rows


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return (_read("road_deaths.csv"), _read("road_deaths_bulgaria_by_person.csv"),
            _read("mvr_road_year_to_date.csv"), _read("mvr_road_monthly.csv"), meta)


def series(deaths: list[dict], geo: str, unit: str) -> dict[str, dict]:
    return {r["period"]: r for r in deaths if r["geo"] == geo and r["unit"] == unit}


def whole(v: float) -> str:
    return f"{v:,.0f}"


def r1(v: float) -> str:
    return f"{v:.1f}"


def month_long(period: str) -> str:
    return MONTHS[int(period[5:7]) - 1]


def latest(deaths) -> str:
    return max(series(deaths, "BG", "RT"))


def full_years(ytd: list[dict]) -> list[dict]:
    return [r for r in ytd if int(r["months"]) == 12]


def running(ytd: list[dict]) -> dict | None:
    """The newest running total, if it is for a year that is not complete yet."""
    if not ytd:
        return None
    r = ytd[-1]
    return r if int(r["months"]) < 12 else None


def headline(deaths, ytd) -> tuple[float, str, str]:
    """(people killed, year, source) for the newest complete year: MVR's closed-year report when it
    is newer than Eurostat, otherwise Eurostat."""
    y_es = max(series(deaths, "BG", "NR"))
    fy = full_years(ytd)
    if fy and fy[-1]["period"][:4] > y_es:
        return fy[-1]["killed"], fy[-1]["period"][:4], "mvr"
    return series(deaths, "BG", "NR")[y_es]["value"], y_es, "eurostat"


def ranked(deaths, y: str) -> list[tuple[str, float]]:
    vals = {r["geo"]: r["value"] for r in deaths if r["unit"] == "RT" and r["period"] == y and r["geo"] in EU_MEMBERS}
    return ranks.order(vals, high_first=True)


def eu_note(status: str) -> str:
    return " (Eurostat estimate)" if status in NOTE_ESTIMATE else ""


def sentences(deaths, ytd) -> tuple[str, list[str]]:
    killed, year, _src = headline(deaths, ytd)
    fy = {r["period"][:4]: r for r in full_years(ytd)}
    lead = f"{whole(killed)} people were killed on Bulgaria's roads in {year}"
    prev = fy.get(year)
    if prev and prev.get("prev_killed") not in (None, ""):
        d = killed - prev["prev_killed"]
        lead += (f", {whole(abs(d))} {'fewer' if d < 0 else 'more'} than the year before" if d else
                 ", the same number as the year before")
    lead += "."
    rest = []
    run = running(ytd)
    if run:
        m = month_long(run["period"])
        d = run["killed"] - run["prev_killed"]
        rest.append(f"From January to the end of {m} {run['period'][:4]}, {whole(run['killed'])} people died, "
                    + (f"{whole(abs(d))} {'fewer' if d < 0 else 'more'} than in the same months of the year before"
                       if d else "the same number as in the same months of the year before")
                    + " (Ministry of Interior figures, not yet final).")
    y = latest(deaths)
    bg, eu = series(deaths, "BG", "RT")[y], series(deaths, "EU27_2020", "RT").get(y)
    s = f"In {y}, the latest year with figures for every EU country, Bulgaria had {r1(bg['value'])} road deaths per 100,000 people"
    if eu:
        s += f", against an EU average of {r1(eu['value'])}{eu_note(eu['status'])}"
    rest.append(s + ".")
    ph = ranks.phrase(ranked(deaths, y), "highest")
    if ph:
        rest.append(f"That was {ph}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    deaths, people, ytd, monthly, meta = load()
    e = html.escape
    lead, rest = sentences(deaths, ytd)
    killed, year, src = headline(deaths, ytd)
    y = latest(deaths)
    bg_rt, eu_rt = series(deaths, "BG", "RT"), series(deaths, "EU27_2020", "RT")
    bg_nr = series(deaths, "BG", "NR")
    years = sorted(bg_rt)

    pts = lambda s: [{"period": p, "value": s[p]["value"], "status": ""} for p in years if p in s]  # noqa: E731
    chart_series = [{"name": "Bulgaria", "key": "bg", "points": pts(bg_rt)},
                    {"name": "EU", "key": "ea", "points": pts(eu_rt)}]
    title = f"Road deaths per 100,000 people, Bulgaria and EU, {years[0]} to {y}"
    legend = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS
              + '<span class="hint">People killed in road accidents per 100,000 inhabitants.</span>')
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda v: f"{v:g}", value_fmt=r1, hover_label=str,
                x_label=lambda p: p if int(p) % 2 == 0 else "")
    chart = (line_chart(chart_series, title, 720, 360, "wide", **opts)
             + line_chart(chart_series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 5 == 0 else ""}))
    dm = meta["deaths"]

    # This year, month by month (MVR)
    run = running(ytd)
    month_block = ""
    if run and monthly:
        cur = [r for r in monthly if r["period"][:4] == run["period"][:4]]
        mrows = "".join(f'<tr><th scope="row">{month_long(r["period"])}</th><td>{whole(r["accidents"])}</td>'
                        f'<td>{whole(r["killed"])}</td><td>{whole(r["injured"])}</td></tr>' for r in cur)
        mrows += (f'<tr class="total"><th scope="row">January to {month_long(run["period"])}</th>'
                  f'<td>{whole(run["accidents"])}</td><td>{whole(run["killed"])}</td><td>{whole(run["injured"])}</td></tr>'
                  f'<tr><th scope="row">Same months of {int(run["period"][:4]) - 1}</th>'
                  f'<td>{whole(run["prev_accidents"])}</td><td>{whole(run["prev_killed"])}</td>'
                  f'<td>{whole(run["prev_injured"])}</td></tr>')
        top = max(cur, key=lambda r: r["killed"]) if cur else None
        who = ""
        if run.get("killed_drivers") not in (None, ""):
            who = (f" Of the people killed so far this year, {whole(run['killed_drivers'])} were drivers, "
                   f"{whole(run['killed_passengers'])} passengers and {whole(run['killed_pedestrians'])} pedestrians.")
        month_block = f"""
  <section class="block">
    <h2>{run['period'][:4]} so far, month by month</h2>
    <p>The Ministry of Interior's road police publish a count every month of accidents in which
    someone was killed or injured. The deadliest month of {run['period'][:4]} so far was
    {month_long(top['period']) if top else ''}, with {whole(top['killed']) if top else ''} deaths.{e(who)}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Accidents with casualties</th><th scope="col">Killed</th><th scope="col">Injured</th></tr></thead>
      <tbody>{mrows}</tbody>
    </table></div>
    <p class="note">The ministry says its counts for the current year are not final until the year
    is closed, because cases are added or removed as investigations go on.</p>
  </section>"""

    rate_ranked = ranked(deaths, y)
    miss = ranks.missing(rate_ranked, y)

    # Who died, latest Eurostat year
    by = {(r["age"], r["pers_cat"]): r["value"] for r in people if r["period"] == y}
    prow = "".join(f'<tr><th scope="row">{n}</th><td>{whole(by[("TOTAL", k)])}</td></tr>'
                   for k, n in PERSON_NAMES.items() if ("TOTAL", k) in by)
    arow = "".join(f'<tr><th scope="row">{n}</th><td>{whole(by[(k, "TOTAL")])}</td></tr>'
                   for k, n in AGE_NAMES if (k, "TOTAL") in by)
    who_block = ""
    if prow and arow:
        old = by.get(("Y_GE65", "TOTAL"), 0)
        ped_old = by.get(("Y_GE65", "PED"), 0)
        tot = by.get(("TOTAL", "TOTAL"), 0)
        line = ""
        if tot and old:
            line = (f"<p>People aged 65 and over made up {whole(old)} of the {whole(tot)} deaths in {y}"
                    + (f", and {whole(ped_old)} of them were pedestrians" if ped_old else "") + ".</p>")
        who_block = f"""
  <section class="block two">
    <div>
      <h2>Who was killed, {y}</h2>
      {line}
      <div class="table-wrap"><table>
        <thead><tr><th scope="col">Road user</th><th scope="col">Killed</th></tr></thead>
        <tbody>{prow}</tbody>
      </table></div>
    </div>
    <div>
      <h2>Deaths by age, {y}</h2>
      <p>People killed on the roads by age group, all road users together.</p>
      <div class="table-wrap"><table>
        <thead><tr><th scope="col">Age</th><th scope="col">Killed</th></tr></thead>
        <tbody>{arow}</tbody>
      </table></div>
    </div>
  </section>"""

    mvr_years = report = report_row = police = police_row = ""
    if road_police.available():
        police, police_row = road_police.sections(PATH), road_police.source_row(fmt_date)
    fy = full_years(ytd)
    if road_report.available():
        by_report, rm = road_report.load()
        ry = rm["latest"]
        if ry >= y:   # the yearly report is at least as new as Eurostat's table by road user
            who_block = road_report.who_section(by_report, ry)
        report = road_report.sections(PATH, f"Ministry of Interior and NSI, Road accidents {ry}", rm["page"])
        report_row = road_report.source_row(fmt_date)
        mvr_years = f"""
  <section class="block">
    <h2>Whole-year counts from the Ministry of Interior</h2>
    <p>Accidents in which someone was killed or injured, from the yearly report the ministry publishes with the
    National Statistical Institute. The count of deaths can differ slightly from Eurostat's.</p>
    {road_report.whole_years(fy)}
    <p class="download"><a href="/data/road-accidents-nsi.csv" download>Download the yearly report's figures as CSV</a></p>
  </section>"""
    elif fy:
        yrows = "".join(f'<tr><th scope="row">{r["period"][:4]}</th><td>{whole(r["accidents"])}</td>'
                        f'<td>{whole(r["killed"])}</td><td>{whole(r["injured"])}</td></tr>' for r in reversed(fy))
        mvr_years = f"""
  <section class="block">
    <h2>Whole-year counts from the Ministry of Interior</h2>
    <p>The ministry's report for each closed year, with accidents in which someone was killed or
    injured. Its count of deaths can differ slightly from Eurostat's, which follows the EU rule of
    counting people who die within 30 days of the accident.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Accidents with casualties</th><th scope="col">Killed</th><th scope="col">Injured</th></tr></thead>
      <tbody>{yrows}</tbody>
    </table></div>
  </section>"""

    rows = "\n".join(
        f'<tr><th scope="row">{p}</th><td>{whole(bg_nr[p]["value"]) if p in bg_nr else "n/a"}</td>'
        f'<td>{r1(bg_rt[p]["value"])}</td><td>{r1(eu_rt[p]["value"]) if p in eu_rt else "n/a"}</td></tr>'
        for p in reversed(years))

    chips = []
    rate_pts = pts(bg_rt)
    if len(rate_pts) > 1:
        d = rate_pts[-1]["value"] - rate_pts[-2]["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} per 100,000 on {rate_pts[-2]['period']}"))
    if y in eu_rt:
        d = bg_rt[y]["value"] - eu_rt[y]["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} vs EU in {y}"))
    rate_source = f"Eurostat, dataset {dm['dataset']}, retrieved {fmt_date(meta['retrieved'])}"
    hero_source = rate_source
    if src == "mvr":  # the big figure is the ministry's, the small trend line Eurostat's
        when = fmt_date(meta["mvr"].get("retrieved", meta["retrieved"]))
        hero_source = f"Ministry of Interior (MVR), road accident report, retrieved {when}; trend: {rate_source}"
    trend = viz.trend(chips, [p["value"] for p in rate_pts], caption=f"Deaths per 100,000, {years[0]} to {y}")
    pm = meta["people"]
    mv = meta.get("mvr", {})
    mvr_dd = ""
    if mv:
        mvr_dd = (f'<dt>National figures</dt><dd>Ministry of Interior (MVR), Road Police, '
                  f'<a href="{e(mv["page"])}">road accident statistics</a>: monthly reports on accidents, '
                  f'people killed and injured since January, and the table by month. Latest report: to the end of '
                  f'{month_long(mv["latest_period"])} {mv["latest_period"][:4]}. Retrieved {fmt_date(mv.get("retrieved", ""))}.</dd>')
    body = f"""
<article class="indicator">
  {nav.kicker("road")}
  <h1>Road safety in Bulgaria</h1>
  <section class="hero">
    {embed.headline("road-safety-headline", PATH, "Road deaths in Bulgaria", f"""
      <span class="num">{whole(killed)}</span>
      <span class="num-label">People killed in road accidents in Bulgaria, {year}</span>
      {trend}""",
                    source=hero_source,
                    source_url=meta["mvr"].get("page", "") if src == "mvr" else BROWSER.format(dm["dataset"]))}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Road deaths compared with the EU since {years[0]}</h2>
    {embed.block("road-deaths", PATH, title, legend, chart, f"Eurostat, dataset {dm['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(dm["dataset"]))}
  </section>
{month_block}
  <section class="block">
    <h2>Road death rates across the EU, {y}</h2>
    <p>Countries are listed from the highest rate to the lowest.</p>
    {embed.visual("road-deaths-eu", PATH, f"Road death rates across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(rate_ranked, r1)}
    </ol>""",
                  legend=f"People killed per 100,000 inhabitants, {y}.",
                  like="road-deaths")}
    <p class="note">People killed per 100,000 inhabitants, {y}.{e(miss)}</p>
  </section>
{report}
{who_block}
{police}
{mvr_years}
  <section class="block two">
    <div>
      <h2>Who is counted</h2>
      <p>A road death is a person killed in an accident on a public road that involved at least
      one moving vehicle. Under the EU rule, the count includes people who die of their injuries
      within 30 days. Suicides are left out.</p>
    </div>
    <div>
      <h2>Why rates per 100,000 people</h2>
      <p>Large countries have more deaths simply because more people live there. Dividing by the
      population puts small and large countries on the same footing. The rate does not account
      for how much people drive, which differs from country to country.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Killed, Bulgaria</th><th scope="col">Per 100,000, Bulgaria</th><th scope="col">Per 100,000, EU</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/road-deaths.csv" download>Download road deaths as CSV</a> (all EU countries) &middot; <a href="/data/road-deaths-bulgaria-by-person.csv" download>Bulgaria by road user and age</a> &middot; <a href="/data/road-accidents-mvr-monthly.csv" download>Ministry of Interior monthly counts</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from the European Commission's CARE database of road accidents reported by national police forces; and Bulgaria's Ministry of Interior and National Statistical Institute</dd>
      <dt>Deaths</dt><dd><a href="{BROWSER.format(dm['dataset'])}">{e(dm.get('dataset_label') or 'Road traffic deaths')}</a>, code {e(dm['dataset'])}, all roads (TOTAL), number (NR) and rate per 100,000 inhabitants (RT). Updated by Eurostat {fmt_date(dm.get('eurostat_updated', ''))}. <a href="{e(dm['query_url'])}">API query</a></dd>
      <dt>Who died</dt><dd><a href="{BROWSER.format(pm['dataset'])}">{e(pm.get('dataset_label') or 'Persons killed in road accidents')}</a>, code {e(pm['dataset'])}, both sexes, number. Updated by Eurostat {fmt_date(pm.get('eurostat_updated', ''))}. <a href="{e(pm['query_url'])}">API query</a></dd>
      {mvr_dd}
      {report_row}
      {police_row}
      <dt>Latest period</dt><dd>{y} for EU comparisons{f"; {month_long(run['period'])} {run['period'][:4]} for the Ministry of Interior's running count" if run else ""}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. The counts and rates are as published by Eurostat,
    the Ministry of Interior and the National Statistical Institute; the rankings, shares and the differences between years are our
    calculation. Bulgarian figures read from the ministry's reports are in Bulgarian and are
    translated by us.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>,
    and from the Ministry of Interior and the National Statistical Institute of Bulgaria.</p>
  </section>
</article>
"""
    source = ({"label": "Ministry of Interior (MVR), road accident report", "url": mv.get("page", ""),
               "retrieved": mv.get("retrieved", meta["retrieved"])} if src == "mvr" else
              {"label": f"Eurostat, dataset {dm['dataset']}", "url": BROWSER.format(dm["dataset"]),
               "retrieved": meta["retrieved"]})
    summary = {"value": killed, "period": year, "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)], "source": source}
    page_title = f"Road safety in Bulgaria: {whole(killed)} people killed on the roads in {year}"
    return page(page_title, lead, PATH, body), summary
