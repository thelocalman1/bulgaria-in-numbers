"""The construction page. build_site passes in its shared page() wrapper. No figures are typed
here; every number comes from data/construction/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT, month_name, month_short
from page_house_prices import signed

DATA_DIR = ROOT / "data" / "construction"
PATH = "/construction/"
YOY, MOM, INDEX = "output_yoy", "output_mom", "output_index"
CHART_SINCE = "2005-01"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def moved(v: float, up: str = "rose", down: str = "fell") -> str:
    v = round(v, 1)
    return f"{up} {v:.1f}%" if v > 0 else f"{down} {-v:.1f}%" if v < 0 else "did not change"


def sentences(by: dict) -> tuple[str, list[str]]:
    cur = by[(YOY, "BG")][-1]
    p, v = cur["period"], round(cur["value"], 1)
    change = f"{v:.1f}% more" if v > 0 else f"{-v:.1f}% less" if v < 0 else "as much"
    than = "than" if v else "as"
    lead = (f"Builders in Bulgaria did {change} work in {month_name(p)} {than} a year earlier, according to "
            f"{'provisional ' if 'p' in cur['status'] else ''}figures from Eurostat.")
    rest = []
    eu = tp.at(by.get((YOY, tp.EU), []), p)
    if eu:
        rest.append(f"Across the EU, construction output {moved(eu['value'])} over the same year.")
    m = tp.at(by.get((MOM, "BG"), []), p)
    if m:
        s = f"Compared with {month_name(by[(MOM, 'BG')][-2]['period'])}, output in Bulgaria {moved(m['value'])}"
        s += ", after the usual seasonal swings are taken out."
        rest.append(s)
    i = tp.at(by.get((INDEX, "BG"), []), p)
    if i and round(i["value"] - 100):
        rest.append(f"It was {abs(i['value'] - 100):.0f}% {'above' if i['value'] > 100 else 'below'} the average for 2021.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(YOY, "BG")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    ds = meta["series"][YOY]["dataset"]
    start = max(CHART_SINCE, by[(INDEX, "BG")][0]["period"])
    src = f"Eurostat, dataset {ds}, retrieved {fmt_date(meta['retrieved'])}"
    title = f"Construction output, Bulgaria and EU, 2021 = 100, {month_short(start)} to {month_short(p)}"
    peak = max(by[(INDEX, "BG")], key=lambda r: r["value"])

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, geo, q, fmt=signed):
        r = idx.get((key, geo), {}).get(q)
        return fmt(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{month_name(r["period"])}{tp.est(r)}</th><td>{signed(r["value"])}</td>'
        f'<td>{cell(MOM, "BG", r["period"])}</td><td>{cell(INDEX, "BG", r["period"], lambda v: f"{v:.1f}")}</td>'
        f'<td>{cell(YOY, tp.EU, r["period"])}</td></tr>' for r in reversed(bg[-24:]))
    trend = viz.trend([], [r["value"] for r in bg[-13:]],
                      caption=f"Change from a year earlier, {month_short(bg[-13:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("construction")}
  <h1>Construction in Bulgaria</h1>
  <section class="hero">
    {embed.headline("construction-headline", PATH, "Construction in Bulgaria", f"""
      <span class="num">{signed(cur['value'])}</span>
      <span class="num-label">Change in construction output from a year earlier, {month_name(p)}{tp.est(cur)}</span>
      {trend}""",
                    like="construction")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Building activity since {start[:4]}, Bulgaria and the EU</h2>
    <p>{e(f"The busiest month for Bulgarian builders since {by[(INDEX, 'BG')][0]['period'][:4]} was {month_name(peak['period'])}, when output "
          f"stood at {peak['value']:.0f} on this scale.")}</p>
    {embed.block("construction", PATH, title, tp.legend(hint="Volume of construction work, average of 2021 = 100."),
                 tp.bg_eu_chart(by, INDEX, title, lambda v: f"{v:.1f}", since=start, hover_label=month_name),
                 src, tp.BROWSER.format(ds))}
  </section>
{tp.ranking_block(by, YOY, p, f"Construction in {month_name(p)} across the EU", "Countries are listed from the fastest rise to the largest fall.", signed, f"Change in construction output from the same month a year earlier, {month_name(p)}.",
                  slug="construction-eu", path=PATH, title=f"Change in construction output across the EU, {month_name(p)}", source=src, when=month_name(p), both_ways=True)}

  <section class="block two">
    <div>
      <h2>What counts as construction</h2>
      <p>The index covers homes, offices and factories as well as roads, bridges and pipelines, and
      includes repairs. It measures the amount of work done, so higher prices for
      cement or labor do not raise it.</p>
    </div>
    <div>
      <h2>Why one month says little</h2>
      <p>Weather and the end of a single large project can move the monthly figure by several
      points, and recent months are often revised. What homes sell for is on the
      <a href="/house-prices/">house prices</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria, change from a year earlier</th><th scope="col">Bulgaria, change on the previous month</th><th scope="col">Bulgaria, 2021 = 100</th><th scope="col">EU, change from a year earlier</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/construction.csv" download>Download as CSV</a> (all EU countries, from {bg[0]['period'][:4]})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data compiled in Bulgaria by the National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {YOY: "Change from a year earlier", MOM: "Change on the previous month", INDEX: "Index"})}
      <dt>Latest period</dt><dd>{month_name(p)}{tp.est(cur)}</dd>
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
    return page(f"Construction in Bulgaria: {signed(cur['value'])} in a year", lead, PATH, body), summary
