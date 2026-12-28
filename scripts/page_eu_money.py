"""The EU money page: what Bulgaria has received from the EU budget and paid into it since it
joined. build_site passes in its shared page() wrapper. Figures come from data/eu-money/; the
one figure kept by hand is LATER, a payment made after the Commission's yearly file ends."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import ranks
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT
from eurostat import COUNTRY, EU_MEMBERS

DATA_DIR = ROOT / "data" / "eu-money"
PATH = "/eu-money/"
SPAN = 5           # years in the country comparison, so one large payment does not decide it
# Shown until the Commission's file covers the year of the payment.
LATER = {"year": "2026", "amount": "€1.76 billion", "when": "December 23, 2026",
         "url": "https://ec.europa.eu/commission/presscorner/detail/en/mex_26_2921"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load() -> tuple[dict, list[str], dict]:
    """({(country, year, item): EUR million}, years, meta)."""
    with (DATA_DIR / "eu-money.csv").open(newline="", encoding="utf-8") as f:
        v = {(r["geo"], r["period"], r["item"]): float(r["value"]) for r in csv.DictReader(f)}
    return v, sorted({y for g, y, _i in v if g == "BG"}), json.loads((DATA_DIR / "meta.json").read_text())


def bn(mn: float, digits: int = 1) -> str:
    return f"€{mn / 1000:,.{digits}f} billion"


def short(mn: float) -> str:
    return f"€{mn / 1000:,.2f}bn"


def received(v: dict, y: str, g: str = "BG") -> float:
    return v[(g, y, "budget")] + v[(g, y, "recovery")]


def totals(v: dict, years: list[str]) -> dict:
    t = {k: sum(v[("BG", y, k)] for y in years) for k in
         ("budget", "recovery", "cohesion", "natural", "administration", "paid", "customs")}
    t["received"] = t["budget"] + t["recovery"]
    t["net"] = t["received"] - t["paid"]
    t["other"] = t["budget"] - t["cohesion"] - t["natural"]
    return t


def net_share(v: dict, years: list[str]) -> dict[str, float]:
    """Net receipts as a share of gross national income over the years given, without spending on
    the EU institutions, which are mostly in Belgium and Luxembourg."""
    out = {}
    for g in EU_MEMBERS:
        if all((g, y, "gni") in v for y in years):
            net = sum(received(v, y, g) - v[(g, y, "administration")] - v[(g, y, "paid")] for y in years)
            out[g] = 100 * net / sum(v[(g, y, "gni")] for y in years)
    return out


def signed(x: float) -> str:
    return viz.signed(x) + "%"


def sentences(v: dict, years: list[str]) -> tuple[str, list[str]]:
    t, last = totals(v, years), years[-1]
    lead = (f"Bulgaria received {bn(t['received'])} from the EU between joining in {years[0]} and the end of "
            f"{last}, and paid in {bn(t['paid'])}.")
    rest = [f"That leaves {bn(t['net'])} more received than paid, or {t['received'] / t['paid']:.1f} euros "
            f"back for every euro paid in."]
    r, p = received(v, last), v[("BG", last, "paid")]
    rest.append(f"In {last} alone the country received {bn(r)} and paid in {bn(p)}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    v, years, meta = load()
    e = html.escape
    t, first, last = totals(v, years), years[0], years[-1]
    lead, rest = sentences(v, years)
    dated = f", file of {fmt_date(meta['file_date'])}" if meta.get("file_date") else ""
    src = f"European Commission, EU spending and revenue{dated}, retrieved {fmt_date(meta['retrieved'])}"
    url = meta["page_url"]
    span = f"{first} to {last}"

    def pts(f):
        return [{"period": y, "value": f(y), "status": ""} for y in years]
    title = f"EU money received and paid in by Bulgaria, {span}"
    series = [{"name": "Received", "key": "bg", "points": pts(lambda y: received(v, y))},
              {"name": "Paid in", "key": "ea", "points": pts(lambda y: v[("BG", y, "paid")])}]
    opts = dict(tick_fmt=lambda x: f"€{x / 1000:g}bn" if x else "0", value_fmt=short, hover_label=str)
    chart = (line_chart(series, title, 720, 340, "wide", x_label=lambda p: p if int(p) % 3 == 1 else "", **opts)
             + line_chart(series, title, 360, 280, "narrow", x_label=lambda p: p if int(p) % 6 == 1 else "", **opts))

    parts = sorted([("Farming, fisheries, rural areas and the environment", t["natural"]),
                    ("Regions, roads, jobs and training (cohesion policy)", t["cohesion"]),
                    ("Pandemic recovery money (NextGenerationEU)", t["recovery"])], key=lambda r: -r[1])
    parts.append(("Everything else, such as research, student exchanges, borders and aid agreed before joining", t["other"]))
    prow = "".join(f'<tr><th scope="row">{e(n)}</th><td>{bn(x)}</td><td>{100 * x / t["received"]:.0f}%</td></tr>'
                   for n, x in parts)

    cmp_years = years[-SPAN:]
    share = net_share(v, cmp_years)
    ranked = ranks.order(share, high_first=True)
    when = f"{cmp_years[0]} to {cmp_years[-1]}"
    pays = [g for g, x in ranked if round(x, 1) < 0]
    rtitle = f"Money received from the EU minus money paid in, {when}"
    rnote = f"Share of gross national income, {when}. Above zero, a country received more than it paid in."
    ranking = f"""
  <section class="block">
    <h2>Who receives more than it pays</h2>
    <p>{e(f"Bulgaria's gain was worth {share['BG']:.1f}% of its national income in {when}, {ranks.phrase(ranked, 'highest')}. "
          f"In {len(pays)} of the {len(ranked)} countries, payments in were larger than receipts.")}</p>
    {embed.visual("eu-money-countries", PATH, rtitle, viz.diverging([(COUNTRY[g], x) for g, x in ranked], signed, bold="Bulgaria"),
                  legend=rnote, source=src, source_url=url)}
    <p class="note">{e(rnote)} Spending on the EU's own institutions is left out here, because most of it
    goes to Belgium and Luxembourg, where they are based.</p>
  </section>""" if "BG" in share and len(share) > 20 else ""

    later = f"""
  <section class="block">
    <h2>Paid after these figures end</h2>
    <p>The Commission's file stops at {last}. On {LATER['when']} it also
    <a href="{LATER['url']}">paid Bulgaria {LATER['amount']}</a>, the last payment under the country's recovery
    plan. This page will include it once the Commission publishes its figures for {LATER['year']}.</p>
  </section>""" if last < LATER["year"] else ""

    trows = "\n".join(
        f'<tr><th scope="row">{y}</th><td>{short(received(v, y))}</td><td>{short(v[("BG", y, "recovery")]) if v[("BG", y, "recovery")] else "None"}</td>'
        f'<td>{short(v[("BG", y, "paid")])}</td><td>{short(received(v, y) - v[("BG", y, "paid")])}</td>'
        f'<td>{100 * (received(v, y) - v[("BG", y, "paid")]) / v[("BG", y, "gni")]:.1f}%</td></tr>' for y in reversed(years))
    trend = viz.trend([], [received(v, y) for y in years], caption=f"Received each year, {span}")
    body = f"""
<article class="indicator">
  {nav.kicker("eumoney")}
  <h1>EU money in Bulgaria</h1>
  <section class="hero">
    {embed.headline("eu-money-headline", PATH, "EU money in Bulgaria", f'''
      <span class="num">{bn(t['received'])}</span>
      <span class="num-label">Received from the EU, {span}</span>
      {trend}''',
                    like="eu-money")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Received and paid in, year by year</h2>
    {embed.block("eu-money", PATH, title,
                 '<span class="key s-bg"></span>Received <span class="key s-ea"></span>Paid in '
                 '<span class="hint">Euros per year, in the prices of each year.</span>', chart, src, url)}
    <p class="note">Payments move in waves, because projects are paid for years after a budget is agreed and the
    recovery money came in a few large installments.</p>
  </section>

  <section class="block">
    <h2>What the money was for</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">{span}</th><th scope="col">Received</th><th scope="col">Share</th></tr></thead>
      <tbody>{prow}</tbody>
    </table></div>
    <p class="note">The first two groups are headings of the EU's regular budget. All NextGenerationEU money is
    counted as recovery money, including the part spent on regions and rural areas.</p>
  </section>
{ranking}
{later}
  <section class="block two">
    <div>
      <h2>What Bulgaria pays</h2>
      <p>Most of the payment depends on the size of the economy. Smaller parts depend on VAT and, since 2021,
      on plastic packaging that is not recycled. Countries also pass on most of the customs duties they collect at
      the EU's outer border, which came to {bn(t['customs'])} for Bulgaria in {span}.</p>
    </div>
    <div>
      <h2>What the figures leave out</h2>
      <p>Money is counted in the country where it was paid out, and a project in Bulgaria can be built by a company from
      elsewhere. The totals also say nothing about gains that never pass through the EU budget, such
      as trade inside the single market or the freedom to work abroad.</p>
    </div>
  </section>

  <section class="block">
    <h2>Every year since joining</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Received</th><th scope="col">Of which recovery money</th><th scope="col">Paid in</th><th scope="col">Difference</th><th scope="col">Difference, share of national income</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/eu-money.csv" download>Download as CSV</a> (EUR million)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>European Commission, Directorate-General for Budget</dd>
      <dt>File</dt><dd><a href="{e(url)}">EU spending and revenue</a>, <a href="{e(meta['file_url'])}">workbook with one sheet per year</a>{e(dated)}</dd>
      <dt>Received</dt><dd>Total expenditure in the country plus, from 2021, total NextGenerationEU expenditure</dd>
      <dt>Paid in</dt><dd>Total own resources, including customs duties, with the yearly balances and adjustments</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. The sums, differences and shares are our calculation, so they
    can differ from the "operating budgetary balance" the Commission publishes, which leaves out customs duties and
    administration. The Commission notes that its file is for presentation purposes and that
    dividing EU spending among countries is never exact.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is &copy; European Union, reused under
    the Commission's <a href="https://commission.europa.eu/legal-notice_en">reuse policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": t["received"], "period": last, "since": first, "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": "European Commission, EU spending and revenue", "url": url,
                          "retrieved": meta["retrieved"]}}
    return page(f"EU money in Bulgaria: {bn(t['received'])} received since {first}", lead, PATH, body), summary
