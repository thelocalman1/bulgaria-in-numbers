"""The economic forecasts page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/forecasts/."""
from __future__ import annotations

import csv
import html
import json
from datetime import date

import embed
import nav
import viz
from chart import line_chart
from common import ROOT, month_name

DATA_DIR = ROOT / "data" / "forecasts"
PATH = "/economic-forecasts/"
SOURCES = {"ec": "European Commission", "imf": "IMF", "wb": "World Bank"}
INDICATORS = {
    "gdp_growth": "Economic growth (real GDP)",
    "inflation": "Inflation",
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
    d = {"ec": s.get("files_dated"), "imf": s.get("publication_date"), "wb": s.get("last_updated")}[src] or ""
    return month_name(d[:7]) if d else "[NEEDS SOURCE]"


def headline_year(by: dict, today: date | None = None) -> str:
    """Next calendar year, if the Commission forecasts it; otherwise its last year."""
    years = sorted(by.get(("ec", "BG", "gdp_growth"), {}))
    want = str((today or date.today()).year + 1)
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
    for src in ("imf", "wb"):
        r = by.get((src, "BG", "gdp_growth"), {}).get(y)
        if r:
            others.append(f"the {SOURCES[src]} expects {abs(r['value']):.1f}% in its forecast of "
                          f"{vintage(meta, src)}")
    if others:
        rest.append(("For the same year " + ", and ".join(others) + ".").replace("year the", "year, the", 1))
    eu = by.get(("ec", "EU", "gdp_growth"), {}).get(y)
    if eu:
        rest.append(f"For the EU as a whole the Commission expects growth of {eu['value']:.1f}%."
                    if eu["value"] >= 0 else f"For the EU as a whole it expects a fall of {abs(eu['value']):.1f}%.")
    inf = by.get(("ec", "BG", "inflation"), {}).get(y)
    if inf:
        rest.append(f"It sees inflation in Bulgaria at {pct(inf['value'])} in {y}.")
    return lead, rest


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
        srcs = [s for s in ("ec", "imf", "wb") if by.get((s, "BG", ind))]
        for i, src in enumerate(srcs):
            d = by[(src, "BG", ind)]
            cells = "".join(f'<td>{show(ind, d[yy]["value"]) if yy in d else "n/a"}</td>' for yy in show_years)
            first_cell = f'<th scope="rowgroup" rowspan="{len(srcs)}">{e(name)}</th>' if i == 0 else ""
            body_rows.append(f'<tr>{first_cell}<td>{SOURCES[src]}</td>{cells}</tr>')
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
            ("imf", "World Economic Outlook", f"published {fmt_date(meta['sources']['imf'].get('publication_date', ''))}; "
                                               "years after the IMF's latest actual data are projections"),
            ("wb", "Global Economic Prospects", f"updated {fmt_date(meta['sources']['wb'].get('last_updated', ''))}; "
                                                 "real GDP growth only"))
        if s in meta["sources"])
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

  <section class="block">
    <h2>Three forecasts side by side</h2>
    <p>Each institution publishes its own forecast at a different time of year, so a newer
    forecast may include news that an older one could not.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Bulgaria</th><th scope="col">Forecast by</th>{head}</tr></thead>
      <tbody>{"".join(body_rows)}</tbody>
    </table></div>
    <p class="note">European Commission: {vintage(meta, 'ec')}. IMF: {vintage(meta, 'imf')}. World Bank: {vintage(meta, 'wb')}. IMF inflation is the average rise in consumer prices; the Commission's is the harmonized index (HICP).</p>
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
      Global Economic Prospects in January and June. This page reads each one automatically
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
    <a href="https://commission.europa.eu/legal-notice_en">reuse policy</a>), &copy; IMF and
    &copy; World Bank (CC BY 4.0).</p>
  </section>
</article>
"""
    summary = {"value": ec_bg[y]["value"], "period": y, "status": "f", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": "European Commission, AMECO", "url": meta["sources"]["ec"]["page"],
                          "retrieved": meta["retrieved"]}}
    return page(f"Economic forecasts for Bulgaria: {signed(ec_bg[y]['value'])} growth in {y}", lead, PATH, body), summary
