"""The labor costs page. build_site passes in its shared page() wrapper. No figures are typed
here; every number comes from data/labor-costs/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT
from page_house_prices import q_long, q_short, signed

DATA_DIR = ROOT / "data" / "labor-costs"
PATH = "/labor-costs/"
TOTAL, WAGES, OTHER, HOUR = "lci_total", "lci_wages", "lci_other", "hourly_cost"
SECTORS = {"lci_industry": "Industry", "lci_construction": "Construction",
           "lci_services": "Business services, trade and transport",
           "lci_public": "Public administration, education, health and other services"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def eur(v: float) -> str:
    return f"€{v:.2f}"


def sentences(by: dict) -> tuple[str, list[str]]:
    cur = by[(TOTAL, "BG")][-1]
    p, v = cur["period"], round(cur["value"], 1)
    change = f"{v:.1f}% more" if v > 0 else f"{-v:.1f}% less" if v < 0 else "the same"
    than = "than" if v else "as"
    lead = (f"An hour of work cost employers in Bulgaria {change} in {q_long(p)} {than} a year earlier, "
            f"according to {'provisional ' if 'p' in cur['status'] else ''}figures from Eurostat.")
    rest = []
    eu = tp.at(by.get((TOTAL, tp.EU), []), p)
    if eu:
        rest.append(f"The change across the EU was {signed(eu['value'])}.")
    ph = tp.place(by, TOTAL, p)
    if ph:
        rest.append(f"Bulgaria's rate was {ph}.")
    h = by.get((HOUR, "BG"))
    if h:
        c = h[-1]
        s = f"An hour of work cost {eur(c['value'])} on average in {c['period']}"
        heu = tp.at(by.get((HOUR, tp.EU), []), c["period"])
        s += f", against {eur(heu['value'])} in the EU." if heu else "."
        rest.append(s)
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(TOTAL, "BG")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    ds = meta["series"][TOTAL]["dataset"]
    eu = by.get((TOTAL, tp.EU), [])
    start = max(bg[0]["period"], eu[0]["period"] if eu else "")
    got = f"retrieved {fmt_date(meta['retrieved'])}"
    src = f"Eurostat, dataset {ds}, {got}"
    title = f"Hourly labor costs, change from a year earlier, Bulgaria and EU, {q_short(start)} to {q_short(p)}"

    hourly = ""
    h = by.get((HOUR, "BG"))
    if h:
        hp, hds = h[-1]["period"], meta["series"][HOUR]["dataset"]
        ph = tp.place(by, HOUR, hp)
        intro = (f"An hour of work cost employers in Bulgaria {eur(h[-1]['value'])} on average in {hp}"
                 + (f", {ph}" if ph else "") + ". Countries are listed from the lowest cost to the highest.")
        hourly = tp.ranking_block(
            by, HOUR, hp, f"What an hour of work costs across the EU, {hp}", intro, eur,
            f"Average labor cost per hour worked in {hp}, in euros, in industry, construction and services except "
            "public administration. Not adjusted for differences in prices between countries.", high_first=False,
            slug="hourly-labor-cost-eu", path=PATH, title=f"Labor cost per hour across the EU, {hp}",
            source=f"Eurostat, dataset {hds}, {got}")

    srows = "\n".join(
        f'<tr><th scope="row">{e(name)}</th><td>{signed(r["value"])}</td></tr>'
        for k, name in SECTORS.items() for r in [tp.at(by.get((k, "BG"), []), p)] if r)
    sectors = f"""
  <section class="block">
    <h2>Which parts of the economy got more expensive</h2>
    <p>Change in hourly labor costs in Bulgaria from a year earlier, {q_short(p)}.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Part of the economy</th><th scope="col">Change from a year earlier</th></tr></thead>
      <tbody>{srows}</tbody>
    </table></div>
  </section>""" if srows else ""

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, geo, q):
        r = idx.get((key, geo), {}).get(q)
        return signed(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{q_short(r["period"])}{tp.est(r)}</th><td>{signed(r["value"])}</td>'
        f'<td>{cell(WAGES, "BG", r["period"])}</td><td>{cell(OTHER, "BG", r["period"])}</td>'
        f'<td>{cell(TOTAL, tp.EU, r["period"])}</td></tr>' for r in reversed(bg[-24:]))
    trend = viz.trend([], [r["value"] for r in bg[-12:]],
                      caption=f"Change from a year earlier, {q_short(bg[-12:][0]['period'])} to {q_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("laborcosts")}
  <h1>Labor costs in Bulgaria</h1>
  <section class="hero">
    {embed.headline("labor-costs-headline", PATH, "Labor costs in Bulgaria", f"""
      <span class="num">{signed(cur['value'])}</span>
      <span class="num-label">Change in hourly labor costs from a year earlier, {q_short(p)}{tp.est(cur)}</span>
      {trend}""",
                    like="labor-costs")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>How fast labor costs have grown since {start[:4]}, Bulgaria and the EU</h2>
    {embed.block("labor-costs", PATH, title,
                 tp.legend(hint="Cost of an hour of work, change from the same quarter a year earlier."),
                 tp.bg_eu_chart(by, TOTAL, title, lambda v: f"{v:.1f}%", tick_fmt=lambda t: f"{t:g}%", since=start,
                                hover_label=q_short, every=2),
                 src, tp.BROWSER.format(ds))}
  </section>
{tp.ranking_block(by, TOTAL, p, f"Change in {q_short(p)} across the EU", "Countries are listed from the fastest rise to the slowest.", signed, f"Change in hourly labor costs from the same quarter a year earlier, {q_short(p)}.",
                  slug="labor-costs-eu", path=PATH, title=f"Change in hourly labor costs across the EU, {q_short(p)}", source=src, when=q_short(p))}
{hourly}
{sectors}

  <section class="block two">
    <div>
      <h2>What counts as a labor cost</h2>
      <p>The figure covers what an employer pays for an hour of work: the gross wage with bonuses,
      plus the social security contributions and payroll taxes paid on top of it. An
      employee sees only part of this money. Gross pay per month is on the <a href="/wages/">wages</a> page.</p>
    </div>
    <div>
      <h2>Inflation is not taken out</h2>
      <p>These are changes in euros, so part of a rise only makes up for higher prices. The
      <a href="/inflation/">inflation</a> page shows how fast prices grew over the same months.
      Farming is left out of the figures.</p>
    </div>
  </section>

  <section class="block">
    <h2>Quarter by quarter</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">Bulgaria, all labor costs</th><th scope="col">Bulgaria, wages</th><th scope="col">Bulgaria, other costs</th><th scope="col">EU, all labor costs</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Change from the same quarter a year earlier.</p>
    <p class="download"><a href="/data/labor-costs.csv" download>Download as CSV</a> (all EU countries, from {bg[0]['period'][:4]})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data compiled in Bulgaria by the National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {TOTAL: "All labor costs", WAGES: "Wages and salaries", OTHER: "Other labor costs", HOUR: "Cost per hour in euros", **SECTORS})}
      <dt>Latest period</dt><dd>{q_short(p)}{tp.est(cur)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat; the
    rankings are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {ds}", "url": tp.BROWSER.format(ds),
                          "retrieved": meta["retrieved"]}}
    return page(f"Labor costs in Bulgaria: {signed(cur['value'])} in a year", lead, PATH, body), summary
