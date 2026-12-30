"""The part of the trade page on how much of Bulgaria's goods trade is with the EU (data/eu-trade/,
Eurostat). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
from common import ROOT

DATA_DIR = ROOT / "data" / "eu-trade"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def sentence(by: dict) -> str:
    x, m = by[("exports", "BG")], by[("imports", "BG")]
    p = x[-1]["period"]
    out = f"In {p}, {pct(x[-1]['value'])} of the goods that Bulgaria exported went to other EU countries"
    im = tp.at(m, p)
    out += f", and {pct(im['value'])} of its imported goods came from them." if im else "."
    j = tp.at(x, "2007")
    if j:
        out += f" In 2007, the year Bulgaria joined, the share of exports was {pct(j['value'])}."
    u = tp.at(by.get(("exports", tp.EU), []), p)
    if u:
        out += f" For all EU countries together, {pct(u['value'])} of exports went to another EU country in {p}."
    return out


def section(path: str, fmt_date) -> str:
    by, meta = load()
    x = by[("exports", "BG")]
    title = f"Share of goods exports that go to EU countries, Bulgaria and EU, {x[0]['period']} to {x[-1]['period']}"
    ds = meta["series"]["exports"]["dataset"]
    return f"""
  <section class="block" id="eu-share">
    <h2>How much of the trade is with the EU</h2>
    <p>{html.escape(sentence(by))}</p>
    {embed.block("exports-to-eu", path, title, tp.legend(hint="Share of all exported goods, %."),
                 tp.bg_eu_chart(by, "exports", title, pct, tick_fmt=lambda v: f"{v:g}%", every=4),
                 f"Eurostat, dataset {ds}, retrieved {fmt_date(meta['retrieved'])}", tp.BROWSER.format(ds))}
    <p class="note">The EU here means its 27 current members in every year. Eurostat's shares can differ from the BNB figures for
    trade partners on this page, which cover other months.</p>
    <p class="download"><a href="/data/trade-with-eu.csv" download>Download the shares as CSV</a> (all EU countries)</p>
  </section>"""


def source_row(fmt_date) -> str:
    return tp.source_rows(load()[1], fmt_date, {"exports": "Trade with the EU"})
