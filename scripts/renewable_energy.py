"""Renewables as a share of all energy use: a section of the electricity prices page and a row in
All numbers. Data from fetch_renewable_energy.py. No figures are typed here."""
from __future__ import annotations

import html

import embed
import ranks
import topic_page as tp
from common import ROOT

DATA_DIR = ROOT / "data" / "renewable-energy"
DATASET = "nrg_ind_ren"
EU = tp.EU
PARTS = [("electricity", "Electricity"), ("heating", "Heating and cooling"), ("transport", "Transport"),
         ("overall", "All energy")]


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load() -> tuple[dict, dict]:
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def latest(by: dict) -> str:
    """The newest year with every part for Bulgaria and the EU."""
    return max(set.intersection(*({r["period"] for r in by.get((k, g), [])} for k, _n in PARTS for g in ("BG", EU))))


def sentences(by: dict) -> tuple[str, list[str]]:
    y = latest(by)
    val = lambda k, g="BG", p=y: (tp.at(by[(k, g)], p) or {}).get("value")  # noqa: E731
    lead = (f"Renewable sources covered {pct(val('overall'))} of all the energy used in Bulgaria in {y}, "
            f"compared with {pct(val('overall', EU))} in the EU.")
    rest = [f"The share was {pct(val('electricity'))} in electricity, {pct(val('heating'))} in heating and cooling, "
            f"and {pct(val('transport'))} in transport."]
    place = tp.place(by, "overall", y)
    if place:
        rest.append(f"Bulgaria's overall share was {place}.")
    ten = str(int(y) - 10)
    if val("overall", p=ten) is not None:
        rest.append(f"In {ten} it was {pct(val('overall', p=ten))} in Bulgaria and {pct(val('overall', EU, ten))} in the EU.")
    return lead, rest


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    y = latest(by)
    lead, rest = sentences(by)
    first = by[("overall", "BG")][0]["period"]
    upto = {k: [r for r in rows if r["period"] <= y] for k, rows in by.items()}
    title = f"Renewables as a share of all energy used, Bulgaria and the EU, {first} to {y}"
    src = f"Eurostat, dataset {DATASET}, retrieved {fmt_date(meta['retrieved'])}"
    chart = tp.bg_eu_chart(upto, "overall", title, pct, tick_fmt=lambda v: f"{v:g}%", every=5, floor_zero=True)
    rows = "\n".join(f'<tr><th scope="row">{n}</th><td>{pct(tp.at(by[(k, "BG")], y)["value"])}</td>'
                     f'<td>{pct(tp.at(by[(k, EU)], y)["value"])}</td></tr>' for k, n in PARTS)
    rank = tp.ranked(by, "overall", y, high_first=True)
    return f"""
  <section class="block" id="all-energy">
    <h2>Renewables in all energy, with heating and transport</h2>
    <p>{e(lead)} {e(" ".join(rest))}</p>
    {embed.block("renewable-energy", path, title,
                 tp.legend(hint="Share of gross final energy consumption, by year."), chart, src, tp.BROWSER.format(DATASET))}
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Renewable share, {y}</th><th scope="col">Bulgaria</th><th scope="col">EU</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">This is the measure the EU uses for its renewable energy target. It counts the energy a country uses
    and evens out wet, dry and windy years, so its electricity share differs from the quarterly one above.</p>
    <h3>Renewable energy across the EU</h3>
    {embed.visual("renewable-energy-eu", path, f"Renewables as a share of all energy used, EU countries, {y}",
                  f'<ol class="ranking">{chr(10)}{ranks.bars(rank, pct)}{chr(10)}</ol>',
                  legend="Share of gross final energy consumption.", like="renewable-energy")}
    <p class="note">{y}, from the highest share to the lowest. EU: {pct(tp.at(by[("overall", EU)], y)["value"])}.{ranks.missing(rank, y)}</p>
    <p class="download"><a href="/data/renewable-energy.csv" download>Download renewable energy shares as CSV</a></p>
  </section>"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    return tp.source_rows(meta, fmt_date, {"overall": "Renewables in all energy"})
