"""The part of the inflation page on core inflation, prices without energy and food (data/core-inflation/,
Eurostat). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "core-inflation"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return viz.signed(v).lstrip("+") + "%"


def sentence(by: dict, total: list[dict]) -> str:
    """total: the inflation rate for all goods and services in Bulgaria."""
    s = by[("core", "BG")]
    p, v = s[-1]["period"], s[-1]["value"]
    ea, t = tp.at(by.get(("core", "EA"), []), p), tp.at(total, p)
    ya = tp.at(s, f"{int(p[:4]) - 1}{p[4:]}")
    out = f"Without energy, food, alcohol and tobacco, prices in Bulgaria were {pct(abs(v))} {'higher' if v >= 0 else 'lower'} in {month_name(p)} than a year earlier"
    out += f". Inflation for all goods and services was {pct(t['value'])}." if t else "."
    if ea:
        out += f" In the euro area, core inflation was {pct(ea['value'])}."
    ph = tp.rank_phrase(by, "core", p, "highest")
    if ph:
        out += f" Bulgaria's rate was {ph}."
    if ya and round(ya["value"], 1) != round(v, 1):
        out += f" A year earlier, in {month_name(ya['period'])}, Bulgaria's rate was {pct(ya['value'])}."
    return out


def section(path: str, fmt_date, total: list[dict]) -> str:
    by, meta = load()
    s = by[("core", "BG")]
    p, start = s[-1]["period"], f"{int(s[-1]['period'][:4]) - 5}{s[-1]['period'][4:]}"
    title = f"Core inflation, Bulgaria and euro area, {month_name(start)} to {month_name(p)}"
    series = [{"name": n, "key": k, "points": [r for r in by[("core", g)] if start <= r["period"] <= p]}
              for n, k, g in (("Bulgaria", "bg", "BG"), ("Euro area", "ea", "EA"))]
    o = dict(gap=("bg", "ea"), tick_fmt=lambda v: f"{v:g}%", value_fmt=pct, hover_label=month_short)
    chart = line_chart(series, title, 720, 340, "wide", **o) + line_chart(series, title, 360, 280, "narrow", **o)
    src = f"Eurostat, dataset prc_hicp_minr, retrieved {fmt_date(meta['retrieved'])}"
    return f"""
  <section class="block" id="core">
    <h2>Core inflation, without energy and food</h2>
    <p>{html.escape(sentence(by, total))}</p>
    {embed.block("core-inflation", path, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area ' + viz.GAP_KEYS
                 + '<span class="hint">Change on the same month a year earlier.</span>',
                 chart, src, tp.BROWSER.format("prc_hicp_minr"))}
    <p class="note">Energy and food prices jump with the weather and world markets. Leaving them out shows how fast most other prices,
    such as rents, repairs, clothes and restaurant meals, are rising.</p>
    <p class="download"><a href="/data/core-inflation.csv" download>Download core inflation as CSV</a> (from {month_name(s[0]['period'])}, all EU countries)</p>
  </section>"""


def source_row(fmt_date) -> str:
    return tp.source_rows(load()[1], fmt_date, {"core": "Core inflation"})
