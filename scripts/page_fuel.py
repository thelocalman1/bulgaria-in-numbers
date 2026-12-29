"""The fuel prices page (/fuel-prices/). build_site passes in its shared page() wrapper."""
from __future__ import annotations

import nav
import viz

import csv
import html
import json
from datetime import date, timedelta

from common import ROOT, month_name, month_short
from chart import line_chart
import embed
import page_nsi
from eurostat import COUNTRY, EU_MEMBERS
import text_fuel as tf
import topic_page as tp
from page_house_prices import signed

DATA_DIR = ROOT / "data" / "fuel"
HICP_DIR = ROOT / "data" / "fuel-hicp"
PATH = "/fuel-prices/"
CHART_YEARS = 5
TABLE_WEEKS = 12
WORDS = dict(enumerate("two three four five six seven eight nine".split(), 2))
NEIGHBORS = [("Greece", "EL"), ("Romania", "RO")]


def _rows(path):
    with path.open(newline="") as f:
        out = []
        for r in csv.DictReader(f):
            r["value"] = float(r["value"])
            out.append(r)
        return out


# Weeks for which the bulletin repeats the Bulgarian prices of an earlier week: {week: the earlier week}.
# They are shown as published. The note under the chart goes away if the Commission corrects them.
REPEATS = {"2026-11-30": "2026-09-07"}


def repeat_note(by: dict, start: str) -> str:
    out = []
    for week, source in REPEATS.items():
        at = lambda w: {k: r["value"] for k in tf.NAMES for r in by.get(("BG", k), []) if r["period"] == w}  # noqa: E731
        if week >= start and len(at(week)) == 3 and at(week) == at(source):
            out.append(f"The bulletin's Bulgarian prices for {tf.day(week)} are exactly the same as those for {tf.day(source)}, "
                       f"for petrol, diesel and LPG alike, so the jump that week is probably an error in the source.")
    return " ".join(out)


def load():
    weekly = _rows(DATA_DIR / "fuel_prices_weekly.csv")
    snap = _rows(DATA_DIR / "fuel_prices_latest_eu.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in weekly:
        by.setdefault((r["geo"], r["product"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, snap, meta


def hicp_available() -> bool:
    return (HICP_DIR / "meta.json").exists()


def load_hicp():
    return tp.read(HICP_DIR)


def _moved(v: float) -> str:
    v = round(v, 1)
    return f"rose {v:.1f}%" if v > 0 else f"fell {-v:.1f}%" if v < 0 else "did not change"


def hicp_sentences(by: dict) -> tuple[str, list[str]]:
    """How much fuel prices changed in a year, and Bulgaria's place among the EU countries."""
    cur = by[("fuels", "BG")][-1]
    p, v = cur["period"], round(cur["value"], 1)
    lead = "Fuel for cars in Bulgaria "
    lead += (f"cost {abs(v):.1f}% {'more' if v > 0 else 'less'} in {month_name(p)} than a year earlier"
             if v else f"cost the same in {month_name(p)} as a year earlier")
    place = tp.rank_phrase(by, "fuels", p, "highest") if v > 0 else tp.rank_phrase(by, "fuels", p, "lowest") if v < 0 else ""
    if place:
        place = place.replace("highest", "largest", 1).replace("lowest", "largest", 1)
        lead += f", {place.replace('largest of', f'largest {'rise' if v > 0 else 'fall'} of', 1)}"
    lead += "."
    rest = []
    eu = tp.at(by.get(("fuels", tp.EU), []), p)
    if eu:
        rest.append(f"Across the EU, fuel prices {_moved(eu['value'])} over the same year.")
    d, q = (tp.at(by.get((k, "BG"), []), p) for k in ("diesel", "petrol"))
    if d and q:
        s = f"In Bulgaria, diesel {_moved(d['value'])} and petrol {_moved(q['value'])}"
        if d["value"] > 0 < q["value"] and all(
                r[0][0] == "BG" and len(r) > 5 and r[1][1] < r[0][1]
                for r in (tp.ranked(by, k, p, high_first=True) for k in ("diesel", "petrol"))):
            s += ", both the largest rises in the EU"
        rest.append(s + ".")
    return lead, rest


def hicp_section(rank_p: list[dict], week: str, fmt_date) -> str:
    """The yearly change in fuel prices across the EU, from Eurostat's consumer price index."""
    if not hicp_available():
        return ""
    by, meta = load_hicp()
    e = html.escape
    p = by[("fuels", "BG")][-1]["period"]
    lead, rest = hicp_sentences(by)
    bg_pos = next((i for i, r in enumerate(rank_p) if r["geo"] == "BG"), None)
    level = ""
    if bg_pos is not None:
        n = sum(1 for r in rank_p if r["value"] < rank_p[bg_pos]["value"])
        cheaper = ("no EU country with data had cheaper petrol" if n == 0 else
                   "one EU country had cheaper petrol" if n == 1 else
                   f"{WORDS.get(n, n)} EU countries had cheaper petrol")
        level = (f"This compares how fast prices changed. In euros per liter, {cheaper} than Bulgaria "
                 f"in the week of {tf.day(week)}.")
    src = f"Eurostat, dataset prc_hicp_minr, retrieved {fmt_date(meta['retrieved'])}"
    start = by[("fuels", "BG")][0]["period"]
    title = f"Car fuel prices, change from a year earlier, Bulgaria and EU, {month_short(start)} to {month_short(p)}"
    return f"""
  <section class="block">
    <h2>How much fuel prices changed in a year, Bulgaria and the EU</h2>
    <p>{e(" ".join([lead] + rest))}</p>
    {f"<p>{e(level)}</p>" if level else ""}
    {embed.block("fuel-price-change", PATH, title, tp.legend(hint="Petrol, diesel and other car fuels, change from the same month a year earlier."),
                 tp.bg_eu_chart(by, "fuels", title, signed, tick_fmt=lambda v: f"{v:g}%", every=2, hover_label=month_name),
                 src, tp.BROWSER.format("prc_hicp_minr"))}
  </section>
{tp.ranking_block(by, "fuels", p, f"Fuel price changes across the EU in {month_name(p)}", "Countries are listed from the largest rise down.", signed, f"Car fuel prices, change from {month_name(str(int(p[:4]) - 1) + p[4:])} to {month_name(p)}.",
                  slug="fuel-price-change-eu", path=PATH, title=f"Change in car fuel prices across the EU in a year, {month_name(p)}", source=src, when=month_name(p),
                  both_ways=any(r["value"] < 0 for g in EU_MEMBERS for r in by.get(("fuels", g), []) if r["period"] == p))}
    <p class="download"><a href="/data/fuel-price-changes-eu.csv" download>Download the yearly changes as CSV</a> (all EU countries, with petrol and diesel separately)</p>
"""


def hicp_source(fmt_date) -> str:
    if not hicp_available():
        return ""
    _by, meta = load_hicp()
    return tp.source_rows(meta, fmt_date, {"fuels": "Yearly change, all car fuels", "diesel": "Yearly change, diesel",
                                           "petrol": "Yearly change, petrol"})


def ranking(snap: list[dict], product: str) -> list[dict]:
    """EU countries with a price in the latest bulletin, cheapest first."""
    rows = [r for r in snap if r["product"] == product and r["geo"] in EU_MEMBERS]
    return sorted(rows, key=lambda r: (r["value"], COUNTRY[r["geo"]]))


def week_label(p: str) -> str:
    return tf.day_short(p)


def first_week_of_year(periods: list[str], every: int = 1):
    """Label the first bulletin of each January (not a stray December week at the left edge)."""
    keep = {p for p in periods if p[5:7] == "01" and int(p[8:10]) <= 7 and int(p[:4]) % every == 0}
    return lambda p: p[:4] if p in keep else None


def build(page, fmt_date) -> tuple[str, dict]:
    by, snap, meta = load()
    bg_p, bg_d, bg_l = by[("BG", "petrol")], by.get(("BG", "diesel"), []), by.get(("BG", "lpg"), [])
    eu_p, eu_d = by.get(("EU27_2020", "petrol"), []), by.get(("EU27_2020", "diesel"), [])
    cur = bg_p[-1]
    p = cur["period"]
    at = lambda s: next((r for r in reversed(s) if r["period"] == p), None)  # noqa: E731
    snap_at = lambda g, prod: next((r for r in snap if r["geo"] == g and r["product"] == prod), None)  # noqa: E731

    rank_p, rank_d = ranking(snap, "petrol"), ranking(snap, "diesel")
    pos_p = next((i for i, r in enumerate(rank_p) if r["geo"] == "BG"), None)
    pos_d = next((i for i, r in enumerate(rank_d) if r["geo"] == "BG"), None)

    lead = tf.headline_sentence(cur, at(bg_d))
    paras = [
        lead + " " + tf.tank_sentence(cur),
        tf.change_sentence(bg_p, "petrol"),
        " ".join(x for x in [
            tf.eu_sentence(cur, at(eu_p), pos_p or 0, len(rank_p) if pos_p is not None else 0, "petrol"),
            tf.eu_sentence(at(bg_d), at(eu_d), pos_d or 0, len(rank_d) if pos_d is not None else 0, "diesel")
            if at(bg_d) else "",
            tf.neighbors_sentence(cur, [(n, at(by.get((g, "petrol"), []))) for n, g in NEIGHBORS], "petrol"),
        ] if x),
        tf.tax_sentence(snap_at("BG", "petrol"), snap_at("EU27_2020", "petrol")),
    ]
    paras = [x.strip() for x in paras if x and x.strip()]
    e = html.escape

    start = (date.fromisoformat(p) - timedelta(days=365 * CHART_YEARS + 1)).isoformat()
    rep = repeat_note(by, start)
    pts_bg = [r for r in bg_p if r["period"] >= start]
    pts_eu = [r for r in eu_p if r["period"] >= start]
    for s in (pts_bg, pts_eu):
        for r in s:
            r.setdefault("status", "")
    series = [{"name": "Bulgaria", "key": "bg", "points": pts_bg},
              {"name": "EU average", "key": "ea", "points": pts_eu}]
    title = (f"Price of a liter of Euro-super 95 petrol, Bulgaria and EU average, "
             f"week of {tf.day(pts_bg[0]['period'])} to week of {tf.day(p)}")
    periods = sorted({r["period"] for s in series for r in s["points"]})
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"€{t:.2f}", value_fmt=tf.eur, hover_label=week_label,
                floor_zero=False)
    chart = (line_chart(series, title, 720, 360, "wide", x_label=first_week_of_year(periods), **opts)
             + line_chart(series, title, 360, 300, "narrow", x_label=first_week_of_year(periods, 2), **opts))

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    odd = {prod: tf.odd_weeks(by.get(("BG", prod), []), prod) for prod in ("petrol", "diesel", "lpg")}

    def cell(geo, prod, period):
        r = idx.get((geo, prod), {}).get(period)
        if not r:
            return '<td class="na">n/a</td>'
        mark = "<sup>*</sup>" if geo == "BG" and period in odd.get(prod, ()) else ""
        return f"<td>{tf.eur(r['value'])}{mark}</td>"

    def row_label(q):
        # Short dates keep the table narrow on phones; the year shows only when it differs.
        return tf.day_short(q) if q[:4] != p[:4] else tf.day_short(q).rsplit(",", 1)[0]

    shown = {r["period"] for r in bg_p[-TABLE_WEEKS:]}
    odd_note = (" * This figure differs from both the week before and the week after by more "
                "than 5% (10% for LPG). It is shown as the Commission published it."
                if any(shown & w for w in odd.values()) else "")
    trows = "\n".join(
        f'<tr><th scope="row">{row_label(r["period"])}</th>{cell("BG", "petrol", r["period"])}'
        f'{cell("BG", "diesel", r["period"])}{cell("BG", "lpg", r["period"])}</tr>'
        for r in reversed(bg_p[-TABLE_WEEKS:]))

    # Bulgaria next to its EU neighbors and the two averages, latest bulletin.
    comp_geos = [("Bulgaria", "BG"), *NEIGHBORS, ("EU average", "EU27_2020"), ("Euro area average", "EA")]

    def snap_cell(g, prod):
        r = snap_at(g, prod)
        return f"<td>{tf.eur(r['value'])}</td>" if r else '<td class="na">n/a</td>'

    comp_rows = "\n".join(
        f'<tr{" class=\"me\"" if g == "BG" else ""}><th scope="row">{n}</th>{snap_cell(g, "petrol")}'
        f'{snap_cell(g, "diesel")}{snap_cell(g, "lpg")}</tr>' for n, g in comp_geos)

    top = max(r["value"] for r in rank_p)
    bars = "\n".join(
        f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
        f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
        f'<span class="v">{tf.eur(r["value"])}</span></li>' for r in rank_p)
    missing = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in rank_p}]
    missing_note = (" No petrol price for that week from " + ", ".join(missing) + "."
                    if missing else "")

    _chips = []
    if len(bg_p) > 1:
        _d = cur["value"] - bg_p[-2]["value"]
        _chips.append(viz.chip(_d, f"{viz.signed_eur(_d)} on the week before", 2))
    if at(eu_p):
        _d = cur["value"] - at(eu_p)["value"]
        _chips.append(viz.chip(_d, f"{viz.signed_eur(_d)} vs EU average", 2))
    _trend = viz.trend(_chips, [r["value"] for r in bg_p[-52:]],
                       caption=f"Last 52 weeks, from the week of {tf.day(bg_p[-52:][0]['period'])}")
    body = f"""
<article class="indicator">
  {nav.kicker("fuel")}
  <h1>Fuel prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("fuel-prices-headline", PATH, "Petrol price in Bulgaria", f"""
      <span class="num">{tf.eur(cur['value'])}</span>
      <span class="num-label">Average price of a liter of Euro-super 95 petrol, week of {tf.day(p)}</span>
      {_trend}""",
                    like="petrol-prices")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>Five years of petrol prices against the EU average</h2>
    {embed.block("petrol-prices", "/fuel-prices/", title,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU average """ + viz.GAP_KEYS + f"""<span class="hint">Euro-super 95, euros per liter including taxes, weekly.</span>""",
                 chart, f"European Commission, Weekly Oil Bulletin, retrieved {fmt_date(meta['retrieved'])}",
                 meta["page_url"])}
    {f'<p class="note">{e(rep)}</p>' if rep else ""}
  </section>

  <section class="block">
    <h2>Bulgaria, its neighbors and the EU in the week of {tf.day(p)}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col"></th><th scope="col">Petrol</th><th scope="col">Diesel</th><th scope="col">LPG</th></tr></thead>
      <tbody>
{comp_rows}
      </tbody>
    </table>
    </div>
    <p class="note">Euros per liter including taxes. The EU and euro area figures are weighted
    averages calculated by the European Commission.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Where the price at the pump comes from</h2>
      <p>The pump price starts with the cost of crude oil and refining, which follows world
      markets and the dollar exchange rate. Fuel companies add their costs for transport,
      storage and retail, and the state adds an excise duty on every liter and VAT on top of the
      whole amount. Because the excise duty is a fixed sum per liter, week-to-week changes in the
      pump price mostly reflect oil markets and company margins.</p>
    </div>
    <div>
      <h2>What the weekly average covers</h2>
      <p>Each EU government reports to the European Commission the prices most often charged for
      each fuel in its country, as a weighted average, and the Commission publishes the figures as
      the Weekly Oil Bulletin. Prices at a single station can be higher or lower, and premium grades such as
      100-octane petrol are not included. The Commission warns that comparisons between countries
      have limits, because fuel quality, the way fuel is sold and the structure of the market
      differ.</p>
    </div>
  </section>

  <section class="block">
    <h2>Bulgarian prices week by week for the last three months</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Week of</th><th scope="col">Petrol</th><th scope="col">Diesel</th><th scope="col">LPG</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Bulgaria, euros per liter including taxes. Weeks are in {p[:4]} unless another year is shown.{odd_note}</p>
    <p class="download"><a href="/data/fuel-prices-weekly.csv" download>Download the weekly series as CSV</a> (from {tf.day(bg_p[0]['period'])}, Bulgaria, Greece, Romania, EU and euro area)
    and <a href="/data/fuel-prices-eu-latest.csv" download>the latest week for every EU country</a>, with prices before tax.</p>
  </section>

  <section class="block">
    <h2>Petrol prices across the EU in the week of {tf.day(p)}</h2>
    <p>Countries are listed from the cheapest petrol to the most expensive.</p>
    {embed.visual("petrol-eu", PATH, f"Petrol prices across the EU, week of {tf.day(p)}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Euro-super 95, euros per liter including taxes.",
                  like="petrol-prices")}
    <p class="note">Euro-super 95, euros per liter including taxes.{missing_note}</p>
  </section>

{hicp_section(rank_p, p, fmt_date)}{page_nsi.fuel_section(fmt_date)}  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>European Commission, Directorate-General for Energy, from prices reported by each EU member state</dd>
      <dt>Dataset</dt><dd><a href="{e(meta['page_url'])}">Weekly Oil Bulletin</a>, <a href="{e(meta['file_url'])}">price history workbook</a>, sheets "Prices with taxes" and "Prices wo taxes"</dd>
      <dt>Series</dt><dd>Euro-super 95 petrol, automotive diesel and LPG motor fuel, consumer prices with and without duties and taxes. The bulletin gives euros per 1,000 liters; this page divides by 1,000 and rounds to the cent. Prices before 2026 were reported in leva and converted to euros by the Commission.</dd>
      <dt>Latest period</dt><dd>Bulletin dated {tf.day(p)}</dd>
      {hicp_source(fmt_date)}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. The {tf.TANK_LITERS}-liter tank is an example size
    chosen by us, not part of the source. Shares of tax are worked out from the prices with and
    without taxes in the same bulletin.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by the European Commission, which allows reproduction
    provided the source is acknowledged.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": p, "lead": lead, "paras": paras,
               "source": {"label": f"{meta['institution']}, Weekly Oil Bulletin",
                          "url": meta["page_url"], "retrieved": meta["retrieved"]}}
    page_title = f"Fuel prices in Bulgaria: petrol at {tf.eur(cur['value'])} a liter, week of {tf.day(p)}"
    return page(page_title, lead, PATH, body), summary
