"""The part of the electricity page on how much energy Bulgaria produces, trades and uses each month,
from NSI (data/nsi-energy/). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "nsi-energy"
ROWS = [("power_gross", "Electricity generated", "GWh"), ("power_export", "Electricity exported", "GWh"),
        ("power_import", "Electricity imported", "GWh"), ("lignite_out", "Lignite coal mined", "thousand tonnes"),
        ("gas_import", "Natural gas imported", "million cubic meters"),
        ("gas_use", "Natural gas delivered to users", "million cubic meters"),
        ("petrol_use", "Petrol delivered to the market", "thousand tonnes"),
        ("diesel_use", "Diesel delivered to the market", "thousand tonnes")]


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def before(p: str) -> str:
    return f"{int(p[:4]) - 1}{p[4:]}"


def text(by: dict) -> str:
    g = by[("power_gross", "BG")]
    p, v = g[-1]["period"], g[-1]["value"]
    ya = tp.at(g, before(p))
    out = f"Bulgaria generated {v:,.0f} gigawatt-hours of electricity in {month_name(p)}"
    if ya:
        c = round(viz.pct_change(v, ya["value"]), 1)
        out += ", as much as a year earlier" if not c else f", {abs(c):.1f}% {'more' if c > 0 else 'less'} than a year earlier"
    x, m = tp.at(by.get(("power_export", "BG"), []), p), tp.at(by.get(("power_import", "BG"), []), p)
    if x and m:
        d = x["value"] - m["value"]
        out += (f". It exported {x['value']:,.0f} and imported {m['value']:,.0f}, so it was a net "
                f"{'exporter' if d > 0 else 'importer'} of {abs(d):,.0f} gigawatt-hours")
    return out + "."


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    g = by[("power_gross", "BG")]
    p, first = g[-1]["period"], g[0]["period"]
    title = f"Electricity exports and imports, Bulgaria, {month_name(first)} to {month_name(p)}"
    series = [{"name": "Exports", "key": "bg", "points": by[("power_export", "BG")]},
              {"name": "Imports", "key": "ea", "points": by[("power_import", "BG")]}]
    o = dict(tick_fmt=lambda v: f"{v:,.0f}", value_fmt=lambda v: f"{v:,.0f} GWh", hover_label=month_short,
             x_label=lambda q: q[:4] if q.endswith("-01") else "")
    chart = line_chart(series, title, 720, 320, "wide", **o) + line_chart(series, title, 360, 260, "narrow", **o)

    def row(k, n, unit):
        s = by.get((k, "BG"), [])
        r, y = tp.at(s, p), tp.at(s, before(p))
        if not r:
            return ""
        ch = f"{viz.signed(viz.pct_change(r['value'], y['value']))}%" if y and y["value"] else "n/a"
        return f'<tr><th scope="row">{n}</th><td>{r["value"]:,.0f} {unit}</td><td>{ch}</td></tr>'
    page_url = meta["files"]["Energy-1.4.Electricity_en.xlsx"]["page"]
    return f"""
  <section class="block" id="energy-output">
    <h2>Energy produced, traded and used</h2>
    <p>{e(text(by))}</p>
    {embed.block("electricity-trade", path, title,
                 '<span class="key s-bg"></span>Exports <span class="key s-ea"></span>Imports<span class="hint">Gigawatt-hours per month.</span>',
                 chart, f"NSI, production and deliveries of energy products, retrieved {fmt_date(meta['retrieved'])}", page_url)}
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Bulgaria</th><th scope="col">{month_name(p)}</th><th scope="col">Change on a year earlier</th></tr></thead>
      <tbody>
{"".join(row(*r) for r in ROWS)}
      </tbody>
    </table></div>
    <p class="note">One gigawatt-hour is a million kilowatt-hours. Petrol and diesel include the biofuel blended into them.</p>
    <p class="download"><a href="/data/energy-production.csv" download>Download energy production and deliveries as CSV</a></p>
  </section>"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    e = html.escape
    return ("<dt>Energy produced and used</dt><dd>National Statistical Institute (NSI), production and deliveries of energy "
            "products, monthly: " + ", ".join(f'<a href="{e(f["page"])}">{e(n)}</a>' for n, f in meta["files"].items())
            + f". Retrieved {fmt_date(meta['retrieved'])}.</dd>")
