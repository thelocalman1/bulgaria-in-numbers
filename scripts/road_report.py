"""The parts of the road safety page built from the yearly report of the Ministry of Interior and
NSI (data/road-nsi/, fetch_road_nsi.py). No figures are typed here."""
from __future__ import annotations

import csv
import html
import json

import embed
from common import MONTHS, ROOT
from page_provinces import ranking

DATA_DIR = ROOT / "data" / "road-nsi"
POPULATION = ROOT / "data" / "regions" / "province_population.csv"
REGIONS_META = ROOT / "data" / "regions" / "meta.json"
# Eurostat's names of the two Sofias, which the report calls the capital and the province.
GEO_NAMES = {"Sofia (stolitsa)": "Sofia city", "Sofia": "Sofia province"}
COLLISIONS = ["Angled collision", "Rear-end collision", "Side collision"]
OFF_ROAD = ["Vehicle overturned off the road", "Roadside structure hit", "Tree hit", "Pole hit", "Guardrail hit", "Embankment hit"]
ROAD_ROWS = ["Motorway", "First-class road", "Second-class road", "Third-class road", "Municipal road"]
e = html.escape


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load() -> tuple[dict, dict]:
    """({(year, table, key): row}, meta)"""
    with (DATA_DIR / "road-nsi.csv").open(newline="") as f:
        by = {(r["year"], r["table"], r["key"]): {c: float(r[c]) if r[c] else None for c in ("accidents", "killed", "injured")}
              for r in csv.DictReader(f)}
    return by, json.loads((DATA_DIR / "meta.json").read_text())


def whole(v: float) -> str:
    return f"{v:,.0f}"


def share(v: float, total: float) -> str:
    return f"{100 * v / total:.0f}%"


def part(by: dict, y: str, table: str) -> dict[str, dict]:
    return {k: r for (q, t, k), r in by.items() if q == y and t == table}


def years(by: dict) -> list[dict]:
    """Whole-year totals, oldest first."""
    out = []
    for y in sorted({q for q, t, _k in by if t == "province"}):
        out.append({"year": y, **by[(y, "province", "Total")],
                    "badly": by[(y, "severity", "Badly injured")]["injured"]})
    return out


def province_rates(by: dict, y: str) -> tuple[list[tuple[str, float]], str]:
    """Deaths per 100,000 people by province code, highest first, and the population year used."""
    names = {n: g for g, n in json.loads(REGIONS_META.read_text())["names"].items() if len(g) == 5}
    geo = {GEO_NAMES.get(n, n): g for n, g in names.items()}
    with POPULATION.open(newline="") as f:
        pop = {(r["geo"], r["period"]): float(r["value"]) for r in csv.DictReader(f)}
    py = max(p for g, p in pop if g == "BG411" and p <= y)
    rates = [(geo[k], 1e5 * r["killed"] / pop[(geo[k], py)]) for k, r in part(by, y, "province").items() if k != "Total"]
    return sorted(rates, key=lambda x: -x[1]), py


def table(heads: list[str], rows: list[list[str]]) -> str:
    head = "".join(f'<th scope="col">{e(h)}</th>' for h in heads)
    body = "".join(f'<tr><th scope="row">{e(r[0])}</th>' + "".join(f"<td>{e(c)}</td>" for c in r[1:]) + "</tr>" for r in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def bars(rows: list[tuple[str, float]]) -> str:
    top = max(v for _n, v in rows) or 1
    return '<ol class="ranking">' + "".join(
        f'<li><span class="c">{e(n)}</span><span class="bar"><i style="width:{100 * v / top:.1f}%"></i></span>'
        f'<span class="v">{whole(v)}</span></li>' for n, v in rows) + "</ol>"


def hour_label(h: str) -> str:
    a, b = h.split("-")
    return f"{a}:00 to {b}:00"


def who_section(by: dict, y: str) -> str:
    people, ages, sex = (part(by, y, t) for t in ("person", "age", "sex"))
    total = by[(y, "province", "Total")]["killed"]
    old = ages["65 and over"]["killed"]
    return f"""
  <section class="block two">
    <div>
      <h2>Who was killed, {y}</h2>
      <p>{whole(sex["Men"]["killed"])} of the {whole(total)} people killed in {y} were men and {whole(sex["Women"]["killed"])} were women.</p>
      {table(["Road user", "Killed", "Injured"], [[k, whole(people[k]["killed"]), whole(people[k]["injured"])] for k in ("Drivers", "Passengers", "Pedestrians")])}
    </div>
    <div>
      <h2>Deaths by age, {y}</h2>
      <p>People aged 65 and over made up {whole(old)} of the deaths, or {share(old, total)}.</p>
      {table(["Age", "Killed", "Injured"], [[k, whole(r["killed"]), whole(r["injured"])] for k, r in sorted(ages.items(), key=lambda x: (x[0] != "Under 6", x[0] == "65 and over", int(x[0].split()[0]) if x[0][0].isdigit() else 0))])}
    </div>
  </section>"""


def sections(path: str, source: str, url: str) -> str:
    by, _meta = load()
    y = max(q for q, _t, _k in by)
    prev = str(int(y) - 1)
    total = by[(y, "province", "Total")]
    region_meta = json.loads(REGIONS_META.read_text())

    rates, py = province_rates(by, y)
    national = None
    with POPULATION.open(newline="") as f:
        national = next(float(r["value"]) for r in csv.DictReader(f) if r["geo"] == "BG" and r["period"] == py)
    nat = 1e5 * total["killed"] / national
    r1 = lambda v: f"{v:.1f}"  # noqa: E731
    from page_provinces import name
    hi, lo = rates[0], rates[-1]
    provinces = embed.visual("road-deaths-provinces", path, f"Road deaths by province, {y}",
                             f'<ol class="ranking">\n{ranking(region_meta, rates, r1, ("Bulgaria", nat))}\n</ol>',
                             legend=f"People killed in road accidents per 100,000 residents, {y}.", source=source, source_url=url)

    place, road, kind = part(by, y, "place"), part(by, y, "road"), part(by, y, "kind")
    inside, outside = place["In towns and villages"], place["Outside towns and villages"]
    where = [["In towns and villages", inside]] + [[f"Outside: {k.lower()}", road[k]] for k in ROAD_ROWS]
    add = lambda ks: {c: sum(kind[k][c] for k in ks) for c in ("accidents", "killed")}  # noqa: E731
    named = ["Head-on collision", "Pedestrian hit", "Cyclist hit"]
    rest = [k for k in kind if k not in [*named, *COLLISIONS, *OFF_ROAD, "Total"]]
    how = [["Vehicle left the road or hit something beside it", add(OFF_ROAD)], ["Head-on collision", kind["Head-on collision"]],
           ["Other collision between vehicles", add(COLLISIONS)], ["Pedestrian hit", kind["Pedestrian hit"]],
           ["Cyclist hit", kind["Cyclist hit"]]]
    how = sorted(how, key=lambda r: -r[1]["killed"]) + [["Everything else", add(rest)]]
    lines = lambda rows: [[n, whole(r["accidents"]), whole(r["killed"]), share(r["killed"], total["killed"])] for n, r in rows]  # noqa: E731

    viol, was = part(by, y, "violation"), part(by, prev, "violation")
    order = sorted((k for k in viol if k not in ("Total", "Other violation") and k in was), key=lambda k: -viol[k]["killed"]) + ["Other violation"]
    speed = viol["Speeding or driving too fast for the conditions"]
    drunk = by[(y, "drunk driver", "Total")]

    hours = [(hour_label(k), r["killed"]) for k, r in sorted(part(by, y, "hour").items())]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    week = [(d, by[(y, "weekday", d)]["killed"]) for d in days]
    months = {k: r["killed"] for k, r in part(by, y, "month").items()}
    top_m, low_m = max(months, key=months.get), min(months, key=months.get)
    top_d, top_h = max(week, key=lambda x: x[1]), max(hours, key=lambda x: x[1])
    return f"""
  <section class="block" id="provinces">
    <h2>Road deaths by province, {y}</h2>
    <p>{e(name(region_meta, hi[0]))} had the highest rate, {r1(hi[1])} people killed per 100,000 residents, and
    {e(name(region_meta, lo[0]))} the lowest, {r1(lo[1])}. The figure for the whole country was {r1(nat)}.</p>
    {provinces}
    <p class="note">Rates are our calculation with Eurostat's population on January 1, {py}. A province can have
    only a few deaths a year, so its place in the list can change a lot from one year to the next.
    Deaths are counted where the accident happened, and the victims may have lived elsewhere.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Where people were killed, {y}</h2>
      <p>{share(outside["killed"], total["killed"])} of the deaths happened outside towns and villages, in
      {share(outside["accidents"], total["accidents"])} of the accidents.</p>
      {table(["Place", "Accidents", "Killed", "Share of deaths"], lines(where))}
      <p class="note">First-class roads are the main national roads that are not motorways. A few accidents on other roads are left out.</p>
    </div>
    <div>
      <h2>What kind of accident, {y}</h2>
      <p>Head-on collisions were {share(kind["Head-on collision"]["accidents"], total["accidents"])} of the accidents and
      {share(kind["Head-on collision"]["killed"], total["killed"])} of the deaths.</p>
      {table(["Accident", "Accidents", "Killed", "Share of deaths"], lines(how))}
    </div>
  </section>

  <section class="block" id="causes">
    <h2>What drivers did wrong, {y}</h2>
    <p>Driving too fast was the main violation in {whole(speed["accidents"])} accidents, in which {whole(speed["killed"])} people
    were killed. That includes driving within the limit but too fast for the road or the weather. In {whole(drunk["accidents"])}
    accidents the driver at fault had been drinking, and {whole(drunk["killed"])} people died in them.</p>
    {table(["Main violation", "Accidents", f"Killed, {y}", f"Killed, {prev}"],
           [[k, whole(viol[k]["accidents"]), whole(viol[k]["killed"]), whole(was[k]["killed"])] for k in order])}
    <p class="note">Accidents caused by drivers, by the first violation the police recorded. A drunk driver is
    often recorded under another violation, such as speeding, so the row for alcohol is lower than the number of accidents with a drunk driver. Accidents caused by pedestrians, passengers, road conditions or technical faults are not in this table.</p>
  </section>

  <section class="block two" id="when">
    <div>
      <h2>Deaths by day of the week, {y}</h2>
      <p>{e(top_d[0])} was the deadliest day, with {whole(top_d[1])} deaths over the year. By month, most people were killed in
      {MONTHS[int(top_m) - 1]} ({whole(months[top_m])}) and fewest in {MONTHS[int(low_m) - 1]} ({whole(months[low_m])}).</p>
      {embed.visual("road-deaths-weekday", path, f"Road deaths by day of the week, {y}", bars(week), legend=f"People killed in road accidents in Bulgaria, {y}.", source=source, source_url=url)}
    </div>
    <div>
      <h2>Deaths by time of day, {y}</h2>
      <p>The two hours with the most deaths were {e(top_h[0])}, with {whole(top_h[1])}.</p>
      {embed.visual("road-deaths-hour", path, f"Road deaths by time of day, {y}", bars(hours), legend=f"People killed in road accidents in Bulgaria, {y}.", source=source, source_url=url)}
    </div>
  </section>"""


def whole_years(ytd_years: list[dict]) -> str:
    """Yearly totals from the report, with a newer closed year from the ministry's own count on top."""
    got = {r["year"]: r for r in years(load()[0])}
    for r in ytd_years:
        got.setdefault(r["period"][:4], {"accidents": r["accidents"], "killed": r["killed"], "injured": r["injured"], "badly": None})
    return table(["Year", "Accidents with casualties", "Killed", "Injured", "Badly injured"],
                 [[y, whole(r["accidents"]), whole(r["killed"]), whole(r["injured"]), "n/a" if r["badly"] is None else whole(r["badly"])]
                  for y, r in sorted(got.items(), reverse=True)])


def source_row(fmt_date) -> str:
    _by, meta = load()
    f = meta["files"][meta["latest"]]
    return (f'<dt>Yearly report</dt><dd>Ministry of Interior and National Statistical Institute (NSI), '
            f'<a href="{e(f["url"])}">Road accidents in the Republic of Bulgaria {meta["latest"]}</a> (PDF, in Bulgarian), '
            f'one of the yearly reports on <a href="{e(meta["page"])}">NSI\'s transport page</a>. Retrieved {fmt_date(f["retrieved"])}.</dd>')
