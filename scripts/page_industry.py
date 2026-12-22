"""The industrial production page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/industry/ (Eurostat sts_inpr_m and
NSI's IND_IndProd_Index_SA_EN.xlsx)."""
from __future__ import annotations

import csv
import html
import json

import nav
import viz
import embed
from chart import line_chart
from common import ROOT, month_name, month_short
from eurostat import COUNTRY, EU_MEMBERS, load_csv
from text_euro import signed

DATA_DIR = ROOT / "data" / "industry"
PATH = "/industrial-production/"
CHART_MONTHS = 60
TABLE_MONTHS = 24
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/sts_inpr_m/default/table?lang=en"
ORDINAL = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
           9: "ninth", 10: "tenth"}
NSI_BRANCHES = [("B_TO_E36", "Industry, total"), ("B", "Mining and quarrying"), ("C", "Manufacturing"),
                ("D", "Electricity, gas and heat supply")]


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in load_csv(DATA_DIR / "industrial_production.csv"):
        by.setdefault((r["geo"], r["unit"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def load_nsi():
    f, m = DATA_DIR / "nsi_industrial_production.csv", DATA_DIR / "nsi_meta.json"
    if not (f.exists() and m.exists()):
        return {}, None
    by = {}
    with f.open(newline="") as fh:
        for r in csv.DictReader(fh):
            by.setdefault((r["code"], r["measure"]), []).append({**r, "value": float(r["value"])})
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, json.loads(m.read_text())


def at(s: list[dict], period: str) -> dict | None:
    return next((r for r in s if r["period"] == period), None)


def ranking(by: dict, period: str) -> list[dict]:
    """EU countries with a month-on-month figure for the period, highest first."""
    out = [r for g in EU_MEMBERS if (r := at(by.get((g, "PCH_PRE"), []), period))]
    return sorted(out, key=lambda r: (-r["value"], COUNTRY[r["geo"]]))


def change_words(v: float) -> str:
    r = round(v, 1)
    if r == 0:
        return "was unchanged"
    return f"{'rose' if r > 0 else 'fell'} {abs(r):.1f}%"


def since_phrase(mm: list[dict]) -> str:
    """'the largest monthly rise since March 2021', when the run back spans at least a year."""
    cur = mm[-1]
    up = cur["value"] > 0
    for i in range(len(mm) - 2, -1, -1):
        v = mm[i]["value"]
        if (up and v >= cur["value"]) or (not up and v <= cur["value"]):
            if len(mm) - 1 - i >= 12:
                return (f" It was the largest monthly {'rise' if up else 'fall'} since "
                        f"{month_name(mm[i]['period'])}.")
            return ""
    return f" It was the largest monthly {'rise' if up else 'fall'} since at least {month_name(mm[0]['period'])}."


def rank_phrase(pos: int, n: int) -> str:
    """pos is 0-based in a list sorted from highest to lowest."""
    tail = f"of the {n} EU countries with figures for that month"
    if pos == 0:
        return f"the highest {tail}"
    if pos == n - 1:
        return f"the lowest {tail}"
    if pos < n / 2:
        return f"the {ORDINAL.get(pos + 1, f'number {pos + 1}')} highest {tail}"
    return f"the {ORDINAL.get(n - pos, f'number {n - pos}')} lowest {tail}"


def sentences(by: dict) -> tuple[str, list[str]]:
    mm = by[("BG", "PCH_PRE")]
    cur = mm[-1]
    p = cur["period"]
    prev_month = month_name(by[("BG", "I21")][-2]["period"]).split()[0] if len(by[("BG", "I21")]) > 1 else ""
    lead = (f"Industrial output in Bulgaria {change_words(cur['value'])} in {month_name(p)} compared with "
            f"{prev_month or 'the month before'}, after adjusting for seasonal patterns and the number "
            f"of working days.")
    lead += since_phrase(mm) if round(cur["value"], 1) != 0 else ""
    idx = at(by[("BG", "I21")], p)
    if idx and abs(idx["value"] - 100) >= 0.5:
        below = idx["value"] < 100
        even = "Even so, output" if (cur["value"] > 0) == below else "Output"
        lead += (f" {even} was {abs(idx['value'] - 100):.1f}% {'below' if below else 'above'} "
                 f"the average month of 2021.")
    paras = []
    yy = at(by.get(("BG", "PCH_SM"), []), p)
    if yy:
        y0 = f"{month_name(p).split()[0]} {int(p[:4]) - 1}"
        paras.append(f"Compared with {y0}, output {change_words(yy['value'])}. Eurostat measures this "
                     f"yearly change with calendar adjusted data, so a month with fewer working days "
                     f"does not look weaker for that reason alone.")
    ea, eu = at(by.get(("EA", "PCH_PRE"), []), p), at(by.get(("EU27_2020", "PCH_PRE"), []), p)
    comp = []
    for r, where in ((ea, "in the euro area"), (eu, "in the EU as a whole")):
        if r:
            comp.append(f"no change {where}" if round(r["value"], 1) == 0 else f"{signed(r['value'])} {where}")
    s = f"The monthly change was {' and '.join(comp)}." if comp else ""
    ranked = ranking(by, p)
    pos = next((i for i, r in enumerate(ranked) if r["geo"] == "BG"), None)
    if pos is not None:
        s += f" Bulgaria's figure was {rank_phrase(pos, len(ranked))}."
    if s:
        paras.append(s.strip())
    return lead, paras


def nsi_block(nsi: dict, meta: dict | None, fmt_date) -> str:
    if not meta or not nsi.get(("B_TO_E36", "pch_pre")):
        return ""
    cur = nsi[("B_TO_E36", "pch_pre")][-1]
    p = cur["period"]
    rows = []
    for code, name in NSI_BRANCHES:
        r = at(nsi.get((code, "pch_pre"), []), p)
        idx = at(nsi.get((code, "index"), []), p)
        yy = at(nsi.get((code, "pch_sm"), []), p)
        if r and idx:
            rows.append(f'<tr><th scope="row">{name}</th><td>{signed(r["value"])}</td>'
                        f'<td>{signed(yy["value"]) if yy else "n/a"}</td><td>{idx["value"]:.1f}</td></tr>')
    prelim = " NSI marks this month as preliminary, so it can still be revised." if cur["status"] == "p" else ""
    e = html.escape
    return f"""
  <section class="block">
    <h2>Which branches moved in {month_name(p)}, from NSI's own figures</h2>
    <p>Bulgaria's National Statistical Institute publishes its own version of the index, split
    into mining, manufacturing and energy. Its total also includes water supply, so it can differ
    a little from Eurostat's figure for industry.{prelim}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Branch</th><th scope="col">On previous month</th><th scope="col">On a year earlier</th><th scope="col">Index, 2021 = 100</th></tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
    </div>
    <p class="note">Change on previous month and index seasonally adjusted; change on a year earlier
    working day adjusted. Source: National Statistical Institute,
    <a href="{e(meta['page'])}">industrial production indices</a>
    ({e(meta['file'])}{extra_files(meta, "pch_sm")}), retrieved {fmt_date(meta['retrieved'])}.</p>
  </section>{sales_prices_block(nsi, meta, fmt_date)}"""


def extra_files(meta: dict, measure: str) -> str:
    return "".join(f", {html.escape(f)}" for f, x in meta.get("extra", {}).items() if x["measure"] == measure)


def extra_link(meta: dict, measure: str, label: str) -> str:
    x = next(((f, v) for f, v in meta.get("extra", {}).items() if v["measure"] == measure), None)
    return f'<a href="{html.escape(x[1]["page"])}">{label}</a> ({html.escape(x[0])})' if x else label


def year_change(s: list[dict], period: str) -> float | None:
    """Percent change on the same month a year earlier, from an index series."""
    cur = at(s, period)
    prev = at(s, f"{int(period[:4]) - 1}{period[4:]}")
    return 100 * (cur["value"] / prev["value"] - 1) if cur and prev else None


def month_change(s: list[dict], period: str) -> float | None:
    i = next((k for k, r in enumerate(s) if r["period"] == period), None)
    return 100 * (s[i]["value"] / s[i - 1]["value"] - 1) if i else None


def sales_prices_block(nsi: dict, meta: dict, fmt_date) -> str:
    turn, ppi = nsi.get(("B_TO_E36", "turnover"), []), nsi.get(("B_TO_E36", "ppi"), [])
    if not turn or not ppi:
        return ""
    tp, pp = turn[-1]["period"], ppi[-1]["period"]
    t_yy, p_yy, p_mm = year_change(turn, tp), year_change(ppi, pp), month_change(ppi, pp)
    paras = []
    if t_yy is not None:
        paras.append(f"Sales of industrial companies in {month_name(tp)} were {abs(t_yy):.1f}% "
                     f"{'higher' if t_yy >= 0 else 'lower'} than a year earlier. Turnover is counted "
                     f"in current prices, so it rises with both output and prices."
                     + (" NSI marks this month as preliminary." if turn[-1]["status"] == "p" else ""))
    if p_yy is not None:
        s = (f"Producer prices, what industrial companies charge for their goods when they leave the "
             f"plant, were {abs(p_yy):.1f}% {'higher' if p_yy >= 0 else 'lower'} in {month_name(pp)} "
             f"than a year earlier")
        if p_mm is not None:
            s += f" and changed by {signed(p_mm)} on the month before"
        paras.append(s + ". Changes in these prices tend to reach shop prices with a delay.")
    rows = []
    for code, name in NSI_BRANCHES:
        t = year_change(nsi.get((code, "turnover"), []), tp)
        y = year_change(nsi.get((code, "ppi"), []), pp)
        rows.append(f'<tr><th scope="row">{name}</th><td>{signed(t) if t is not None else "n/a"}</td>'
                    f'<td>{signed(y) if y is not None else "n/a"}</td></tr>')
    e = html.escape
    return f"""

  <section class="block">
    <h2>Industrial sales and factory-gate prices</h2>
    {''.join(f'<p>{e(x)}</p>' for x in paras)}
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Branch</th><th scope="col">Turnover, {month_short(tp)}, on a year earlier</th><th scope="col">Producer prices, {month_short(pp)}, on a year earlier</th></tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
    </div>
    <p class="note">Not seasonally adjusted, so each month is compared with the same month a year
    earlier. Changes are calculated from NSI's indices (2021 = 100). Source: National Statistical
    Institute, {extra_link(meta, "turnover", "industrial turnover indices")} and
    {extra_link(meta, "ppi", "producer price indices in industry")}, retrieved {fmt_date(meta['retrieved'])}.</p>
  </section>"""


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    nsi, nsi_meta = load_nsi()
    idx_bg, idx_ea = by[("BG", "I21")], by.get(("EA", "I21"), [])
    mm = by[("BG", "PCH_PRE")]
    cur = mm[-1]
    p = cur["period"]
    lead, paras = sentences(by)
    e = html.escape

    start = idx_bg[-CHART_MONTHS]["period"] if len(idx_bg) >= CHART_MONTHS else idx_bg[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": [r for r in idx_bg if r["period"] >= start]},
              {"name": "Euro area", "key": "ea", "points": [r for r in idx_ea if r["period"] >= start]}]
    title = f"Industrial production index, Bulgaria and euro area, {month_name(start)} to {month_name(idx_bg[-1]['period'])}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}", value_fmt=lambda v: f"{v:.1f}", floor_zero=False)
    chart = line_chart(series, title, 720, 360, "wide", **opts) + line_chart(series, title, 360, 300, "narrow", **opts)

    look = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(geo, unit, period, fmt=signed):
        r = look.get((geo, unit), {}).get(period)
        return f"<td>{fmt(r['value'])}</td>" if r else '<td class="na">n/a</td>'

    trows = "\n".join(
        f'<tr><th scope="row">{month_short(r["period"])}</th>'
        f'{cell("BG", "I21", r["period"], lambda v: f"{v:.1f}")}{cell("BG", "PCH_PRE", r["period"])}'
        f'{cell("BG", "PCH_SM", r["period"])}{cell("EA", "PCH_PRE", r["period"])}'
        f'{cell("EU27_2020", "PCH_PRE", r["period"])}</tr>'
        for r in reversed(idx_bg[-TABLE_MONTHS:]))

    ranked = ranking(by, p)
    top = max(abs(r["value"]) for r in ranked) or 1
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * abs(r["value"]) / top:.1f}%"></i></span>'
        f'<span class="v">{signed(r["value"])}</span></li>' for r in ranked)
    missing = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in ranked}]
    missing_note = (f" Eurostat has no figure for {month_name(p)} yet for " + ", ".join(missing) + "."
                    if missing else "")

    _trend = viz.trend([], [r["value"] for r in mm[-24:]], mode="bars",
                       caption=f"Monthly change, {month_short(mm[-24:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("industry")}
  <h1>Industrial production in Bulgaria</h1>
  <section class="hero">
    {embed.headline("industrial-production-headline", PATH, "Industrial production in Bulgaria", f"""
      <span class="num">{signed(cur['value'])}</span>
      <span class="num-label">Change in industrial output on the previous month, {month_name(p)}, seasonally and calendar adjusted</span>
      {_trend}""",
                    like="industrial-production")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in [lead] + paras)}
    </div>
  </section>

  <section class="block">
    <h2>Five years of output compared with the euro area</h2>
    {embed.block("industrial-production", PATH, title,
                 """<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area """ + viz.GAP_KEYS + """<span class="hint">Volume of industrial production, index 2021 = 100, seasonally and calendar adjusted.</span>""",
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>What the index measures</h2>
      <p>The index tracks how much mines, factories and power plants produce, measured in volume,
      so higher prices alone do not push it up. It is set to 100 for the average month of 2021. A
      reading of 90 means output was about a tenth below that level. Construction is not
      included; Eurostat reports it separately.</p>
    </div>
    <div>
      <h2>Why one month can swing so much</h2>
      <p>Bulgarian industry leans on a few large plants, such as the oil refinery in Burgas, metal
      smelters and the coal-fired power stations near Stara Zagora. A shutdown for repairs or a
      restart at one of them can move the national total by several percent in a single month.
      The trend over several months says more than any one figure.</p>
    </div>
  </section>
{nsi_block(nsi, nsi_meta, fmt_date)}
  <section class="block">
    <h2>Month by month for the last two years</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria, index</th><th scope="col">Bulgaria, on previous month</th><th scope="col">Bulgaria, on a year earlier</th><th scope="col">Euro area, on previous month</th><th scope="col">EU, on previous month</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Index and monthly changes are seasonally and calendar adjusted; the change on a year earlier is calendar adjusted, as in Eurostat's releases.</p>
    <p class="download"><a href="/data/industrial-production.csv" download>Download the full series as CSV</a> (from {month_name(idx_bg[0]['period'])}, all EU countries)</p>
  </section>

  <section class="block">
    <h2>Monthly change across the EU in {month_name(p)}</h2>
    <p>Countries are listed from the largest rise to the largest fall in output compared with the
    month before.</p>
    {embed.visual("industrial-production-eu", PATH, f"Industrial production across the EU, {month_name(p)}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Change on the previous month, seasonally and calendar adjusted.",
                  like="industrial-production")}
    <p class="note">Change on previous month, %, seasonally and calendar adjusted.{missing_note}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data supplied by the National Statistical Institute</dd>
      <dt>Dataset</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'Production in industry - monthly data')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>Production volume (PRD), industry except construction (B-D). Index 2021 = 100 (I21) and change on previous month (PCH_PRE), seasonally and calendar adjusted (SCA); change on same month of previous year (PCH_SM), calendar adjusted (CA). Euro area is Eurostat's {e(meta['euro_area_code'])} aggregate. EU is EU27_2020.</dd>
      <dt>Latest period</dt><dd>{month_name(p)}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
    <p>Text is generated from the data by code. Changes are shown to one decimal place. Monthly
    figures are often revised as late company reports come in, so earlier months on this page can
    change from one update to the next.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>,
    and by the National Statistical Institute of Bulgaria.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": p, "lead": lead, "paras": paras,
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"Industrial production in Bulgaria: {signed(cur['value'])} in {month_name(p)}"
    return page(page_title, lead, PATH, body), summary
