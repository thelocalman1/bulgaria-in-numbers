"""The house prices page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/house-prices/."""
from __future__ import annotations

import html
import json

import embed
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT
from eurostat import EU_MEMBERS, load_csv

DATA_DIR = ROOT / "data" / "house-prices"
PATH = "/house-prices/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by: dict[tuple, list[dict]] = {}
    for r in load_csv(DATA_DIR / "house_price_index.csv"):
        by.setdefault((r["geo"], r["purchase"], r["unit"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def q_short(p: str) -> str:
    y, q = p.split("-Q")
    return f"Q{q} {y}"


def q_long(p: str) -> str:
    y, q = p.split("-Q")
    return f"the {ORD[int(q)]} quarter of {y}"


def pct(v: float) -> str:
    return f"{v:.1f}%"


def signed(v: float) -> str:
    return viz.signed(v) + "%"


def prov(r: dict) -> str:
    return " (provisional)" if "p" in r.get("status", "") else ""


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def ranked(by: dict, period: str) -> list[tuple[str, float]]:
    vals = {g: r["value"] for g in EU_MEMBERS for r in by.get((g, "TOTAL", "RCH_A"), []) if r["period"] == period}
    return ranks.order(vals, high_first=True)


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[("BG", "TOTAL", "RCH_A")]
    cur, p = bg[-1], bg[-1]["period"]
    v = cur["value"]
    verb = (f"cost {abs(v):.1f}% more" if v > 0 else f"cost {abs(v):.1f}% less" if v < 0
            else "cost the same")
    lead = (f"Homes in Bulgaria {verb} in {q_long(p)} than a year earlier, according to "
            f"{'the first, provisional figures of ' if prov(cur) else ''}Eurostat's house price index.")
    rest = []
    eu = at(by.get(("EU27_2020", "TOTAL", "RCH_A"), []), p)
    if eu:
        rest.append(f"Across the EU, prices {'rose' if eu['value'] > 0 else 'fell'} {abs(eu['value']):.1f}% over the same year.")
    r = ranked(by, p)
    ph = ranks.phrase(r, "highest")
    if ph and v > 0:
        rest.append(f"Bulgaria's rise was {ph}.")
    idx = by.get(("BG", "TOTAL", "I15_Q"), [])
    last = at(idx, p)
    if last:
        rest.append(f"Compared with 2015, Bulgarian home prices are {last['value'] / 100:.1f} times as high."
                    if last["value"] >= 200 else
                    f"Compared with 2015, Bulgarian home prices are {abs(last['value'] - 100):.0f}% "
                    f"{'higher' if last['value'] >= 100 else 'lower'}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[("BG", "TOTAL", "RCH_A")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    eu = by.get(("EU27_2020", "TOTAL", "RCH_A"), [])
    start = bg[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": bg},
              {"name": "EU", "key": "ea", "points": [r for r in eu if r["period"] >= start]}]
    title = f"House prices, change from a year earlier, Bulgaria and EU, {q_short(start)} to {q_short(p)}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}%", value_fmt=pct, hover_label=q_short,
                x_label=lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 4 == 0 else ""}))

    r = ranked(by, p)
    new = by.get(("BG", "DW_NEW", "RCH_A"), [])
    old = by.get(("BG", "DW_EXST", "RCH_A"), [])
    n, o = at(new, p), at(old, p)
    kinds = ""
    if n and o:
        kinds = f"""
  <section class="block">
    <h2>New homes and older homes</h2>
    <p>{e(f"Prices of newly built homes changed by {signed(n['value'])} from a year earlier in {q_long(p)}, "
          f"and prices of existing homes by {signed(o['value'])}.")} A home counts as new when it is
    sold for the first time after it is built; every later sale counts as an existing home.</p>
  </section>"""

    qq = {x["period"]: x for x in by.get(("BG", "TOTAL", "RCH_Q"), [])}
    nn, oo, ee = ({x["period"]: x for x in s} for s in (new, old, eu))

    def cell(d, k):
        return pct(d[k]["value"]) if k in d else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{q_short(x["period"])}{prov(x)}</th><td>{pct(x["value"])}</td>'
        f'<td>{cell(qq, x["period"])}</td><td>{cell(nn, x["period"])}</td><td>{cell(oo, x["period"])}</td>'
        f'<td>{cell(ee, x["period"])}</td></tr>' for x in reversed(bg[-24:]))
    _trend = viz.trend([], [x["value"] for x in bg[-12:]], mode="line",
                       caption=f"Change from a year earlier, {q_short(bg[-12:][0]['period'])} to {q_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("houseprices")}
  <h1>House prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("house-prices-headline", PATH, "House prices in Bulgaria", f"""
      <span class="num">{signed(cur['value'])}</span>
      <span class="num-label">Change in house prices from a year earlier, {q_short(p)}{prov(cur)}</span>
      {_trend}""",
                    like="house-prices")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>How fast prices have risen since {start[:4]}, Bulgaria and the EU</h2>
    {embed.block("house-prices", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">Change from the same quarter a year earlier.</span>',
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(meta["dataset"]))}
  </section>

  <section class="block">
    <h2>Change in {q_short(p)} across the EU</h2>
    <p>Countries are listed from the fastest rise to the largest fall, for the quarter of Bulgaria's newest figure.</p>
    {embed.visual("house-prices-eu", PATH, f"Change in house prices across the EU, {q_short(p)}", f"""<ol class="ranking">
{ranks.bars(r, signed)}
    </ol>""",
                  legend="Change from the same quarter a year earlier.",
                  like="house-prices")}
    <p class="note">Change in house prices from the same quarter a year earlier.{ranks.missing(r, q_short(p))}</p>
  </section>
{kinds}

  <section class="block two">
    <div>
      <h2>What this index measures</h2>
      <p>The house price index follows the prices that households pay for homes, new and
      existing, from apartments to houses, whatever their use. It compares like with like,
      so a quarter in which more large or central homes are sold does not by itself raise the
      index. Bulgaria's index is compiled by the National Statistical Institute and published
      by Eurostat, which publishes the same index for every EU country.</p>
    </div>
    <div>
      <h2>What it leaves out</h2>
      <p>The index tracks how prices change, not what a home costs in euros per square meter.
      It covers the whole country, so a fast rise in Sofia and a slow one in smaller towns
      come out as one average. Rents are not part of it; they are counted in inflation. Crowding, owners and tenants, and
      what housing costs take from income are on the <a href="/housing-conditions/">housing conditions</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Quarter by quarter</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">Bulgaria, change from a year earlier</th><th scope="col">Bulgaria, change on the previous quarter</th><th scope="col">New homes, year on year</th><th scope="col">Existing homes, year on year</th><th scope="col">EU, change from a year earlier</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/house-price-index.csv" download>Download as CSV</a> (all EU countries, from {start[:4]})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data compiled in Bulgaria by the National Statistical Institute</dd>
      <dt>Dataset</dt><dd><a href="{BROWSER.format(meta['dataset'])}">{e(meta.get('dataset_label') or 'House price index')}</a>, code {e(meta['dataset'])}, all dwellings (TOTAL), new dwellings (DW_NEW) and existing dwellings (DW_EXST), annual rate of change (RCH_A), quarterly rate of change (RCH_Q) and index 2015 = 100 (I15_Q). Updated by Eurostat {fmt_date(meta.get('eurostat_updated', ''))}. <a href="{e(meta['query_url'])}">API query</a></dd>
      <dt>Latest period</dt><dd>{q_short(p)}{prov(cur)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Rates of change are those published by Eurostat;
    the rankings and the comparison with 2015 are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER.format(meta["dataset"]),
                          "retrieved": meta["retrieved"]}}
    return page(f"House prices in Bulgaria: {signed(cur['value'])} in a year", lead, PATH, body), summary
