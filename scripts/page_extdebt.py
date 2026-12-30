"""The external debt and reserves page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/bnb-money/ (Bulgarian National Bank)."""
from __future__ import annotations

import csv
import html
import json

import embed
import investment_position
import nav
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "bnb-money"
PATH = "/external-debt-and-reserves/"
SECTORS = [("government", "Government"), ("central_bank", "Central bank"), ("banks", "Banks"),
           ("other_sectors", "Companies and others"), ("intercompany", "Loans from foreign parent companies")]


def available() -> bool:
    return (DATA_DIR / "external_debt.csv").exists()


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return [{k: (float(v) if v not in ("", None) and k != "period" else v) for k, v in r.items()}
                for r in csv.DictReader(f)]


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return _read("external_debt.csv"), _read("external_debt_gdp.csv"), _read("reserves.csv"), meta


def bn(v_mn: float) -> str:
    return f"€{v_mn / 1000:,.1f} billion"


def without_eurosystem(r: dict) -> float:
    return r["total"] - (r["eurosystem"] or 0)


def sentences(debt: list[dict], gdp: list[dict]) -> tuple[str, list[str]]:
    d = debt[-1]
    g = next((x for x in gdp if x["period"] == d["period"]), None)
    lead = (f"At the end of {month_name(d['period'])}, Bulgaria owed {bn(d['total'])} to lenders abroad"
            + (f", {g['pct_gdp']:.1f}% of GDP." if g else "."))
    rest = []
    if d["eurosystem"]:
        rest.append(f"Of this, {bn(d['eurosystem'])} is made up of technical balances the central bank holds within the euro "
                    f"area's payment system since Bulgaria adopted the euro; without them the debt is "
                    f"{bn(without_eurosystem(d))}.")
    by = {x["period"]: x for x in debt}
    ya = f"{int(d['period'][:4]) - 1}{d['period'][4:]}"
    if ya in by:
        c = 100 * (without_eurosystem(d) / without_eurosystem(by[ya]) - 1)
        rest.append(f"Leaving those balances aside, external debt is {abs(c):.1f}% {'higher' if c > 0 else 'lower'} "
                    f"than a year earlier.")
    rest.append(f"The government owes {bn(d['government'])} of it.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    debt, gdp, reserves, meta = load()
    e = html.escape
    d = debt[-1]
    lead, rest = sentences(debt, gdp)
    pts = lambda f: [{"period": x["period"], "value": f(x), "status": ""} for x in debt]  # noqa: E731
    series = [{"name": "Gross external debt", "key": "bg", "points": pts(lambda x: x["total"] / 1000)},
              {"name": "Without technical balances", "key": "ea", "points": pts(lambda x: without_eurosystem(x) / 1000)}]
    title = f"Bulgaria's gross external debt, {month_short(debt[0]['period'])} to {month_short(d['period'])}"
    opts = dict(tick_fmt=lambda t: f"€{t:g}bn", value_fmt=lambda v: f"€{v:,.1f}bn", hover_label=month_short,
                x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 340, "wide", **opts)
             + line_chart(series, title, 360, 280, "narrow", **{**opts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else ""}))
    srows = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{bn(d[k])}</td></tr>' for k, n in SECTORS)
    res_html = ""
    if reserves:
        r = reserves[-1]
        res_html = f"""
  <section class="block">
    <h2>Official reserves</h2>
    <p>At the end of {e(month_name(r['period']))}, the Bulgarian National Bank held {bn(r['total'])} in official reserve
    assets: {bn(r['gold'])} in gold, {bn(r['sdr'])} in IMF special drawing rights, {bn(r['imf_position'])} as its
    reserve position at the IMF and {bn(r['fx'])} in foreign currency. Since Bulgaria adopted the euro, euro
    assets no longer count as reserves, and part of the former reserves went to the European Central Bank, so
    these figures cannot be compared with those before 2026.</p>
    <p class="note">BNB, international reserves and foreign currency liquidity template, Part I. The BNB publishes this
    table for the newest month only; we keep each month from {e(month_name(reserves[0]['period']))} on.</p>
  </section>"""
    trows = "\n".join(
        f'<tr><th scope="row">{month_name(x["period"])}</th><td>{bn(x["total"])}</td><td>{bn(without_eurosystem(x))}</td>'
        f'<td>{bn(x["government"])}</td></tr>' for x in reversed(debt[-24:]))
    chips = []
    by = {x["period"]: x for x in debt}
    ya = f"{int(d['period'][:4]) - 1}{d['period'][4:]}"
    if ya in by:
        c = 100 * (without_eurosystem(d) / without_eurosystem(by[ya]) - 1)
        chips.append(viz.chip(c, f"{viz.signed(c)}% in a year, without technical balances"))
    trend = viz.trend(chips, [x["total"] for x in debt[-24:]],
                      caption=f"{month_short(debt[-24]['period'])} to {month_short(d['period'])}")
    g = next((x for x in gdp if x["period"] == d["period"]), None)
    body = f"""
<article class="indicator">
  {nav.kicker("extdebt")}
  <h1>Bulgaria's external debt and reserves</h1>
  <section class="hero">
    {embed.headline("external-debt-headline", PATH, "Bulgaria's gross external debt", f"""
      <span class="num">{bn(d['total']).replace(' billion', 'bn')}</span>
      <span class="num-label">Gross external debt, end of {e(month_name(d['period']))}{f", {g['pct_gdp']:.1f}% of GDP" if g else ""}</span>
      {trend}""",
                    like="external-debt")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>External debt since 2015</h2>
    {embed.block("external-debt", PATH, title,
                 '<span class="key s-bg"></span>Gross external debt <span class="key s-ea"></span>Without euro area technical balances '
                 '<span class="hint">EUR billion, end of month.</span>',
                 chart, f"Bulgarian National Bank, gross external debt, retrieved {fmt_date(meta['retrieved'])}",
                 meta["pages"]["debt"])}
    <p class="note">External debt is what everyone in Bulgaria (the government, the central bank, banks, companies) owes to
    lenders abroad. The two lines split in January 2026, when the central bank started to record euro area payment
    system (TARGET) balances.</p>
  </section>

  <section class="block">
    <h2>Who owes it, {e(month_name(d['period']))}</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Borrower</th><th scope="col">Owed abroad</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table></div>
  </section>
{res_html}
{investment_position.section(PATH, fmt_date) if investment_position.available() else ""}
  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Gross external debt</th><th scope="col">Without technical balances</th><th scope="col">Of which government</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/bnb-external-debt.csv" download>Download external debt as CSV</a>
    {'&middot; <a href="/data/bnb-reserves.csv" download>Download reserves as CSV</a>' if reserves else ''}{' &middot; <a href="/data/investment-position.csv" download>Download the investment position as CSV</a>' if investment_position.available() else ''}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>External debt</dt><dd>Bulgarian National Bank, <a href="{e(meta['pages']['debt'])}">gross external debt</a>, files <a href="{e(meta['files']['debt'])}">{e(meta['files']['debt'].rsplit('/', 1)[-1])}</a> (by sector, EUR million) and <a href="{e(meta['files']['debt_gdp'])}">{e(meta['files']['debt_gdp'].rsplit('/', 1)[-1])}</a> (% of GDP, BNB's own calculation).</dd>
      <dt>Reserves</dt><dd>Bulgarian National Bank, <a href="{e(meta['pages']['reserves'])}">international reserves and foreign currency liquidity</a>, Part I, official reserve assets.</dd>
      {investment_position.source_row(fmt_date) if investment_position.available() else ""}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Debt without technical balances and changes are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit Bulgaria in Numbers with a
    link to this page. Data from the Bulgarian National Bank and Eurostat.</p>
  </section>
</article>
"""
    summary = {"value": d["total"], "period": d["period"], "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": "Bulgarian National Bank", "url": meta["pages"]["debt"], "retrieved": meta["retrieved"]}}
    page_title = f"Bulgaria's external debt: {bn(d['total'])} in {month_short(d['period'])}"
    return page(page_title, lead, PATH, body), summary
