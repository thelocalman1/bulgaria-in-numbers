"""The job vacancies page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/vacancies/."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import viz
import ranks
from chart import line_chart
from common import ROOT
from eurostat import COUNTRY, load_csv

DATA_DIR = ROOT / "data" / "vacancies"
PATH = "/job-vacancies/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/jvs_q_r21/default/table?lang=en"
# Euro area members from January 1, 2026 (EA21).
EURO_AREA = ["AT", "BE", "BG", "CY", "DE", "EE", "EL", "ES", "FI", "FR", "HR", "IE", "IT", "LT",
             "LU", "LV", "MT", "NL", "PT", "SI", "SK"]
MONTHS = {1: "January to March", 2: "April to June", 3: "July to September", 4: "October to December"}
QUARTER_END = {1: "March", 2: "June", 3: "September", 4: "December"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def pct(v: float) -> str:
    return f"{v:.1f}%"


def q_short(p: str) -> str:
    y, q = p.split("-Q")
    return f"Q{q} {y}"


def q_long(p: str) -> str:
    y, q = p.split("-Q")
    return f"{MONTHS[int(q)]} {y}"


def q_end(p: str) -> str:
    y, q = p.split("-Q")
    return f"the end of {QUARTER_END[int(q)]} {y}"


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in load_csv(DATA_DIR / "job_vacancy_rate.csv"):
        by.setdefault(r["geo"], []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    sectors = []
    p = DATA_DIR / "job_vacancy_rate_bg_sectors.csv"
    if p.exists():
        with p.open(newline="") as f:
            sectors = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
    nsi = []
    p = DATA_DIR / "nsi_job_vacancies.csv"
    if p.exists():
        with p.open(newline="") as f:
            nsi = [{**r, "vacancies": float(r["vacancies"]), "occupied": float(r["occupied"]),
                    "rate": float(r["rate"])} for r in csv.DictReader(f)]
    return by, sectors, nsi, meta


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def ranked(by: dict, period: str, members: list[str] | None = None) -> list[tuple[str, float]]:
    vals = {g: r["value"] for g, s in by.items() if g in COUNTRY for r in s if r["period"] == period}
    if members:
        vals = {g: v for g, v in vals.items() if g in members}
    return ranks.order(vals)


def sentences(by: dict, meta: dict) -> tuple[str, list[str]]:
    bg = by["BG"]
    cur, p = bg[-1], bg[-1]["period"]
    per_1000 = round(cur["value"] * 10)
    lead = (f"At {q_end(p)}, {pct(cur['value'])} of jobs in Bulgarian companies and public "
            f"bodies were vacant, meaning the employer was actively looking for someone to fill "
            f"them. That is about {per_1000} open posts for every 1,000 jobs.")
    rest = []
    eu = at(by.get("EU27_2020", []), p)
    ea = at(by.get(meta.get("euro_area_code", "EA21"), []), p)
    if eu and ea:
        rest.append(f"The rate was {pct(eu['value'])} across the EU and {pct(ea['value'])} in the euro area.")
    eu_rank = ranks.phrase(ranked(by, p), "lowest")
    if eu_rank:
        rest.append(f"Bulgaria's rate was {eu_rank}.")
    ea_r = ranked(by, p, EURO_AREA)
    if ea_r and ea_r[0][0] == "BG" and (len(ea_r) == 1 or ea_r[1][1] > ea_r[0][1]):
        rest.append(f"It was the lowest of the {len(ea_r)} euro area countries with data.")
    year_ago = at(bg, f"{int(p[:4]) - 1}{p[4:]}")
    if year_ago:
        d = cur["value"] - year_ago["value"]
        if abs(d) < 0.05:
            rest.append(f"It was the same, {pct(year_ago['value'])}, a year earlier.")
        else:
            rest.append(f"That is {'down' if d < 0 else 'up'} from {pct(year_ago['value'])} a year earlier.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, sectors, nsi, meta = load()
    e = html.escape
    bg = by["BG"]
    eu = by.get("EU27_2020", [])
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by, meta)

    start = bg[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": bg},
              {"name": "EU", "key": "ea", "points": [r for r in eu if r["period"] >= start]}]
    title = f"Job vacancy rate, Bulgaria and EU, {q_short(start)} to {q_short(p)}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}%", value_fmt=pct, hover_label=q_short,
                x_label=lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 4 == 0 else ""}))

    eu_ranked = ranked(by, p)
    sec = [s for s in sectors if len(s["code"]) == 1 and s["period"] == p]
    sec.sort(key=lambda s: -s["value"])
    sec_block = ""
    if sec:
        top, low = sec[0], [s for s in sec if s["value"] == sec[-1]["value"]]
        srows = "\n".join(f'<tr><th scope="row">{e(s["label"])}</th><td>{pct(s["value"])}</td></tr>'
                          for s in sec)
        sec_block = f"""
  <section class="block">
    <h2>Which kinds of work had the most open posts</h2>
    <p>In {e(q_long(p))} the rate was highest in {e(top['label'].lower())}, at {pct(top['value'])}.
    It was lowest, {pct(low[0]['value'])}, in {e(", ".join(s['label'].lower() for s in low[:3]))}{" and others" if len(low) > 3 else ""}.</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Activity</th><th scope="col">Job vacancy rate, {e(q_short(p))}</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table>
    </div>
  </section>"""

    nsi_block, nsi_dd = "", ""
    if nsi:
        n = nsi[-1]
        prov = " (preliminary)" if n["status"] == "p" else ""
        nm = meta.get("nsi", {})
        nsi_block = f"""
  <section class="block">
    <h2>How many jobs were open, in numbers</h2>
    <p>The National Statistical Institute (NSI) counted {n['vacancies']:,.0f} vacant posts at
    {e(q_end(n['period']))}{prov}, against {n['occupied']:,.0f} occupied ones. Its rate for all
    activities was {pct(n['rate'])}. NSI's total also counts agriculture, forestry and fishing,
    which Eurostat's headline rate above leaves out, and NSI publishes some weeks after Eurostat,
    so the two do not always cover the same quarter.</p>
  </section>"""
        nsi_dd = (f'<dt>Number of vacancies</dt><dd>National Statistical Institute (NSI), '
                  f'<a href="{e(nm.get("page", ""))}">Job vacancies statistics</a>, file '
                  f'<a href="{e(nm.get("url", ""))}">{e(nm.get("file", ""))}</a>, "Total" rows for '
                  f'job vacancies, occupied posts and job vacancy rate at the end of the quarter. '
                  f'Retrieved {fmt_date(nm.get("retrieved", ""))}.</dd>')

    nsi_by = {r["period"]: r for r in nsi}
    eu_by = {r["period"]: r for r in eu}
    def nsi_count(period: str) -> str:
        return f'{nsi_by[period]["vacancies"]:,.0f}' if period in nsi_by else "n/a"

    trows = "\n".join(
        f'<tr><th scope="row">{q_short(r["period"])}</th><td>{pct(r["value"])}</td>'
        f'<td>{pct(eu_by[r["period"]]["value"]) if r["period"] in eu_by else "n/a"}</td>'
        f'<td>{nsi_count(r["period"])}</td></tr>'
        for r in reversed(bg[-20:]))

    _chips = []
    _ya = next((r for r in bg if r["period"] == f"{int(p[:4]) - 1}{p[4:]}"), None)
    if _ya:
        _d = cur["value"] - _ya["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts on a year earlier"))
    _eu = next((r for r in eu if r["period"] == p), None)
    if _eu:
        _d = cur["value"] - _eu["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts vs EU"))
    _trend = viz.trend(_chips, [r["value"] for r in bg[-20:]],
                       caption=f"Last five years, {q_short(bg[-20:][0]['period'])} to {q_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("vacancies")}
  <h1>Job vacancies in Bulgaria</h1>
  <section class="hero">
    {embed.headline("job-vacancies-headline", PATH, "Job vacancies in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Job vacancy rate, {e(q_long(p))}</span>
      {_trend}""",
                    like="job-vacancies")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Open posts since {e(q_short(start)[3:])}, Bulgaria and the EU</h2>
    {embed.block("job-vacancies", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">Vacant posts as a share of all posts, not seasonally adjusted.</span>',
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
    <p class="note">Rates rise and fall with the seasons, so compare a quarter with the same quarter of other years.</p>
  </section>

  <section class="block">
    <h2>Job vacancy rates across the EU, {e(q_long(p))}</h2>
    <p>Countries are listed from the lowest rate to the highest.</p>
    {embed.visual("job-vacancies-eu", PATH, f"Job vacancy rates across the EU, {q_long(p)}", f"""<ol class="ranking">
{ranks.bars(eu_ranked, pct)}
    </ol>""",
                  legend="Vacant posts as a share of all posts in industry, construction and services.",
                  like="job-vacancies")}
    <p class="note">Industry, construction and services.{ranks.missing(eu_ranked, q_short(p))}</p>
  </section>
{sec_block}
{nsi_block}

  <section class="block two">
    <div>
      <h2>What the job vacancy rate measures</h2>
      <p>A vacancy is a paid post that is new, unoccupied or about to become free, for which the
      employer is taking active steps to find a candidate from outside the company and wants to
      fill it soon. The rate divides the number of vacancies by all posts, filled and vacant.
      Employers report it in a quarterly survey run in Bulgaria by NSI.</p>
    </div>
    <div>
      <h2>How to read a low rate</h2>
      <p>A low rate means employers report few open posts compared with the number of people they
      already employ. It can mean that companies are hiring little, or that posts are filled
      quickly. The rate alone does not say which, so it is best read next to
      <a href="/unemployment/">unemployment</a> and <a href="/wages/">wages</a>.</p>
    </div>
  </section>

  <section class="block">
    <h2>Quarter by quarter</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">Bulgaria, rate</th><th scope="col">EU, rate</th><th scope="col">Bulgaria, vacant posts (NSI)</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/job-vacancy-rate.csv" download>Download the rates as CSV</a> (all EU countries){' &middot; <a href="/data/job-vacancies-nsi.csv" download>Download NSI counts as CSV</a>' if nsi else ''}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from survey data collected in Bulgaria by the National Statistical Institute</dd>
      <dt>Job vacancy rate</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'Job vacancy statistics')}</a>, code {e(meta['dataset'])}, job vacancy rate (JVR), industry, construction and services (B-T), all company sizes (TOTAL), not seasonally adjusted (NSA). Euro area = {e(meta.get('euro_area_code', 'EA21'))}. Updated by Eurostat {fmt_date(meta.get('eurostat_updated', ''))}. <a href="{e(meta['query_url'])}">API query</a></dd>
      {nsi_dd}
      <dt>Latest period</dt><dd>{e(q_long(p))}{" (provisional)" if "p" in cur["status"] else ""}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Rates are those published by Eurostat and NSI;
    the rankings and the "per 1,000 jobs" figure are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>,
    and from the National Statistical Institute of Bulgaria.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"Job vacancies in Bulgaria: {pct(cur['value'])} in {q_short(p)}"
    return page(page_title, lead, PATH, body), summary
