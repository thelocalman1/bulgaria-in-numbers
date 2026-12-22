"""The interest rates and loans page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/bnb-money/ (Bulgarian National Bank)."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "bnb-money"
PATH = "/interest-rates-and-loans/"
GROWTH_FROM = "2017-01"
MINUS = "\u2212"


def available() -> bool:
    return (DATA_DIR / "interest_rates.csv").exists() and (DATA_DIR / "loans_outstanding.csv").exists()


def _read(name: str) -> list[dict]:
    with (DATA_DIR / name).open(newline="", encoding="utf-8") as f:
        return [{k: (float(v) if v not in ("", None) and k != "period" else v) for k, v in r.items()}
                for r in csv.DictReader(f)]


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return _read("interest_rates.csv"), _read("loans_outstanding.csv"), meta


def bn(v_mn: float) -> str:
    return f"€{v_mn / 1000:,.1f} billion"


def growth(loans: list[dict], field: str) -> float | None:
    by = {r["period"]: r for r in loans}
    cur = loans[-1]
    ya = f"{int(cur['period'][:4]) - 1}{cur['period'][4:]}"
    return 100 * (cur[field] / by[ya][field] - 1) if ya in by else None


def sentences(rates: list[dict], loans: list[dict]) -> tuple[str, list[str]]:
    r = rates[-1]
    lead = (f"In {month_name(r['period'])}, banks in Bulgaria charged {r['housing']:.2f}% a year on new home loans "
            f"and {r['consumer']:.2f}% on new consumer loans, while households earned {r['deposits']:.2f}% on new "
            f"savings deposits of up to a year.")
    rest = []
    lo = loans[-1]
    gh, gc = growth(loans, "housing"), growth(loans, "consumer")
    if gh is not None:
        rest.append(f"Home loans outstanding reached {bn(lo['housing'])} at the end of {month_name(lo['period'])}, "
                    f"{gh:.1f}% more than a year earlier" + (f"; consumer loans grew {gc:.1f}% to {bn(lo['consumer'])}." if gc is not None else "."))
    gb = growth(loans, "companies")
    if gb is not None:
        rest.append(f"Loans to companies grew {gb:.1f}% to {bn(lo['companies'])}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    rates, loans, meta = load()
    e = html.escape
    r = rates[-1]
    lead, rest = sentences(rates, loans)

    recent = [x for x in rates if x["period"] >= "2015-01"]
    pts = lambda f: [{"period": x["period"], "value": x[f], "status": ""} for x in recent if x[f] != ""]  # noqa: E731
    series = [{"name": "Consumer loans", "key": "bg", "points": pts("consumer")},
              {"name": "Loans to companies", "key": "ea", "points": pts("business")},
              {"name": "Home loans", "key": "hr", "points": pts("housing")},
              {"name": "Savings deposits", "key": "cpi", "points": pts("deposits")}]
    title = f"Interest rates on new loans and deposits, Bulgaria, {month_short(recent[0]['period'])} to {month_short(r['period'])}"
    opts = dict(tick_fmt=lambda t: f"{t:g}%", value_fmt=lambda v: f"{v:.2f}%", hover_label=month_short,
                x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow", **{**opts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else ""}))

    yoy = []
    by = {x["period"]: x for x in loans}
    for x in loans:
        ya = f"{int(x['period'][:4]) - 1}{x['period'][4:]}"
        # From 2017: in 2015 and 2016 the stock series jumps with loans moved between categories.
        if ya in by and x["period"] >= GROWTH_FROM:
            yoy.append((x["period"], 100 * (x["housing"] / by[ya]["housing"] - 1),
                        100 * (x["consumer"] / by[ya]["consumer"] - 1), 100 * (x["companies"] / by[ya]["companies"] - 1)))
    gser = [{"name": "Home loans", "key": "bg", "points": [{"period": p, "value": h, "status": ""} for p, h, _c, _b in yoy]},
            {"name": "Consumer loans", "key": "ea", "points": [{"period": p, "value": c, "status": ""} for p, _h, c, _b in yoy]},
            {"name": "Loans to companies", "key": "hr", "points": [{"period": p, "value": b, "status": ""} for p, _h, _c, b in yoy]}]
    gtitle = f"Growth of bank loans outstanding on a year earlier, Bulgaria, {month_short(yoy[0][0])} to {month_short(yoy[-1][0])}"
    gopts = dict(tick_fmt=lambda t: f"{t:g}%", value_fmt=lambda v: f"{v:+.1f}%".replace("-", MINUS), hover_label=month_short,
                 x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else "", floor_zero=False)
    gchart = (line_chart(gser, gtitle, 720, 340, "wide", **gopts)
              + line_chart(gser, gtitle, 360, 280, "narrow", **{**gopts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else ""}))

    lo = loans[-1]
    trows = "\n".join(
        f'<tr><th scope="row">{month_name(x["period"])}</th><td>{x["housing"]:.2f}%</td><td>{x["consumer"]:.2f}%</td>'
        f'<td>{x["business"]:.2f}%</td><td>{x["deposits"]:.2f}%</td>'
        f'<td>{bn(x["housing_volume"]) if x["housing_volume"] != "" else ""}</td></tr>'
        for x in reversed(rates[-24:]) if x["consumer"] != "")
    chips = []
    gh = growth(loans, "housing")
    if gh is not None:
        chips.append(viz.chip(gh, f"Home loans {viz.signed(gh)}% in a year"))
    trend = viz.trend(chips, [x["housing"] for x in rates[-24:] if x["housing"] != ""],
                      caption=f"Home loan rate, {month_short(rates[-24]['period'])} to {month_short(r['period'])}")
    body = f"""
<article class="indicator">
  {nav.kicker("loans")}
  <h1>Interest rates and loans in Bulgaria</h1>
  <section class="hero">
    {embed.headline("interest-rates-headline", PATH, "Home loan interest rate in Bulgaria", f"""
      <span class="num">{r['housing']:.2f}%</span>
      <span class="num-label">Interest rate on new home loans, {e(month_name(r['period']))}</span>
      {trend}""",
                    like="interest-rates")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Interest rates since 2015</h2>
    {embed.block("interest-rates", PATH, title,
                 '<span class="key s-bg"></span>Consumer loans <span class="key s-ea"></span>Loans to companies '
                 '<span class="key s-hr"></span>Home loans <span class="key s-cpi"></span>Savings deposits '
                 '<span class="hint">Annual effective rate on new business in euros, %.</span>',
                 chart, f"Bulgarian National Bank, interest rate statistics, retrieved {fmt_date(meta['retrieved'])}",
                 meta["pages"]["rates"])}
    <p class="note">Rates on loans and deposits agreed in the month, for amounts in euros. Since Bulgaria joined the
    euro on January 1, 2026, the BNB shows loans formerly made in leva together with euro loans, back to 2007.
    Deposits are household time deposits of up to one year.</p>
  </section>

  <section class="block">
    <h2>How fast lending grows</h2>
    <p>At the end of {e(month_name(lo['period']))}, households owed banks {bn(lo['households'])}, of which
    {bn(lo['housing'])} in home loans and {bn(lo['consumer'])} in consumer loans. Companies owed {bn(lo['companies'])}.</p>
    {embed.block("loan-growth", PATH, gtitle,
                 '<span class="key s-bg"></span>Home loans <span class="key s-ea"></span>Consumer loans '
                 '<span class="key s-hr"></span>Loans to companies <span class="hint">Change in loans outstanding on the same month a year earlier, %. The change in what is owed also moves with loans written off or sold, not only with new lending.</span>',
                 gchart, f"Bulgarian National Bank, monetary statistics, retrieved {fmt_date(meta['retrieved'])}",
                 meta["pages"]["loans"])}
  </section>

  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Home loans</th><th scope="col">Consumer loans</th><th scope="col">Loans to companies</th><th scope="col">Savings deposits</th><th scope="col">New home loans made</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table></div>
    <p class="note">Annual effective interest rates on new business, %. New home loans made: amount agreed in the month.</p>
    <p class="download"><a href="/data/bnb-interest-rates.csv" download>Download interest rates as CSV</a> &middot;
    <a href="/data/bnb-loans-outstanding.csv" download>Download loans outstanding as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Interest rates</dt><dd>Bulgarian National Bank, <a href="{e(meta['pages']['rates'])}">interest rate statistics</a>, file <a href="{e(meta['files']['rates'])}">{e(meta['files']['rates'].rsplit('/', 1)[-1])}</a>: new business with households (consumer loans, loans for house purchase), with non-financial corporations, and household time deposits up to one year.</dd>
      <dt>Loans outstanding</dt><dd>Bulgarian National Bank, <a href="{e(meta['pages']['loans'])}">monetary statistics</a>, file <a href="{e(meta['files']['loans'])}">{e(meta['files']['loans'].rsplit('/', 1)[-1])}</a>, end of month, EUR.</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Growth rates are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit Bulgaria in Numbers with a
    link to this page. Data from the Bulgarian National Bank.</p>
  </section>
</article>
"""
    summary = {"value": r["housing"], "period": r["period"], "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": "Bulgarian National Bank", "url": meta["pages"]["rates"], "retrieved": meta["retrieved"]}}
    page_title = f"Interest rates and loans in Bulgaria: home loans at {r['housing']:.2f}% in {month_short(r['period'])}"
    return page(page_title, lead, PATH, body), summary
