"""The economic forecasts page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/forecasts/."""
from __future__ import annotations

import csv
import html
import json
from datetime import date

import embed
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT, month_name
from eurostat import EU_MEMBERS

DATA_DIR = ROOT / "data" / "forecasts"
PATH = "/economic-forecasts/"
SOURCES = {"ec": "European Commission", "bnb": "Bulgarian National Bank", "imf": "IMF", "wb": "World Bank"}
INDICATORS = {
    "gdp_growth": "Economic growth (real GDP)",
    "inflation": "Inflation, yearly average",
    "inflation_end": "Inflation at the end of the year",
    "unemployment": "Unemployment rate",
    "balance": "Government budget balance, % of GDP",
    "debt": "Government debt, % of GDP",
    "current_account": "Current account balance, % of GDP",
}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by: dict[tuple, dict] = {}
    with (DATA_DIR / "forecasts.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            by.setdefault((r["source"], r["geo"], r["indicator"]), {})[r["period"]] = {
                **r, "value": float(r["value"])}
    return by, meta


def signed(v: float) -> str:
    return viz.signed(v) + "%"


def pct(v: float) -> str:
    return f"{v:.1f}%"


def show(ind: str, v: float) -> str:
    return signed(v) if ind in ("gdp_growth", "balance", "current_account") else pct(v)


def vintage(meta: dict, src: str) -> str:
    s = meta["sources"].get(src, {})
    d = {"ec": s.get("files_dated"), "bnb": s.get("edition"), "imf": s.get("publication_date"), "wb": s.get("last_updated")}[src] or ""
    return month_name(d[:7]) if d else "[NEEDS SOURCE]"


def headline_year(by: dict, today: date | None = None) -> str:
    """The year readers look ahead to: this year until the end of September, then next year, which the
    Commission's autumn forecast covers in November. If the Commission has no figure for it, its last year."""
    years = sorted(by.get(("ec", "BG", "gdp_growth"), {}))
    d = today or date.today()
    want = str(d.year + (d.month >= 10))
    return want if want in years else years[-1]


def sentences(by: dict, meta: dict, y: str) -> tuple[str, list[str]]:
    ec = by[("ec", "BG", "gdp_growth")][y]["value"]
    lead = (f"The European Commission expects Bulgaria's economy to grow {abs(ec):.1f}% in {y} after "
            f"inflation, in the forecast it added to its AMECO database in {vintage(meta, 'ec')}."
            if ec >= 0 else
            f"The European Commission expects Bulgaria's economy to shrink {abs(ec):.1f}% in {y}, in the "
            f"forecast it added to its AMECO database in {vintage(meta, 'ec')}.")
    rest = []
    others = []
    for src in ("bnb", "imf", "wb"):
        r = by.get((src, "BG", "gdp_growth"), {}).get(y)
        if r:
            others.append(f"the {SOURCES[src]} expects {abs(r['value']):.1f}% in its forecast of "
                          f"{vintage(meta, src)}")
    if others:
        listed = ", ".join(others[:-1]) + " and " + others[-1] if len(others) > 1 else others[0]
        rest.append(f"For the same year, {listed}.")
    eu = by.get(("ec", "EU", "gdp_growth"), {}).get(y)
    if eu:
        rest.append(f"For the EU as a whole the Commission expects growth of {eu['value']:.1f}%."
                    if eu["value"] >= 0 else f"For the EU as a whole it expects a fall of {abs(eu['value']):.1f}%.")
    inf = by.get(("ec", "BG", "inflation"), {}).get(y)
    if inf:
        bnb = by.get(("bnb", "BG", "inflation"), {}).get(y)
        rest.append(f"It sees inflation in Bulgaria averaging {pct(inf['value'])} in {y}"
                    + (f", while the Bulgarian National Bank expects {pct(bnb['value'])}." if bnb else "."))
    return lead, rest


def inflation_block(by: dict, meta: dict, y: str, fmt_date) -> str:
    """Forecast inflation in every EU country, from the Commission."""
    vals = {g: r[y]["value"] for g in EU_MEMBERS if y in (r := by.get(("ec", g, "inflation"), {}))}
    if len(vals) < 20 or "BG" not in vals:
        return ""
    r = ranks.order(vals, high_first=True)
    pos = next(i for i, (g, _v) in enumerate(r) if g == "BG")
    low = ranks.order(vals)
    ph = ranks.phrase(r, "highest") if pos < len(r) / 2 else ranks.phrase(low, "lowest")
    s = f"The Commission expects prices in Bulgaria to rise {pct(vals['BG'])} on average in {y}, {ph}."
    eu = by.get(("ec", "EU", "inflation"), {}).get(y)
    if eu:
        s += f" For the EU as a whole it expects {pct(eu['value'])}."
    title = f"Inflation forecast for {y} across the EU, European Commission"
    return f"""
  <section class="block" id="inflation-forecast">
    <h2>Inflation expected in {y} across the EU</h2>
    <p>{html.escape(s)}</p>
    {embed.visual("inflation-forecast-eu", PATH, title, f"""<ol class="ranking">
{ranks.bars(r, pct)}
    </ol>""", legend=f"Average rise in consumer prices (HICP) in {y}, forecast.",
                  source=f"European Commission, AMECO, updated {fmt_date(meta['sources']['ec'].get('files_dated', ''))}",
                  source_url=meta["sources"]["ec"]["page"])}
    <p class="note">Average rise in consumer prices (HICP) in {y}, European Commission forecast of {vintage(meta, 'ec')}.{ranks.missing(r, y)}</p>
  </section>"""


def build(page, fmt_date, today: date | None = None) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    y = headline_year(by, today)
    lead, rest = sentences(by, meta, y)
    ec_bg = by[("ec", "BG", "gdp_growth")]
    first = meta["sources"]["ec"].get("first_forecast_year", "")
    years = sorted(ec_bg)
    ec_eu = by.get(("ec", "EU", "gdp_growth"), {})
    pts = lambda d: [{"period": k, "value": d[k]["value"], "status": ""} for k in sorted(d)]  # noqa: E731
    series = [{"name": "Bulgaria", "key": "bg", "points": pts(ec_bg)},
              {"name": "EU", "key": "ea", "points": [p for p in pts(ec_eu) if p["period"] >= years[0]]}]
    title = (f"Real GDP growth, Bulgaria and EU, {years[0]} to {years[-1]}, "
             f"European Commission figures with forecasts from {first}")
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}%", value_fmt=signed, hover_label=str,
                x_label=lambda p: p if int(p) % 2 == 0 else "", floor_zero=False)
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 4 == 0 else ""}))

    show_years = [str(int(first) + i) for i in range(3)] if first else years[-3:]
    head = "".join(f'<th scope="col">{yy}</th>' for yy in show_years)
    body_rows = []
    for ind, name in INDICATORS.items():
        srcs = [s for s in SOURCES if by.get((s, "BG", ind))]
        if not srcs:
            continue
        # One <tbody> per indicator: its name on a line of its own, the institutions under it.
        rows = [f'<tr class="group"><th scope="rowgroup" colspan="{len(show_years) + 1}">{e(name)}</th></tr>']
        for src in srcs:
            d = by[(src, "BG", ind)]
            cells = "".join(f'<td>{show(ind, d[yy]["value"]) if yy in d else "n/a"}</td>' for yy in show_years)
            rows.append(f'<tr><th scope="row">{SOURCES[src]}</th>{cells}</tr>')
        body_rows.append(f'<tbody>{"".join(rows)}</tbody>')
    actual = ""
    last_actual = str(int(first) - 1) if first else ""
    ga = ec_bg.get(last_actual)
    if ga:
        actual = (f" For comparison, the Commission puts growth in {last_actual}, the last year with "
                  f"published figures, at {signed(ga['value'])}.")
    src_dl = "".join(
        f'<dt>{SOURCES[s]}</dt><dd><a href="{e(meta["sources"][s]["page"])}">{e(t)}</a>, '
        f'{e(v)}. <a href="{e(meta["sources"][s]["query_url"])}">Data file</a></dd>'
        for s, t, v in (
            ("ec", "AMECO database", f"updated {fmt_date(meta['sources']['ec'].get('files_dated', ''))}; "
                                      "growth and inflation are our calculation from AMECO's GDP volume and HICP index"),
            *([("bnb", "Macroeconomic Forecast",
               f"edition of {vintage(meta, 'bnb')}" + (f", prepared as of {fmt_date(meta['sources']['bnb']['prepared'])}"
                                                      if meta["sources"]["bnb"].get("prepared") else "")
               + "; read from the table of main indicators in the Bulgarian PDF")] if "bnb" in meta["sources"] else []),
            ("imf", "World Economic Outlook", f"published {fmt_date(meta['sources']['imf'].get('publication_date', ''))}; "
                                               "years after the IMF's latest actual data are projections"),
            ("wb", "Global Economic Prospects", f"updated {fmt_date(meta['sources']['wb'].get('last_updated', ''))}; "
                                                 "real GDP growth only"))
        if s in meta["sources"])
    has_bnb = "bnb" in meta["sources"]
    bnb_note = f"Bulgarian National Bank: {vintage(meta, 'bnb')}. " if has_bnb else ""
    hicp_who = "Commission and the Bulgarian National Bank use" if has_bnb else "Commission uses"
    body = f"""
<article class="indicator">
  {nav.kicker("forecasts")}
  <h1>Economic forecasts for Bulgaria</h1>
  <section class="hero">
    {embed.headline("economic-forecasts-headline", PATH, "Economic forecast for Bulgaria", f"""
      <span class="num">{signed(ec_bg[y]['value'])}</span>
      <span class="num-label">European Commission forecast for Bulgaria's economic growth in {y}</span>""",
                    like="economic-forecasts")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Growth since {years[0]} and the Commission's forecast</h2>
    {embed.block("economic-forecasts", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 f'<span class="hint">Real GDP growth. From {first} on, the figures are forecasts.</span>',
                 chart, f"European Commission, AMECO, updated {fmt_date(meta['sources']['ec'].get('files_dated', ''))}",
                 meta["sources"]["ec"]["page"])}
    <p class="note">{e(f"Years from {first} on are forecasts.{actual}")}</p>
  </section>

{inflation_block(by, meta, y, fmt_date)}

  <section class="block">
    <h2>The forecasts side by side</h2>
    <p>Each institution publishes its own forecast at a different time of year, so a newer
    forecast may include news that an older one could not.</p>
    <div class="table-wrap"><table class="grouped">
      <thead><tr><th scope="col">Forecasts for Bulgaria by</th>{head}</tr></thead>
      {"".join(body_rows)}
    </table></div>
    <p class="note">European Commission: {vintage(meta, 'ec')}. {bnb_note}IMF: {vintage(meta, 'imf')}. World Bank: {vintage(meta, 'wb')}. IMF inflation is the average rise in consumer prices; the {hicp_who} the harmonized index (HICP).</p>
    <p class="download"><a href="/data/economic-forecasts.csv" download>Download all forecasts as CSV</a></p>
  </section>

  <section class="block two">
    <div>
      <h2>What a forecast is</h2>
      <p>A forecast is the institution's best estimate of where the economy is heading, based
      on the data available when it was made and on assumptions about oil prices, interest
      rates and the world economy. Forecasts are revised with every new edition, and the
      figures for past years are revised too when statistics offices publish new data.</p>
    </div>
    <div>
      <h2>When they come out</h2>
      <p>The European Commission publishes its full forecast in spring and autumn. The IMF
      publishes the World Economic Outlook in April and October, and the World Bank its
      Global Economic Prospects in January and June. The Bulgarian National Bank
      publishes four forecasts a year. This page reads each one automatically
      when it is updated.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      {src_dl}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. The figures are the institutions' own; growth
    and inflation from the Commission are worked out by us from AMECO's volume and price index
    series and rounded to one decimal.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The forecasts are &copy; European Union
    (AMECO, reused under the Commission's
    <a href="https://commission.europa.eu/legal-notice_en">reuse policy</a>), &copy; IMF,
    &copy; World Bank (CC BY 4.0) and &copy; Bulgarian National Bank.</p>
  </section>
</article>
"""
    summary = {"value": ec_bg[y]["value"], "period": y, "status": "f", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": "European Commission, AMECO", "url": meta["sources"]["ec"]["page"],
                          "retrieved": meta["retrieved"]}}
    return page(f"Economic forecasts for Bulgaria: {signed(ec_bg[y]['value'])} growth in {y}", lead, PATH, body), summary
