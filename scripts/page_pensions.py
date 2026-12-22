"""The pensions page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/pensions/ (NOI bulletin, Eurostat)."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "pensions"
PATH = "/pensions/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
MINUS = "\u2212"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def eur(v: float, d: int = 2) -> str:
    return f"€{v:,.{d}f}"


def _read(name: str) -> list[dict]:
    with (DATA_DIR / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    monthly = [{**r, "avg_eur": float(r["avg_eur"]), "pensioners": int(r["pensioners"]),
                "avg_with_extra_eur": float(r["avg_with_extra_eur"]) if r["avg_with_extra_eur"] else None}
               for r in _read("monthly.csv")]
    types = [{**r, "avg_eur": float(r["avg_eur"]), "pensioners": int(r["pensioners"])} for r in _read("by_type.csv")]
    spending = {}
    for r in _read("pension_spending_eu.csv"):
        spending.setdefault(r["geo"], {})[r["period"]] = float(r["value"])
    return monthly, types, spending, meta


def pct(new: float, old: float) -> float:
    return 100 * (new - old) / old


def sentences(monthly: list[dict], meta: dict) -> tuple[str, list[str]]:
    cur = monthly[-1]
    by = {r["period"]: r for r in monthly}
    lead = (f"In {month_name(cur['period'])}, the average pension in Bulgaria was {eur(cur['avg_eur'])} a month per "
            f"pensioner, paid to {cur['pensioners']:,} people.")
    rest = []
    ya = f"{int(cur['period'][:4]) - 1}{cur['period'][4:]}"
    if ya in by:
        c = pct(cur["avg_eur"], by[ya]["avg_eur"])
        rest.append(f"That is {abs(c):.1f}% {'more' if c > 0 else 'less'} than a year earlier, when it was "
                    f"{eur(by[ya]['avg_eur'])}.")
    jul = f"{cur['period'][:4]}-07"
    jun = f"{cur['period'][:4]}-06"
    if cur["period"] >= jul and jul in by and jun in by:
        c = pct(by[jul]["avg_eur"], by[jun]["avg_eur"])
        rest.append(f"Most of the rise came in July, when pensions are recalculated each year: the average went up "
                    f"{c:.1f}% from June.")
    men, women = meta.get("men_avg_eur"), meta.get("women_avg_eur")
    if men and women:
        gap = pct(women, men)
        rest.append(f"Over {meta['period_so_far']}, men received {eur(men)} on average and women {eur(women)}, "
                    f"{abs(gap):.0f}% {'less' if gap < 0 else 'more'}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    monthly, types, spending, meta = load()
    e = html.escape
    cur = monthly[-1]
    lead, rest = sentences(monthly, meta)
    first = monthly[0]["period"]

    pts = [{"period": r["period"], "value": r["avg_eur"], "status": ""} for r in monthly]
    series = [{"name": "Average pension", "key": "bg", "points": pts}]
    title = f"Average monthly pension per pensioner, Bulgaria, {month_short(first)} to {month_short(cur['period'])}"
    opts = dict(tick_fmt=lambda t: f"€{t:g}", value_fmt=lambda v: eur(v), hover_label=month_short,
                x_label=lambda p: p[:4] if p.endswith("-01") else "", floor_zero=False)
    chart = (line_chart(series, title, 720, 340, "wide", **opts)
             + line_chart(series, title, 360, 280, "narrow", **opts))

    # Pension spending as a share of GDP, EU ranking
    years = sorted({p for g in spending.values() for p in g})
    sy = max((y for y in years if "BG" in spending and y in spending["BG"]), default=None)
    rank_html = ""
    if sy:
        rk = ranks.order({g: v[sy] for g, v in spending.items() if sy in v and g != "EU27_2020"})
        eu = spending.get("EU27_2020", {}).get(sy)
        rank_html = f"""
  <section class="block">
    <h2>What the country spends on pensions</h2>
    <p>In {sy}, pensions cost {spending['BG'][sy]:.1f}% of Bulgaria's GDP{f", against {eu:.1f}% across the EU" if eu else ""}.
    That was {e(ranks.phrase(rk, 'lowest'))}.</p>
    {embed.visual("pension-spending-eu", PATH, f"Spending on pensions across the EU, {sy}", f"""<ol class="ranking">
{ranks.bars(rk, lambda x: f"{x:.1f}%")}
    </ol>""",
                  legend=f"All pensions, % of GDP, {sy}.",
                  source=f"Eurostat, dataset {meta['spending']['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=BROWSER.format(meta["spending"]["dataset"]))}
    <p class="note">Spending on all pensions as a share of GDP, {sy}, from the lowest to the highest.{ranks.missing(rk, sy)}</p>
  </section>"""

    trows = "\n".join(
        f'<tr><th scope="row">{e(t["name"])}</th><td>{t["pensioners"]:,}</td><td>{eur(t["avg_eur"])}</td></tr>'
        for t in types)
    mrows = "\n".join(
        f'<tr><th scope="row">{month_name(r["period"])}</th><td>{r["pensioners"]:,}</td><td>{eur(r["avg_eur"])}</td>'
        f'<td>{eur(r["avg_with_extra_eur"]) if r["avg_with_extra_eur"] else ""}</td></tr>'
        for r in reversed(monthly))

    chips = []
    by = {r["period"]: r for r in monthly}
    ya = f"{int(cur['period'][:4]) - 1}{cur['period'][4:]}"
    if ya in by:
        c = pct(cur["avg_eur"], by[ya]["avg_eur"])
        chips.append(viz.chip(c, f"{viz.signed(c)}% on a year earlier"))
    trend = viz.trend(chips, [r["avg_eur"] for r in monthly[-24:]],
                      caption=f"{month_short(monthly[-24:][0]['period'])} to {month_short(cur['period'])}")
    sp = meta["spending"]
    files = ", ".join(f'<a href="{e(u)}">{e(u.rsplit("/", 1)[-1])}</a>' for u in meta["files"])
    body = f"""
<article class="indicator">
  {nav.kicker("pensions")}
  <h1>Pensions in Bulgaria</h1>
  <section class="hero">
    {embed.headline("pensions-headline", PATH, "Average pension in Bulgaria", f"""
      <span class="num">{eur(cur['avg_eur'], 0)}</span>
      <span class="num-label">Average monthly pension per pensioner, {e(month_name(cur['period']))}</span>
      {trend}""",
                    like="average-pension")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month</h2>
    {embed.block("average-pension", PATH, title,
                 '<span class="key s-bg"></span>Average pension <span class="hint">Euros a month per pensioner, '
                 'without one-off Easter and Christmas supplements.</span>',
                 chart, f"National Social Security Institute (NOI), statistical bulletin Pensions, retrieved {fmt_date(meta['retrieved'])}",
                 meta["page"])}
    <p class="note">Amounts before 2026 were paid in leva and are converted at the fixed rate of 1.95583 leva to the euro.
    Pensions are recalculated every July.</p>
  </section>

  <section class="block">
    <h2>By kind of pension, {e(meta['period_so_far'])}</h2>
    <p>Average number of pensioners and average monthly pension per pensioner. Someone who receives more
    than one pension is counted under their main one.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Kind of pension</th><th scope="col">Pensioners</th><th scope="col">Average pension</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table></div>
    <p class="note">NOI's averages for the period, including one-off supplements.</p>
  </section>
{rank_html}
  <section class="block">
    <h2>All months</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Pensioners</th><th scope="col">Average pension</th><th scope="col">With one-off supplement</th></tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/pensions-monthly.csv" download>Download monthly pensions as CSV</a> &middot;
    <a href="/data/pensions-by-type.csv" download>Download pensions by kind as CSV</a> &middot;
    <a href="/data/pension-spending-eu.csv" download>Download pension spending in the EU as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Pensions</dt><dd>National Social Security Institute (NOI), <a href="{e(meta['page'])}">quarterly statistical bulletin "Pensions"</a>, tables 13, 14 and 15. Files: {files}. Months with one-off supplements (Easter, Christmas) are charted without them, using the figure in NOI's note under table 15.</dd>
      <dt>Pension spending</dt><dd>Eurostat, <a href="{BROWSER.format(sp['dataset'])}">{e(sp.get('dataset_label') or sp['dataset'])}</a>, code {e(sp['dataset'])}, all pensions, % of GDP. Updated by Eurostat {fmt_date(sp.get('eurostat_updated', ''))}. <a href="{e(sp['query_url'])}">API query</a></dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Conversions from leva, percentage changes and rankings are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit Bulgaria in Numbers with a
    link to this page. Pension figures from the National Social Security Institute; EU figures &copy; European Union,
    published by Eurostat under its <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["avg_eur"], "period": cur["period"], "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": "National Social Security Institute (NOI)", "url": meta["page"],
                          "retrieved": meta["retrieved"]}}
    page_title = f"Pensions in Bulgaria: average {eur(cur['avg_eur'], 0)} a month in {month_short(cur['period'])}"
    return page(page_title, lead, PATH, body), summary
