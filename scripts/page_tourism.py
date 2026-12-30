"""The tourism page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/tourism/."""
from __future__ import annotations

import html

import embed
import nav
import trip_spending
import trips
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "tourism"
PATH = "/tourism/"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def big(v: float) -> str:
    """12,345,678 -> '12.3 million'; 456,789 -> '456,800'."""
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f} million"
    return f"{round(v, -2):,.0f}"


def year_ago(period: str) -> str:
    return f"{int(period[:4]) - 1}{period[4:]}"


def twelve(series: list[dict], end: str) -> float | None:
    """Sum of the 12 months to `end`, or None if a month is missing."""
    months = [r for r in series if year_ago(end) < r["period"] <= end]
    return sum(r["value"] for r in months) if len(months) == 12 else None


def contiguous(series: list[dict]) -> list[dict]:
    """The newest run of months with no gap (Eurostat keeps some older months confidential)."""
    out = series[-1:]
    for r in reversed(series[:-1]):
        y, m = map(int, out[0]["period"].split("-"))
        want = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        if r["period"] != want:
            break
        out.insert(0, r)
    return out


def sentences(by: dict) -> tuple[str, list[str]]:
    tot = by[("nights_TOTAL", "BG")]
    cur, p = tot[-1], tot[-1]["period"]
    prev = tp.at(tot, year_ago(p))
    lead = (f"Hotels, guesthouses, campsites and other tourist accommodation in Bulgaria recorded "
            f"{big(cur['value'])} nights in {month_name(p)}{tp.est(cur)}")
    if prev:
        ch = viz.pct_change(cur["value"], prev["value"])
        lead += (f", about as many as in {month_name(prev['period'])}" if abs(ch) < 0.05 else
                 f", {abs(ch):.1f}% {'more' if ch > 0 else 'fewer'} than in {month_name(prev['period'])}")
    lead += "."
    rest = []
    fo = tp.at(by.get(("nights_FOR", "BG"), []), p)
    if fo and cur["value"]:
        rest.append(f"Guests from abroad accounted for {fo['value'] / cur['value'] * 100:.0f}% of those nights.")
    a, b = twelve(tot, p), twelve(tot, year_ago(p))
    if a and b:
        ch = viz.pct_change(a, b)
        rest.append(f"Over the 12 months to {month_name(p)} the total came to {big(a)} nights, "
                    + ("about the same as in the 12 months before." if abs(ch) < 0.05 else
                       f"{abs(ch):.1f}% {'up' if ch > 0 else 'down'} on the 12 months before."))
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    tot = by[("nights_TOTAL", "BG")]
    cur, p = tot[-1], tot[-1]["period"]
    lead, rest = sentences(by)
    fo = by.get(("nights_FOR", "BG"), [])
    do = by.get(("nights_DOM", "BG"), [])
    yt, yf, yd = (by.get((f"nights_year_{k}", "BG"), []) for k in ("TOTAL", "FOR", "DOM"))
    ya = {r["period"]: r for r in by.get(("arrivals_year_TOTAL", "BG"), [])}
    m = meta["series"]["nights_TOTAL"]
    main_block = ""
    if yf and yd:
        y0, y1 = yt[0]["period"], yt[-1]["period"]
        title = f"Nights spent at tourist accommodation in Bulgaria per year, {y0} to {y1}"
        series = [{"name": "Guests from abroad", "key": "bg", "points": yf},
                  {"name": "Guests from Bulgaria", "key": "ea", "points": yd}]
        opts = dict(tick_fmt=lambda v: f"{v / 1e6:g}m", value_fmt=lambda v: f"{v / 1e6:.1f} million",
                    hover_label=str, x_label=lambda q: q if int(q) % 2 == 0 else "")
        chart = (line_chart(series, title, 720, 340, "wide", **opts)
                 + line_chart(series, title, 360, 280, "narrow",
                              **{**opts, "x_label": lambda q: q if int(q) % 4 == 0 else ""}))
        my = meta["series"]["nights_year_TOTAL"]
        main_block = f"""
  <section class="block">
    <h2>Nights by guests from abroad and from Bulgaria, year by year</h2>
    {embed.block("tourist-nights", PATH, title,
                 '<span class="key s-bg"></span>Guests from abroad <span class="key s-ea"></span>Guests from Bulgaria'
                 '<span class="hint">Nights per year, in millions.</span>',
                 chart, f"Eurostat, dataset {my['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format(my["dataset"]))}
    <p class="note">The fall in 2020 and 2021 came with the travel limits of the pandemic.</p>
  </section>"""

    run = contiguous(tot)
    month_block = ""
    if len(run) >= 13:
        rf = [r for r in fo if r["period"] >= run[0]["period"]]
        rd = [r for r in do if r["period"] >= run[0]["period"]]
        mt = f"Nights spent at tourist accommodation in Bulgaria per month, {month_name(run[0]['period'])} to {month_name(p)}"
        ms = [{"name": "Guests from abroad", "key": "bg", "points": rf},
              {"name": "Guests from Bulgaria", "key": "ea", "points": rd}]
        mo = dict(tick_fmt=lambda v: f"{v / 1e6:g}m", value_fmt=lambda v: f"{v:,.0f}", hover_label=month_short,
                  x_label=lambda q: q[:4] if q.endswith("-01") else "")
        mchart = (line_chart(ms, mt, 720, 320, "wide", **mo) + line_chart(ms, mt, 360, 260, "narrow", **mo))
        month_block = f"""
  <section class="block">
    <h2>Month by month since {month_name(run[0]['period'])}</h2>
    {embed.block("tourist-nights-monthly", PATH, mt,
                 '<span class="key s-bg"></span>Guests from abroad <span class="key s-ea"></span>Guests from Bulgaria'
                 '<span class="hint">Nights per month, in millions.</span>',
                 mchart, f"Eurostat, dataset {m['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format(m["dataset"]))}
    <p class="note">Summer on the Black Sea coast and winter in the ski resorts give the year two peaks. Eurostat keeps some months of 2019 to 2023 confidential, so the monthly chart starts after the last gap.</p>
  </section>"""

    fby, dby = {r["period"]: r for r in yf}, {r["period"]: r for r in yd}
    yrows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{r["value"]:,.0f}</td>'
        f'<td>{fby[r["period"]]["value"]:,.0f}</td><td>{dby[r["period"]]["value"]:,.0f}</td>'
        f'<td>{ya[r["period"]]["value"]:,.0f}</td><td>{r["value"] / ya[r["period"]]["value"]:.1f}</td></tr>'
        for r in reversed(yt) if r["period"] in fby and r["period"] in dby and r["period"] in ya)
    stay = ""
    if yrows:
        stay = f"""
  <section class="block">
    <h2>Each year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Nights, all guests</th><th scope="col">From abroad</th><th scope="col">From Bulgaria</th><th scope="col">Guests arriving</th><th scope="col">Nights per guest</th></tr></thead>
      <tbody>
{yrows}
      </tbody>
    </table>
    </div>
    <p class="note">Nights per guest is our calculation: nights divided by arrivals.</p>
  </section>"""

    npt = by.get(("nights_per_1000", "BG"))
    rank_block = ""
    if npt:
        ny = npt[-1]["period"]
        rank_block = tp.ranking_block(
            by, "nights_per_1000", ny, f"Tourist nights per 1,000 residents in {ny}, across the EU",
            "This compares the size of tourism with the size of each country's population. Countries are "
            "listed from the most nights per resident to the fewest.",
            lambda v: f"{v:,.0f}", f"Nights spent at tourist accommodation per 1,000 inhabitants, {ny}.",
            slug="tourist-nights-eu", path=PATH, title=f"Tourist nights per 1,000 residents across the EU, {ny}",
            source=f"Eurostat, dataset {meta['series']['nights_per_1000']['dataset']}, retrieved {fmt_date(meta['retrieved'])}")

    mrows = "\n".join(
        f'<tr><th scope="row">{month_name(r["period"])}{tp.est(r)}</th><td>{r["value"]:,.0f}</td>'
        f'<td>{tp.at(fo, r["period"])["value"]:,.0f}</td><td>{tp.at(do, r["period"])["value"]:,.0f}</td>'
        f'<td>{viz.signed(viz.pct_change(r["value"], tp.at(tot, year_ago(r["period"]))["value"]))}%</td></tr>'
        if tp.at(fo, r["period"]) and tp.at(do, r["period"]) and tp.at(tot, year_ago(r["period"])) else
        f'<tr><th scope="row">{month_name(r["period"])}</th><td>{r["value"]:,.0f}</td><td colspan="3">n/a</td></tr>'
        for r in reversed(run[-24:]))

    _trend = viz.trend([], [r["value"] for r in run[-25:]],
                       caption=f"Nights per month, {month_short(run[-25:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("tourism")}
  <h1>Tourism in Bulgaria</h1>
  <section class="hero">
    {embed.headline("tourism-headline", PATH, "Tourist nights in Bulgaria", f"""
      <span class="num">{cur['value'] / 1e6:.1f}</span>
      <span class="num-label">Million nights spent at tourist accommodation, {month_name(p)}{tp.est(cur)}</span>
      {_trend}""",
                    source=f"Eurostat, dataset {m['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=tp.BROWSER.format(m["dataset"]))}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

{main_block}
{month_block}
{rank_block}
{stay}
{trips.section(PATH, fmt_date) if trips.available() else ""}
{trip_spending.section(PATH, fmt_date) if trip_spending.available() else ""}

  <section class="block two">
    <div>
      <h2>What is counted</h2>
      <p>Bulgaria's National Statistical Institute asks hotels, guesthouses, holiday homes
      and campsites how many guests arrived and how many nights they stayed, and Eurostat
      publishes the results for every EU country in the same way. A night is one guest
      staying one night, so a family of four on a week's holiday adds 28 nights. Stays with
      friends and family are not included.</p>
    </div>
    <div>
      <h2>Why the latest months can change</h2>
      <p>The monthly figures reach Eurostat about two months after the month ends, and a
      late reply from an accommodation business can still move them slightly afterward.
      Figures marked provisional may be revised.</p>
    </div>
  </section>

  <section class="block">
    <h2>The latest months</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Nights, all guests</th><th scope="col">From abroad</th><th scope="col">From Bulgaria</th><th scope="col">Change on a year earlier</th></tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/tourism.csv" download>Download all tourism figures as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from the accommodation survey of Bulgaria's National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {"nights_year_TOTAL": "Nights per year", "arrivals_year_TOTAL": "Arrivals per year", "nights_TOTAL": "Nights, all guests", "nights_FOR": "Nights, guests from abroad", "nights_DOM": "Nights, guests from Bulgaria", "arrivals_TOTAL": "Arrivals", "nights_per_1000": "Nights per 1,000 residents"})}
      {trips.source_row(fmt_date) if trips.available() else ""}
      {trip_spending.source_row(fmt_date) if trip_spending.available() else ""}
      <dt>Latest month</dt><dd>{month_name(p)}{tp.est(cur)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Monthly values are those published by Eurostat;
    yearly and 12-month totals, shares, changes and rankings are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {m['dataset']}", "url": tp.BROWSER.format(m["dataset"]),
                          "retrieved": meta["retrieved"]}}
    return page(f"Tourism in Bulgaria: {big(cur['value'])} nights in {month_name(p)}", lead, PATH, body), summary
