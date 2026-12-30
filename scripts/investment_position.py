"""The part of the external debt page on the net international investment position, from Eurostat
(data/investment-position/). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
from common import ROOT
from page_house_prices import q_long, q_short

DATA_DIR = ROOT / "data" / "investment-position"
KEY = "net_gdp"
PARTS = [("direct", "Direct investment", "Companies and property owned across the border"),
         ("portfolio", "Portfolio investment", "Shares and bonds"),
         ("other", "Other investment", "Loans and deposits"),
         ("derivatives", "Financial derivatives", "Contracts such as futures and swaps"),
         ("reserves", "Official reserves", "Gold and foreign currency of the central bank")]


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    by, meta = tp.read(DATA_DIR)
    # What the other parts leave of the net figure is the reserves.
    rows = []
    for r in by[("net", "BG")]:
        others = [tp.at(by.get((k, "BG"), []), r["period"]) for k in ("direct", "portfolio", "other", "derivatives")]
        if all(others):
            rows.append({"period": r["period"], "value": r["value"] - sum(o["value"] for o in others), "status": ""})
    by[("reserves", "BG")] = rows
    return by, meta


def bn(v: float) -> str:
    return f"{'\u2212' if v < 0 else '+'}€{abs(v) / 1000:,.1f} billion"


def pct(v: float) -> str:
    return f"{round(v, 1) + 0:.1f}%".replace("-", "\u2212")


def text(by: dict) -> str:
    s, net = by[(KEY, "BG")], by[("net", "BG")]
    p, v = s[-1]["period"], s[-1]["value"]
    m = tp.at(net, p)
    debt = v < 0
    out = f"At the end of {q_long(p)}, Bulgaria owed the rest of the world more than it owned abroad" if debt else \
          f"At the end of {q_long(p)}, Bulgaria owned more abroad than it owed the rest of the world"
    out += (f". The gap was €{abs(m['value']) / 1000:.1f} billion, or {abs(v):.1f}% of GDP." if m
            else f". The gap was {abs(v):.1f}% of GDP.")
    low = min(s, key=lambda r: r["value"])
    if low["period"] != p and low["value"] < v:
        out += f" It was widest in {q_long(low['period'])}, at {abs(low['value']):.1f}% of GDP."
    d = tp.at(by.get(("direct", "BG"), []), p)
    if d and m and d["value"] < m["value"] < 0:
        out += (f" The reason is direct investment: foreigners own far more companies and property in Bulgaria than "
                f"Bulgarians own abroad. In everything else, Bulgaria owns €{(m['value'] - d['value']) / 1000:.1f} billion more than it owes.")
    return out


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    s = by[(KEY, "BG")]
    p, first = s[-1]["period"], s[0]["period"]
    title = f"Bulgaria's net international investment position, {q_short(first)} to {q_short(p)}"
    src = f"Eurostat, dataset {meta['series'][KEY]['dataset']}, retrieved {fmt_date(meta['retrieved'])}"
    url = tp.BROWSER.format(meta["series"][KEY]["dataset"])
    chart = tp.bg_eu_chart({(KEY, "BG"): s}, KEY, title, pct, tick_fmt=lambda v: f"{v:g}".replace("-", "\u2212"),
                           every=2, hover_label=q_short, floor_zero=True)
    rows = "\n".join(f'<tr><th scope="row">{n}</th><td>{d}</td><td>{bn(r["value"])}</td></tr>'
                     for k, n, d in PARTS if (r := tp.at(by.get((k, "BG"), []), p)))
    return f"""
  <section class="block" id="investment-position">
    <h2>What Bulgaria owns and owes abroad</h2>
    <p>{e(text(by))}</p>
    {embed.block("investment-position", path, title, tp.legend(eu=False, hint="What residents own abroad minus what they owe abroad, % of GDP, end of quarter."),
                 chart, src, url)}
    <div class="table-wrap"><table class="text-2">
      <thead><tr><th scope="col">Kind of investment</th><th scope="col">What it covers</th><th scope="col">Owned minus owed, {q_short(p)}</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">The net international investment position counts everything residents own abroad, from company shares
    to bank deposits, and takes away everything foreigners own in the country. Unlike external debt, it includes foreign
    direct investment.</p>
  </section>
{tp.ranking_block(by, KEY, p, "Net position across the EU", "Countries are listed from those that own the most abroad, compared with what they owe, to those that owe the most.", pct, f"Net international investment position, % of GDP, end of {q_long(p)}.",
                  slug="investment-position-eu", path=path, title=f"Net international investment position across the EU, {q_short(p)}", source=src, when=q_short(p), both_ways=True)}"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    return tp.source_rows(meta, fmt_date, {KEY: "Net investment position, % of GDP", "net": "Net investment position, euros"})
