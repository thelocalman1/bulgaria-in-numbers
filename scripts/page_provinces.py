"""The provinces page (/provinces/), the first page of the Regions hub. build_site passes in its
shared page() wrapper.

No figures are typed here; every number comes from data/regions/ (scripts/fetch_regions.py).
The tile map places each province on a small grid in roughly its real position; the grid is
layout only and carries no data."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import viz
from chart import line_chart
from common import ROOT

DATA_DIR = ROOT / "data" / "regions"
PATH = "/provinces/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"

# Grid position (column, row) of each province, west to east and north to south.
GRID = {
    "BG311": (0, 0), "BG312": (1, 0), "BG313": (2, 0), "BG314": (3, 0), "BG321": (4, 0),
    "BG323": (5, 0), "BG324": (6, 0), "BG325": (7, 0), "BG332": (8, 0),
    "BG414": (0, 1), "BG411": (1, 1), "BG412": (2, 1), "BG315": (3, 1), "BG322": (4, 1),
    "BG334": (6, 1), "BG333": (7, 1), "BG331": (8, 1),
    "BG415": (0, 2), "BG423": (2, 2), "BG421": (3, 2), "BG344": (4, 2), "BG342": (5, 2),
    "BG343": (6, 2), "BG341": (8, 2),
    "BG413": (1, 3), "BG424": (3, 3), "BG425": (4, 3), "BG422": (5, 3),
}
# Short labels for the map tiles on phones.
SHORT = {
    "BG311": "VID", "BG312": "MON", "BG313": "VRA", "BG314": "PLE", "BG315": "LOV", "BG321": "VTR",
    "BG322": "GAB", "BG323": "RUS", "BG324": "RAZ", "BG325": "SIL", "BG331": "VAR", "BG332": "DOB",
    "BG333": "SHU", "BG334": "TGV", "BG341": "BUR", "BG342": "SLI", "BG343": "YAM", "BG344": "SZR",
    "BG411": "SOF", "BG412": "SFO", "BG413": "BLA", "BG414": "PER", "BG415": "KYU", "BG421": "PLO",
    "BG422": "HAS", "BG423": "PAZ", "BG424": "SML", "BG425": "KAR",
}
# English names of the six planning regions (NUTS 2); Eurostat labels them in Bulgarian.
REGION_EN = {"BG31": "North-West", "BG32": "North-Central", "BG33": "North-East",
             "BG34": "South-East", "BG41": "South-West", "BG42": "South-Central"}
CITY = "BG411"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists() and (DATA_DIR / "province_gdp.csv").exists()


def _read(name: str) -> list[dict]:
    with (DATA_DIR / name).open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def name(meta: dict, geo: str) -> str:
    n = meta["names"].get(geo, geo)
    if geo == CITY:
        return "Sofia city"
    if geo == "BG412":
        return "Sofia province"
    if geo in REGION_EN:
        return REGION_EN[geo]
    return n


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    pop, change, gdp, labour = (_read("province_population.csv"), _read("province_population_change.csv"),
                                _read("province_gdp.csv"), _read("region_labour.csv"))
    provinces = sorted(GRID)
    return meta, provinces, pop, change, gdp, labour


def values(rows: list[dict], period: str, **match) -> dict[str, float]:
    return {r["geo"]: r["value"] for r in rows
            if r["period"] == period and all(r.get(k) == v for k, v in match.items())}


def full_year(rows: list[dict], geos: list[str], **match) -> str:
    have: dict[str, set] = {}
    for r in rows:
        if all(r.get(k) == v for k, v in match.items()):
            have.setdefault(r["period"], set()).add(r["geo"])
    return max(y for y, g in have.items() if set(geos) <= g)


BREAK_JUMP = 0.05   # a province changing by more than 5% in one year is a break in the series


def series_breaks(pop: list[dict], provinces: list[str], last: str) -> list[tuple[str, list[str]]]:
    """Years in the last ten in which a province's population jumps by more than BREAK_JUMP from
    the year before. Eurostat's series for Sofia city and Sofia province has such a jump in 2013
    (Sofia province +53%, Sofia city -11%) and the 2021 census correction another; comparing
    across a break would show a change that never happened, so the comparison starts after it."""
    d = {(r["geo"], r["period"]): r["value"] for r in pop}
    out = []
    for y in range(int(last) - 9, int(last) + 1):
        hit = [g for g in provinces if (g, str(y - 1)) in d and (g, str(y)) in d
               and abs(d[(g, str(y))] / d[(g, str(y - 1))] - 1) > BREAK_JUMP]
        if hit:
            out.append((str(y), hit))
    return out


def whole(v: float) -> str:
    return f"{v:,.0f}"


def pct_txt(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}%"


def flagged(rows: list[dict], period: str, **match) -> bool:
    return any("p" in r["status"] or "e" in r["status"] for r in rows
               if r["period"] == period and all(r.get(k) == v for k, v in match.items()))


def facts(meta, provinces, pop, change, gdp, labour) -> dict:
    """Everything the text needs, computed from the data."""
    gy = full_year(gdp, provinces, unit="PPS_HAB_EU27_2020")
    pps = values(gdp, gy, unit="PPS_HAB_EU27_2020")
    eur = values(gdp, gy, unit="EUR_HAB")
    rich = max(provinces, key=lambda g: pps[g])
    poor = min(provinces, key=lambda g: pps[g])
    py = full_year(pop, provinces)
    people = values(pop, py)
    breaks = series_breaks(pop, provinces, py)
    base_year = max([str(int(py) - 10)] + [y for y, _g in breaks])
    then = values(pop, base_year)
    ten = {g: (people[g] / then[g] - 1) * 100 for g in provinces if g in then}
    cy = full_year(change, provinces, indic_de="GROWRT")
    ly = full_year(labour, list(REGION_EN), indicator="unemployment_rate")
    ey = full_year(labour, list(REGION_EN), indicator="employment_rate")
    return {
        "gy": gy, "pps": pps, "eur": eur, "rich": rich, "poor": poor,
        "ratio_eur": eur[rich] / eur[poor] if rich in eur and poor in eur else None,
        "bg_pps": values(gdp, gy, unit="PPS_HAB_EU27_2020").get("BG"),
        "below_half": sorted(g for g in provinces if pps[g] < 50),
        "py": py, "people": people, "total": people.get("BG") or sum(people[g] for g in provinces),
        "base_year": base_year, "ten": ten, "breaks": breaks,
        "cy": cy, "growrt": values(change, cy, indic_de="GROWRT"),
        "natrt": values(change, cy, indic_de="NATGROWRT"), "migrt": values(change, cy, indic_de="CNMIGRATRT"),
        "ly": ly, "unemp": values(labour, ly, indicator="unemployment_rate"),
        "unemp_prev": values(labour, str(int(ly) - 1), indicator="unemployment_rate"),
        "ey": ey, "emp": values(labour, ey, indicator="employment_rate"),
        "gdp_prov": flagged(gdp, gy, geo=rich, unit="PPS_HAB_EU27_2020"),
    }


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def sentences(meta, f: dict) -> tuple[str, list[str]]:
    n = lambda g: name(meta, g)  # noqa: E731
    rich, poor, gy = f["rich"], f["poor"], f["gy"]
    prov = " (provisional)" if f["gdp_prov"] else ""
    lead = (f"In {gy}{prov}, economic output per person in {n(rich)} was "
            f"{f['ratio_eur']:.1f} times that of {n(poor)}, the province with the lowest figure: "
            f"€{whole(f['eur'][rich])} against €{whole(f['eur'][poor])}.")
    gdp_more = (f"Adjusted for price levels, {n(rich)} reached {f['pps'][rich]:.0f}% of the EU average "
                f"and {n(poor)} {f['pps'][poor]:.0f}%")
    if f["bg_pps"] is not None:
        gdp_more += f", while Bulgaria as a whole stood at {f['bg_pps']:.0f}%"
    gdp_more += "."
    k = len(f["below_half"])
    if k:
        gdp_more += (f" {k} of the 28 provinces were below half the EU average." if k > 1
                     else f" {n(f['below_half'][0])} was the only province below half the EU average.")
    share = f["people"][CITY] / f["total"] * 100
    fell = [g for g, v in f["ten"].items() if v < 0]
    most = min(f["ten"], key=f["ten"].get)
    best = max(f["ten"], key=f["ten"].get)
    pop = (f"On January 1, {f['py']}, {share:.1f}% of Bulgaria's {whole(f['total'])} people lived in "
           f"Sofia city. Between {f['base_year']} and {f['py']}, the population fell in "
           f"{len(fell)} of the 28 provinces")
    pop += (f", most steeply in {n(most)} ({viz.signed(f['ten'][most])}%)" if fell else "")
    if f["ten"][best] >= 0:
        pop += f", and grew most in {n(best)} ({viz.signed(f['ten'][best])}%)."
    else:
        pop += f". The smallest fall was in {n(best)} ({viz.signed(f['ten'][best])}%)."
    u = f["unemp"]
    lo, hi = min(u, key=u.get), max(u, key=u.get)
    labour = (f"Among the six planning regions, unemployment in {f['ly']} ranged from {pct_txt(u[lo])} "
              f"in the {name(meta, lo)} region to {pct_txt(u[hi])} in the {name(meta, hi)} region.")
    return lead, [gdp_more, pop, labour]


# ------------------------------------------------------------------ map and ranking

def _quantile_class(v: float, cuts: list[float]) -> int:
    return 1 + sum(v > c for c in cuts)


def tile_map(meta, provinces: list[str], vals: dict[str, float], fmt, mode: str, caption: str) -> str:
    """mode 'level': five shades of blue by quintile. mode 'change': red for rises and green for
    falls, deeper for larger moves (site color rule: red up, green down)."""
    e = html.escape
    srt = sorted(vals[g] for g in provinces)
    cuts = [srt[int(len(srt) * q / 5)] for q in range(1, 5)]
    top = max(abs(vals[g]) for g in provinces) or 1
    tiles = []
    for g in provinces:
        c, r = GRID[g]
        v = vals[g]
        if mode == "change":
            k = viz.direction(v)
            depth = 1 + min(2, int(3 * abs(v) / top))
            cls = f"pm-{k} pm-d{depth}"
        else:
            cls = f"pm-q{_quantile_class(v, cuts)}"
        label = f"{name(meta, g)}: {fmt(v)}"
        tiles.append(f'<li class="pm-tile {cls}" style="grid-column:{c + 1};grid-row:{r + 1}" title="{e(label)}">'
                     f'<span class="pm-n"><span class="pm-full">{e(name(meta, g))}</span>'
                     f'<span class="pm-short" aria-hidden="true">{SHORT[g]}</span></span>'
                     f'<span class="pm-v">{e(fmt(v))}</span>'
                     f'<span class="visually-hidden">{e(label)}</span></li>')
    if mode == "change":
        legend = ('<span class="key pm-key pm-up pm-d2"></span>Rise <span class="key pm-key pm-down pm-d2"></span>Fall '
                  '<span class="hint">Deeper color means a larger change.</span>')
    else:
        legend = ('<span class="pm-scale"><i class="pm-q1"></i><i class="pm-q2"></i><i class="pm-q3"></i>'
                  '<i class="pm-q4"></i><i class="pm-q5"></i></span> Lowest to highest fifth of provinces')
    return (f'<figure class="pmap"><ul class="pm-grid" aria-label="{e(caption)}">{"".join(tiles)}</ul>'
            f'<figcaption class="legend">{legend}</figcaption></figure>')


def ranking(meta, rows: list[tuple[str, float]], fmt, ref: tuple[str, float] | None = None) -> str:
    """Bars for provinces, highest first; ref (label, value) adds a highlighted reference row."""
    e = html.escape
    items = [(name(meta, g), v, False) for g, v in rows]
    if ref:
        items.append((ref[0], ref[1], True))
        items.sort(key=lambda x: -x[1])
    top = max(v for _n, v, _m in items) or 1
    return "\n".join(
        f'<li class="{"me" if me else ""}"><span class="c">{e(nm)}</span>'
        f'<span class="bar"><i style="width:{100 * v / top:.1f}%"></i></span>'
        f'<span class="v">{e(fmt(v))}</span></li>' for nm, v, me in items)


# ------------------------------------------------------------------ page

def build(page, fmt_date) -> tuple[str, dict]:
    meta, provinces, pop, change, gdp, labour = load()
    f = facts(meta, provinces, pop, change, gdp, labour)
    e = html.escape
    n = lambda g: name(meta, g)  # noqa: E731
    ds = meta["datasets"]
    lead, rest = sentences(meta, f)
    gy, py, cy = f["gy"], f["py"], f["cy"]

    maps = [
        ("gdp", f"GDP per person, {gy}", tile_map(meta, provinces, f["pps"], lambda v: f"{v:.0f}%", "level",
                                                   f"GDP per person in purchasing power, % of EU average, {gy}"),
         f"GDP per person in purchasing power standards, as a percentage of the EU average, {gy}."),
        ("pop", f"Population change since {f['base_year']}",
         tile_map(meta, provinces, f["ten"], lambda v: viz.signed(v) + "%", "change",
                  f"Population change from January 1, {f['base_year']} to January 1, {py}"),
         f"Change in population from January 1, {f['base_year']} to January 1, {py}."),
        ("people", f"Population, {py}",
         tile_map(meta, provinces, {g: f["people"][g] for g in provinces},
                  lambda v: f"{v / 1000:,.0f}k", "level", f"Population on January 1, {py}"),
         f"Population on January 1, {py}, in thousands."),
    ]

    def data_source(key: str) -> dict:
        return {"source": f"Eurostat, dataset {ds[key]['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                "source_url": BROWSER.format(ds[key]["dataset"])}

    def map_visual(k: str, m: str, c: str) -> str:
        titles = {"gdp": f"GDP per person in Bulgaria's provinces, {gy}",
                  "pop": f"Population change in Bulgaria's provinces since {f['base_year']}",
                  "people": f"Population of Bulgaria's provinces, {py}"}
        return embed.visual(f"provinces-map-{k}", PATH, titles[k], m, legend=c, noun="map",
                            **data_source("gdp" if k == "gdp" else "population"))
    radios = "".join(
        f'<input type="radio" name="pmv" id="pmv-{k}" class="pm-radio"{" checked" if i == 0 else ""}>'
        for i, (k, _t, _m, _c) in enumerate(maps))
    labels = "".join(f'<label for="pmv-{k}" class="an-chip pm-tab">{e(t)}</label>' for k, t, _m, _c in maps)
    panels = "".join(f'<div class="pm-panel pm-panel-{k}">{map_visual(k, m, c)}<p class="note">{e(c)}</p></div>'
                     for k, _t, m, c in maps)

    # GDP per person over time: Sofia city, Bulgaria and the province lowest in the latest year.
    def series(geo):
        return sorted(({"period": r["period"], "value": r["value"], "status": r["status"]}
                       for r in gdp if r["geo"] == geo and r["unit"] == "PPS_HAB_EU27_2020"),
                      key=lambda r: r["period"])
    s_city, s_bg, s_poor = series(CITY), series("BG"), series(f["poor"])
    start = max(s_city[0]["period"], s_bg[0]["period"] if s_bg else s_city[0]["period"])
    cseries = [{"name": "Bulgaria", "key": "bg", "points": [r for r in s_bg if r["period"] >= start]},
               {"name": "Sofia city", "key": "ea", "points": [r for r in s_city if r["period"] >= start]},
               {"name": n(f["poor"]), "key": "cpi", "points": [r for r in s_poor if r["period"] >= start]}]
    cseries = [s for s in cseries if s["points"]]
    ctitle = (f"GDP per person in purchasing power, % of EU average, Sofia city, Bulgaria and "
              f"{n(f['poor'])}, {start} to {gy}")
    opts = dict(tick_fmt=lambda v: f"{v:g}%", value_fmt=lambda v: f"{v:.0f}%", hover_label=str,
                x_label=lambda p: p if int(p) % 5 == 0 else "")
    chart = (line_chart(cseries, ctitle, 720, 360, "wide", **opts)
             + line_chart(cseries, ctitle, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 10 == 0 else ""}))
    legend = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Sofia city '
              f'<span class="key s-cpi"></span>{e(n(f["poor"]))} '
              '<span class="hint">EU average = 100%.</span>')

    rank_gdp = ranking(meta, sorted(((g, f["pps"][g]) for g in provinces), key=lambda x: -x[1]),
                       lambda v: f"{v:.0f}%", ("Bulgaria", f["bg_pps"]) if f["bg_pps"] is not None else None)
    ten_rows = sorted(((n(g), v) for g, v in f["ten"].items()), key=lambda x: -x[1])
    bg_then = values(pop, f["base_year"]).get("BG")
    total_ten = ("Bulgaria", (f["total"] / bg_then - 1) * 100) if bg_then else None
    div = viz.diverging(ten_rows, total=total_ten)

    # The six planning regions.
    reg_rows = []
    for r in REGION_EN:
        members = ", ".join(n(g) for g in provinces if g.startswith(r))
        u, up = f["unemp"].get(r), f["unemp_prev"].get(r)
        reg_rows.append(
            f'<tr><th scope="row">{e(n(r))}<span class="pm-bg"> ({e(meta["names"].get(r, r))})</span></th>'
            f'<td>{e(members)}</td><td>{pct_txt(u) if u is not None else "n/a"}</td>'
            f'<td>{pct_txt(up) if up is not None else "n/a"}</td>'
            f'<td>{pct_txt(f["emp"][r]) if r in f["emp"] else "n/a"}</td></tr>')
    for g, lab in (("BG", "Bulgaria"), ("EU27_2020", "EU")):
        u, up = f["unemp"].get(g), f["unemp_prev"].get(g)
        if u is None:
            continue
        reg_rows.append(f'<tr class="total"><th scope="row">{lab}</th><td></td><td>{pct_txt(u)}</td>'
                        f'<td>{pct_txt(up) if up is not None else "n/a"}</td>'
                        f'<td>{pct_txt(f["emp"][g]) if g in f["emp"] else "n/a"}</td></tr>')

    # Every province.
    prow = []
    for g in sorted(provinces, key=n):
        ten = f["ten"].get(g)
        prow.append(
            f'<tr><th scope="row">{e(n(g))}</th><td>{e(n(g[:4]))}</td>'
            f'<td>{whole(f["people"][g])}</td>'
            f'<td>{viz.signed(ten) + "%" if ten is not None else "n/a"}</td>'
            f'<td>{viz.signed(f["natrt"][g]) if g in f["natrt"] else "n/a"}</td>'
            f'<td>{viz.signed(f["migrt"][g]) if g in f["migrt"] else "n/a"}</td>'
            f'<td>€{whole(f["eur"][g])}</td><td>{f["pps"][g]:.0f}%</td></tr>')
    bg_nat, bg_mig = f["natrt"].get("BG"), f["migrt"].get("BG")
    bg_pps_txt = f"{f['bg_pps']:.0f}%" if f["bg_pps"] is not None else "n/a"
    prow.append(
        f'<tr class="total"><th scope="row">Bulgaria</th><td></td><td>{whole(f["total"])}</td>'
        f'<td>{viz.signed(total_ten[1]) + "%" if total_ten else "n/a"}</td>'
        f'<td>{viz.signed(bg_nat) if bg_nat is not None else "n/a"}</td>'
        f'<td>{viz.signed(bg_mig) if bg_mig is not None else "n/a"}</td>'
        f'<td>{"€" + whole(f["eur"]["BG"]) if "BG" in f["eur"] else "n/a"}</td>'
        f'<td>{bg_pps_txt}</td></tr>')

    def dd(key: str, what: str) -> str:
        d = ds[key]
        return (f'<dt>{e(what)}</dt><dd><a href="{BROWSER.format(d["dataset"])}">{e(d.get("dataset_label") or d["dataset"])}</a>, '
                f'code {e(d["dataset"])}. Updated by Eurostat {fmt_date(d.get("eurostat_updated", "")[:10])}. '
                f'<a href="{e(d["query_url"])}">API query</a></dd>')

    break_note = ""
    if f["breaks"]:
        y, gs = f["breaks"][-1]
        break_note = (f" The comparison starts in {f['base_year']} because Eurostat's figures for "
                      f"{_list([n(g) for g in gs])} jump by more than {BREAK_JUMP * 100:.0f}% between "
                      f"{int(y) - 1} and {y}, a break in the series (for example a census correction) "
                      f"rather than a real change.")
    ratio = f["ratio_eur"]
    body = f"""
<article class="indicator">
  {nav.kicker("provinces")}
  <h1>Bulgaria's 28 provinces compared</h1>
  <section class="hero">
    {embed.headline("provinces-headline", PATH, "Bulgaria's richest and poorest provinces", f"""
      <span class="num">{ratio:.1f}×</span>
      <span class="num-label">GDP per person in {e(n(f['rich']))} compared with {e(n(f['poor']))}, {gy}</span>""",
                    like="provinces-gdp")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(rest[0])}</p>
    </div>
  </section>

  <section class="block">
    <h2>A map of the provinces</h2>
    <p>Each square is one province, placed roughly where it lies on the map of Bulgaria. Choose
    a figure to color the provinces by it.</p>
    <div class="pm-switch">{radios}
      <div class="an-chips pm-tabs" role="group" aria-label="Choose a figure">{labels}</div>
      {panels}
    </div>
  </section>

  <section class="block">
    <h2>Output per person in each province, {gy}</h2>
    <p>Gross domestic product per person, adjusted for differences in price levels across the EU
    (purchasing power standards) and shown as a share of the EU average.</p>
    {embed.visual("provinces-gdp-ranking", PATH, f"Output per person in Bulgaria's provinces, {gy}", f"""<ol class="ranking pm-ranking">
{rank_gdp}
    </ol>""",
                  legend="GDP per person in purchasing power standards, % of the EU average.",
                  like="provinces-gdp")}
    <p class="note">GDP is counted where people work, so a province whose residents commute to
    a neighbor, such as Sofia province around the capital, shows a lower figure than the income
    of its residents would suggest.</p>
  </section>

  <section class="block">
    <h2>How output per person has moved since {start}</h2>
    {embed.block("provinces-gdp", PATH, ctitle, legend, chart,
                 f"Eurostat, dataset {ds['gdp']['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(ds['gdp']['dataset']))}
  </section>

  <section class="block">
    <h2>Where the population grew and shrank since {f['base_year']}</h2>
    <p>{e(rest[1])}</p>
    {embed.visual("provinces-population-change", PATH,
                  f"Population change by province, {f['base_year']} to {py}", div,
                  legend=f"Change from January 1, {f['base_year']} to January 1, {py}, %.", **data_source("population"))}
    <p class="note">Change in the population from January 1, {f['base_year']} to January 1, {py}.{e(break_note)}</p>
  </section>

  <section class="block">
    <h2>Jobs in the six planning regions</h2>
    <p>{e(rest[2])} The Labour Force Survey behind these rates is too small to give reliable
    figures for each province, so Eurostat publishes them only for the six regions.</p>
    <div class="table-wrap"><table class="text-2">
      <thead><tr><th scope="col">Region</th><th scope="col">Provinces</th>
      <th scope="col">Unemployment rate, {f['ly']}</th><th scope="col">Unemployment rate, {int(f['ly']) - 1}</th>
      <th scope="col">Employment rate, age 20 to 64, {f['ey']}</th></tr></thead>
      <tbody>{"".join(reg_rows)}</tbody>
    </table></div>
    <p class="note">Unemployment rate: unemployed people aged 15 to 74 as a share of everyone in
    that age group who works or looks for work.</p>
  </section>

  <section class="block">
    <h2>Every province in one table</h2>
    <div class="table-wrap"><table class="text-2">
      <thead><tr><th scope="col">Province</th><th scope="col">Region</th>
      <th scope="col">Population, Jan 1, {py}</th><th scope="col">Change since {f['base_year']}</th>
      <th scope="col">Natural change per 1,000, {cy}</th><th scope="col">Net migration per 1,000, {cy}</th>
      <th scope="col">GDP per person, {gy}</th><th scope="col">GDP per person in PPS, % of EU, {gy}</th></tr></thead>
      <tbody>{"".join(prow)}</tbody>
    </table></div>
    <p class="note">Natural change is births minus deaths. Net migration is the rest of the
    population change, so it also includes statistical corrections.</p>
    <p class="download"><a href="/data/provinces-population.csv" download>Population as CSV</a> &middot;
    <a href="/data/provinces-population-change.csv" download>Population change as CSV</a> &middot;
    <a href="/data/provinces-gdp.csv" download>GDP per person as CSV</a> &middot;
    <a href="/data/regions-labour.csv" download>Unemployment and employment as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data compiled in Bulgaria by the National Statistical Institute</dd>
      {dd("population", "Population")}
      {dd("change", "Population change")}
      {dd("gdp", "GDP per person")}
      {dd("unemployment", "Unemployment rate")}
      {dd("employment", "Employment rate")}
      <dt>Areas</dt><dd>The 28 provinces (oblasti) are Eurostat's NUTS 3 regions; the six planning regions are NUTS 2.</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. The ratio between provinces, the ten-year
    population changes and the rankings are our calculation from Eurostat's figures.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": ratio, "period": gy, "status": "p" if f["gdp_prov"] else "", "lead": lead,
               "rich": n(f["rich"]), "poor": n(f["poor"]),
               "paras": [lead, rest[0]],
               "source": {"label": f"Eurostat, dataset {ds['gdp']['dataset']}",
                          "url": BROWSER.format(ds["gdp"]["dataset"]), "retrieved": meta["retrieved"]}}
    title = f"Bulgaria's provinces compared: {n(f['rich'])} produces {ratio:.1f} times as much per person as {n(f['poor'])}"
    return page(title, lead, PATH, body), summary
