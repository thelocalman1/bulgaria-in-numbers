"""The minimum wage half of the wages page (/wages/). page_pay.py puts it together
with the average wage half; this module only returns HTML fragments."""
from __future__ import annotations

import html
import json
from datetime import date

from common import ROOT
from chart import line_chart
import embed
import viz
from eurostat import COUNTRY, EU_MEMBERS, load_csv
from fetch_minimum_wage import load_decrees
import text_minwage as tm

DATA_DIR = ROOT / "data" / "minimum-wage"
CHART_FROM = "2008-S1"
TABLE_HALVES = 10
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/earn_mw_cur/default/table?lang=en"


def load():
    data = load_csv(DATA_DIR / "minimum_wage_eurostat.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return data, load_decrees(DATA_DIR / "decrees.csv"), meta


def gazette_link(d: dict) -> str:
    """The State Gazette issue, linked to the official text (in Bulgarian) when we have it."""
    e = html.escape
    if d.get("gazette_url"):
        return (f'<a href="{e(d["gazette_url"])}" hreflang="bg">{e(d["gazette"])}</a> '
                f'(official text, in Bulgarian)')
    return e(d["gazette"])


def in_force(decrees: list[dict], today: date) -> tuple[dict, dict | None]:
    past = [d for d in decrees if d["effective_from"] <= today.isoformat()]
    future = [d for d in decrees if d["effective_from"] > today.isoformat()]
    if not past:
        raise SystemExit("No minimum wage decree in force today in data/minimum-wage/decrees.csv.")
    return past[-1], (future[0] if future else None)


def ranked(data: list[dict], period: str, currency: str) -> list[dict]:
    return sorted((r for r in data if r["period"] == period and r["currency"] == currency),
                  key=lambda r: -r["value"])


def parts(fmt_date, wage: dict | None, quarter_months, today: date | None = None) -> dict:
    today = today or date.today()
    data, decrees, meta = load()
    cur, nxt = in_force(decrees, today)
    bg = sorted((r for r in data if r["geo"] == "BG" and r["currency"] == "EUR"), key=lambda r: r["period"])
    pps = {r["period"]: r for r in data if r["geo"] == "BG" and r["currency"] == "PPS"}
    latest = bg[-1]["period"]
    r_eur, r_pps = ranked(data, latest, "EUR"), ranked(data, latest, "PPS")
    missing = [g for g in EU_MEMBERS if g not in {r["geo"] for r in r_eur}]
    e = html.escape

    lead = tm.headline_sentence(cur, today)
    paras = [lead + " " + tm.average_sentence(cur, wage, quarter_months), tm.next_sentence(cur, nxt)]
    paras = [x.strip() for x in paras if x.strip()]

    pts = [r for r in bg if r["period"] >= CHART_FROM]
    series = [{"name": "Bulgaria", "key": "bg", "points": pts}]
    title = (f"Monthly minimum wage in Bulgaria, euros, {tm.half_short(pts[0]['period'])} "
             f"to {tm.half_short(latest)}")
    opts = dict(tick_fmt=lambda t: f"€{t:,.0f}", value_fmt=lambda v: tm.eur(v, False),
                hover_label=tm.half_short)
    chart = (line_chart(series, title, 720, 360, "wide",
                        x_label=lambda p: p[:4] if p.endswith("S1") and int(p[:4]) % 2 == 0 else None, **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          x_label=lambda p: p[:4] if p.endswith("S1") and int(p[:4]) % 6 == 2 else None, **opts))

    def pps_cell(p):
        r = pps.get(p)
        return f"<td>{r['value']:,.0f}</td>" if r else '<td class="na">n/a</td>'

    trows = "\n".join(f'<tr><th scope="row">{tm.half_short(r["period"])}</th><td>{tm.eur(r["value"], False)}</td>'
                      f'{pps_cell(r["period"])}</tr>' for r in reversed(bg[-TABLE_HALVES:]))
    drows = "\n".join(
        f'<tr><th scope="row">{tm.long_date(d["effective_from"])}</th><td>{tm.eur(d["monthly_eur"])}</td>'
        f'<td>{tm.eur(d["hourly_eur"], True)}</td><td class="txt">{e(d["act"])}, {gazette_link(d)}. '
        f'<a href="{e(d["source_url"])}">Report by {e(d["source_name"])}</a></td></tr>'
        for d in reversed(decrees))

    top = r_eur[0]["value"]
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
        f'<span class="v">{tm.eur(r["value"], False)}</span></li>' for r in r_eur)
    est = any(r["status"] == "e" for r in r_pps)

    _chips = []
    _before = [d for d in decrees if d["effective_from"] < cur["effective_from"]]
    if _before:
        _d = viz.pct_change(cur["monthly_eur"], _before[-1]["monthly_eur"])
        _chips.append(viz.chip(_d, f"{viz.signed(_d)}% on the previous amount"))
    if nxt:
        _d = nxt["monthly_eur"] - cur["monthly_eur"]
        _chips.append(viz.chip(_d, f"{tm.eur(nxt['monthly_eur'])} from {tm.long_date(nxt['effective_from'])}", 2))
    _yearly = [r for r in bg if r["period"].endswith("S1")]
    _trend = viz.trend(_chips, [r["value"] for r in _yearly],
                       caption=f"Eurostat, each January, {_yearly[0]['period'][:4]} to {_yearly[-1]['period'][:4]}" if _yearly else "")
    figure = embed.headline("minimum-wage-headline", "/wages/", "Minimum wage in Bulgaria", f"""
      <span class="num">{tm.eur(cur['monthly_eur'])}</span>
      <span class="num-label">Minimum monthly wage before tax, from {tm.long_date(cur['effective_from'])}</span>
      {_trend}""",
                            source=f"{cur['act']}; trend: Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=BROWSER,
                            after='\n      <a class="fig-link" href="#minimum">Minimum wage figures</a>')
    sections = f"""
  <section class="block">
    <h3>How the minimum wage has risen since {pts[0]['period'][:4]}</h3>
    {embed.block("minimum-wage", "/wages/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="hint">Monthly minimum wage, euros, by half-year. Amounts before 2026 were set in leva and are converted at 1.95583 leva to the euro.</span>""",
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h3>Who sets it and how</h3>
      <p>The Council of Ministers fixes the national minimum wage by decree, usually once a year,
      and the new amount takes effect on January 1. The Labour Code sets out how the amount is
      calculated and by when it must be decided, and employers and trade unions are consulted
      before the decree is adopted. The monthly amount is for a full-time job of eight hours a day
      and five days a week, and the hourly rate applies to shorter or irregular working time.</p>
    </div>
    <div>
      <h3>Gross pay and take-home pay</h3>
      <p>The minimum is a gross amount. The employee's social security contributions and income tax
      are deducted from it, so a worker on the minimum wage takes home less than the figure at the
      top of this page.</p>
    </div>
  </section>

  <section class="block">
    <h3>Every decree on this page</h3>
    <div class="table-wrap">
    <table class="decrees">
      <thead><tr><th scope="col">In force from</th><th scope="col">Monthly</th><th scope="col">Hourly</th><th scope="col">Legal act</th></tr></thead>
      <tbody>
{drows}
      </tbody>
    </table>
    </div>
  </section>

  <section class="block">
    <h3>The minimum wage in Bulgaria and the rest of the EU</h3>
    <p>{e(tm.eu_sentence(latest, r_eur, r_pps, COUNTRY))} {e(tm.no_minimum_sentence(missing, COUNTRY))}</p>
    {embed.visual("minimum-wage-eu", "/wages/", f"Minimum wages across the EU, {tm.half_name(latest)}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Monthly minimum wage before tax, euros.",
                  like="minimum-wage")}
    <p class="note">Monthly minimum wage, euros, {tm.half_name(latest)}. Eurostat rounds to whole euros.</p>
  </section>

  <section class="block">
    <h3>Half-year by half-year in euros and purchasing power</h3>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Period</th><th scope="col">Euros</th><th scope="col">Purchasing power standards</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Purchasing power standards (PPS) are an artificial currency that removes price differences between countries.{' Eurostat marks the latest PPS figures as estimates.' if est else ''}</p>
    <p class="download"><a href="/data/minimum-wage-eu.csv" download>Download the EU figures as CSV</a> (from {tm.half_short(min(r['period'] for r in data))}) &middot; <a href="/data/minimum-wage-decrees.csv" download>Download the decrees as CSV</a></p>
  </section>
"""
    source = f"""
    <dl>
      <dt>Headline amount</dt><dd>{e(cur['act'])}, published in the {gazette_link(cur)}. <a href="{e(cur['source_url'])}">Report by {e(cur['source_name'])}</a></dd>
      <dt>History and EU comparison</dt><dd>Eurostat, <a href="{BROWSER}">{e(meta.get('dataset_label') or 'Monthly minimum wages, bi-annual data')}</a>, code {e(meta['dataset'])}, euros (EUR) and purchasing power standards (PPS)</dd>
      <dt>Latest Eurostat period</dt><dd>{tm.half_name(latest)}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
    <p>The decree amounts are the only figures on this site that are kept by hand, because Eurostat
    adds a new year only after it has started. Each one is checked by code against Eurostat once
    Eurostat covers that period, and the update stops if they differ by more than one euro.
    Eurostat rounds to whole euros, so its figure for {cur['effective_from'][:4]} can differ by a few
    cents from the decree. The share of the average wage is our calculation from the decree amount
    and the National Statistical Institute's figure in the <a href="#average">average wage section</a>.</p>
"""
    summary = {"value": cur["monthly_eur"], "effective_from": cur["effective_from"], "lead": lead,
               "paras": paras,
               "source": [{"label": f"{d['act']}, {d['gazette']}",
                           "url": d.get("gazette_url") or d["source_url"], "retrieved": ""}
                          for d in (cur, nxt) if d]}
    return {"figure": figure, "paras": paras, "sections": sections, "source": source,
            "summary": summary}
