"""Bulgaria's electricity by source: quarterly shares worked out from Eurostat's monthly file.

Shares divide by total net generation, the way Eurostat's quarterly news releases do (Bulgaria
40.4% and the EU 50.7% renewable in Q3 2026). Eurostat's own percentages in the dataset leave
pumped storage out of the total, which makes them a few tenths of a point higher.

Used by the electricity prices page, its social card, the All numbers list and the article on
renewables. No figures are typed here.
"""
from __future__ import annotations

import csv
import html
import json
from pathlib import Path

import embed
import ranks
import topic_page as tp
import viz
from common import ROOT
from page_house_prices import q_long, q_short

DATA_DIR = ROOT / "data" / "power-mix"
DATASET = "nrg_cb_pem"
BROWSER = tp.BROWSER.format(DATASET)
EU = "EU27_2020"
# Order in the table; "other" is what is left of the total.
PARTS = [("solar", "Solar"), ("wind", "Wind"), ("hydro", "Hydro"),
         ("biofuels", "Biomass, biogas and renewable waste"), ("nuclear", "Nuclear"),
         ("fossil", "Coal, gas and oil"), ("other", "Other, with pumped storage")]
GREEN = [k for k, _n in PARTS[:4]]
SHORT = {"biofuels": "Biomass", "fossil": "Coal, gas, oil", "other": "Other"}


def available(data_dir: Path = DATA_DIR) -> bool:
    return (data_dir / "meta.json").exists() and (data_dir / "power-mix.csv").exists()


def meta(data_dir: Path = DATA_DIR) -> dict:
    return json.loads((data_dir / "meta.json").read_text())


def quarters(rows: list[dict]) -> dict:
    """(series, geo, quarter) -> GWh, only for quarters with all three months."""
    got: dict = {}
    for r in rows:
        y, m = r["period"].split("-")
        got.setdefault((r["series"], r["geo"], f"{y}-Q{(int(m) + 2) // 3}"), []).append(float(r["value"]))
    return {k: sum(v) for k, v in got.items() if len(v) == 3}


def load(data_dir: Path = DATA_DIR) -> dict:
    with (data_dir / "power-mix.csv").open(newline="", encoding="utf-8") as f:
        return quarters(list(csv.DictReader(f)))


def latest(q: dict) -> str:
    """The newest quarter with a renewable share for Bulgaria and the EU."""
    have = [{p for (s, g, p) in q if s == k and g == geo} for k in ("total", "renewables") for geo in ("BG", EU)]
    return max(set.intersection(*have))


def year_before(p: str) -> str:
    return f"{int(p[:4]) - 1}{p[4:]}"


def share(q: dict, key: str, geo: str, p: str) -> float:
    return 100 * q[(key, geo, p)] / q[("total", geo, p)]


def shares(q: dict, key: str = "renewables") -> dict:
    """The rows topic_page's charts and rankings read, as a share of the total in percent."""
    out: dict = {}
    for (s, g, p) in sorted(q):
        if s == key and ("total", g, p) in q:
            out.setdefault((key, g), []).append({"period": p, "value": share(q, key, g, p), "status": ""})
    return out


def mix(q: dict, geo: str, p: str) -> dict[str, float] | None:
    """Every part's share of the total; None when a source is missing for that quarter."""
    keys = ("solar", "wind", "hydro_all", "pumped", "biofuels", "nuclear", "fossil")
    if any((k, geo, p) not in q for k in (*keys, "total")):
        return None
    s = {k: share(q, k, geo, p) for k in keys}
    s["hydro"] = s.pop("hydro_all") - s.pop("pumped")
    s["other"] = 100 - sum(s.values())
    return s


def pct(v: float) -> str:
    return f"{v:.1f}%"


def sentences(q: dict) -> tuple[str, list[str]]:
    p = latest(q)
    ya = year_before(p)
    by = shares(q)
    v, eu = share(q, "renewables", "BG", p), share(q, "renewables", EU, p)
    lead = (f"Renewable sources made {pct(v)} of the electricity generated in Bulgaria in {q_long(p)}, "
            f"compared with {pct(eu)} in the EU.")
    rest = []
    if ("renewables", "BG", ya) in q:
        rest.append(f"A year earlier Bulgaria's share was {pct(share(q, 'renewables', 'BG', ya))}.")
    place = tp.place(by, "renewables", p)
    if place:
        rest.append(f"Bulgaria's share was {place}.")
    m = mix(q, "BG", p)
    if m:
        green = sorted(((k, n) for k, n in PARTS if k in GREEN), key=lambda t: -m[t[0]])
        first, second = green[0], green[1]
        rest.append(f"{first[1]} was the largest renewable source, with {pct(m[first[0]])} of all electricity, "
                    f"followed by {second[1].lower()} with {pct(m[second[0]])}.")
    return lead, rest


def section(path: str, fmt_date) -> str:
    """The "Where the electricity comes from" part of the electricity prices page."""
    q = load()
    e = html.escape
    p = latest(q)
    ya = year_before(p)
    info = meta()
    by = shares(q)
    lead, rest = sentences(q)
    src = f"Eurostat, dataset {DATASET}, retrieved {fmt_date(info['retrieved'])}"
    first = by[("renewables", "BG")][0]["period"]
    # The chart ends at the quarter in the text, also when Bulgaria has a newer one than the EU.
    upto = {k: [r for r in rows if r["period"] <= p] for k, rows in by.items()}
    title = f"Renewable share of electricity generation, Bulgaria and the EU, {q_short(first)} to {q_short(p)}"
    chart = tp.bg_eu_chart(upto, "renewables", title, pct, tick_fmt=lambda v: f"{v:g}%", every=2,
                           hover_label=q_short, floor_zero=True)
    now, before, eu = mix(q, "BG", p), mix(q, "BG", ya), mix(q, EU, p)
    split = ""
    if now:
        top = max(now.values())
        order = sorted((k for k, _n in PARTS if k != "other"), key=lambda k: -now[k]) + ["other"]
        names = {k: SHORT.get(k, n) for k, n in PARTS}
        bars = "\n".join(
            f'<li class="{"me" if k in GREEN else ""}"><span class="c">{names[k]}</span><span class="bar"><i style="width:{100 * max(now[k], 0) / top:.1f}%"></i></span>'
            f'<span class="v">{pct(now[k])}</span></li>' for k in order)
        cell = lambda m, k: pct(m[k]) if m else "n/a"  # noqa: E731
        trows = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{pct(now[k])}</td><td>{cell(before, k)}</td>'
                          f'<td>{cell(eu, k)}</td></tr>' for k, n in PARTS)
        split = f"""
    <h3>Solar, wind, hydro and the rest</h3>
    {embed.visual("electricity-mix", path, f"Electricity generation in Bulgaria by source, {q_short(p)}",
                  f'<ol class="ranking">{chr(10)}{bars}{chr(10)}</ol>',
                  legend="Share of net electricity generation. Renewable sources in blue.", like="electricity-renewables")}
    <p class="note">Renewable sources are in blue.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Source</th><th scope="col">Bulgaria, {q_short(p)}</th><th scope="col">Bulgaria, {q_short(ya)}</th><th scope="col">EU, {q_short(p)}</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table></div>
    <p class="note">Share of net electricity generation. Hydro is without pumped storage, which uses electricity made earlier.</p>"""
    rank = tp.ranked(by, "renewables", p, high_first=True)
    return f"""
  <section class="block" id="renewables">
    <h2>Where the electricity comes from</h2>
    <p>{e(lead)} {e(" ".join(rest))}</p>
    {embed.block("electricity-renewables", path, title,
                 tp.legend(hint="Share of net electricity generation, by quarter."), chart, src, BROWSER)}
    <p class="note">The share moves with the seasons: it is usually highest in spring, when rivers are full and days are long.</p>{split}
    <h3>Renewable electricity across the EU</h3>
    {embed.visual("electricity-renewables-eu", path, f"Renewable share of electricity generation in EU countries, {q_short(p)}",
                  f'<ol class="ranking">{chr(10)}{ranks.bars(rank, pct)}{chr(10)}</ol>',
                  legend="Share of net electricity generation.", like="electricity-renewables")}
    <p class="note">{q_short(p)}, from the highest share to the lowest. EU: {pct(share(q, "renewables", EU, p))}.{ranks.missing(rank, q_short(p))}</p>
  </section>"""


def source_row(fmt_date) -> str:
    m = meta()["series"]["renewables"]
    e = html.escape
    return (f'<dt>Electricity by source</dt><dd>Eurostat, <a href="{BROWSER}">{e(m.get("dataset_label") or DATASET)}</a>, '
            f'code {DATASET}, GWh. We add up the months of each quarter and divide by total net generation, as Eurostat '
            f'does in its quarterly releases. This is a different measure from the EU\'s renewable energy target, which '
            f'is based on consumption. Updated by Eurostat {fmt_date(m["eurostat_updated"])}. '
            f'<a href="{e(m["query_url"])}">API query</a></dd>')
