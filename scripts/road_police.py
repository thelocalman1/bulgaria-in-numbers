"""The parts of the road safety page built from the road police's monthly reports on fines and on
electric scooters (data/road-police/, fetch_road_police.py). No figures are typed here."""
from __future__ import annotations

import html
import json

import embed
from common import MONTHS
from fetch_road_police import CSV_PATH, META_PATH, load
from road_report import bars, table, whole

e = html.escape
DRUNK = ("Alcohol 0.5 to 0.8", "Alcohol 0.8 to 1.2", "Alcohol above 1.2")
FINES = [("Speed camera fines", "Speed cameras"), ("Average speed fines", "Average speed cameras"),
         ("No technical inspection fines", "No valid technical inspection, by camera"),
         ("No insurance fines", "No insurance, by camera"), ("On-the-spot fines", "On-the-spot fines"),
         ("Penalty decrees", "Penalty decrees")]
DRIVERS = [("drunk", "Drunk, 0.5 per mille or more"), ("Alcohol above 1.2", "Of these, above 1.2 per mille"),
           ("Alcohol test refused", "Refused an alcohol test"), ("Drugs", "On drugs"), ("Drug test refused", "Refused a drug test"),
           ("No licence", "No license"), ("Licence suspended or wrong category", "License suspended or for another type of vehicle")]


def available() -> bool:
    return CSV_PATH.exists() and META_PATH.exists()


def period(p: str) -> str:
    """'2026-11' -> 'January to November 2026'; '2026-12' -> '2026'; '2026-01' -> 'January 2026'."""
    y, m = p[:4], int(p[5:])
    return y if m == 12 else f"January {y}" if m == 1 else f"January to {MONTHS[m - 1]} {y}"


def during(p: str) -> str:
    """'from January to November 2026', 'in 2026'"""
    return ("from " if " to " in period(p) else "in ") + period(p)


def values(rows: dict, name: str, p: str) -> dict[str, float]:
    v = {k: x for (t, k, q, _m), x in rows.items() if t == name and q == p}
    if all(k in v for k in DRUNK):
        v["drunk"] = sum(v[k] for k in DRUNK)
    return v


def before(p: str) -> str:
    return f"{int(p[:4]) - 1}{p[4:]}"


def change(new: float, old: float) -> str:
    """'up 38% from 1,277,185' for a sentence."""
    if new == old:
        return "the same as in the same period of the year before"
    return f"{'up' if new > old else 'down'} {abs(100 * (new - old) / old):.0f}% from {whole(old)}"


def compare(labels, now: dict, was: dict, heads: list[str]) -> str:
    n = lambda d, k: whole(d[k]) if k in d else "n/a"  # noqa: E731
    return table(heads, [[label, n(now, k), n(was, k)] for k, label in labels if k in now])


def heads(first: str, p: str) -> list[str]:
    m = int(p[5:])
    short = "" if m == 12 else f"Jan {'' if m == 1 else 'to ' + MONTHS[m - 1][:3] + ' '}"
    return [first, short + p[:4], short + before(p)[:4]]


def sections(path: str) -> str:
    rows, meta = load(), json.loads(META_PATH.read_text())
    p = meta["latest"]["checks"]
    now, was = values(rows, "checks", p), values(rows, "checks", before(p))
    years = sorted({q for t, _k, q, m in rows if t == "checks" and m == 12}, reverse=True)
    yearly = lambda keys: [[q[:4], *(whole(values(rows, "checks", q)[k]) for k in keys)] for q in years]  # noqa: E731

    s = meta["latest"]["scooters"]
    sc, old = values(rows, "scooters", s), values(rows, "scooters", before(s))
    places = sorted(values(rows, "scooters by province", s).items(), key=lambda x: (-x[1], x[0]))
    riders = ""
    k = "Electric scooter riders penalized"
    if k in now and k in was:
        riders = f" Riders got {whole(now[k])} fines and penalty decrees {during(p)}, compared with {whole(was[k])} a year earlier."
    final = "" if s.endswith("-12") else " Counts for the current year are not final."
    syears = sorted({q for t, _k, q, m in rows if t == "scooters" and m == 12}, reverse=True)
    srows = [[q[:4], *(whole(values(rows, "scooters", q)[c]) for c in ("Accidents", "Killed", "Injured"))] for q in syears]
    if not s.endswith("-12"):
        srows.insert(0, [heads("", s)[1], *(whole(sc[c]) for c in ("Accidents", "Killed", "Injured"))])
    return f"""
  <section class="block" id="fines">
    <h2>Fines and drunk drivers, {period(p)}</h2>
    <p>Speed cameras led to {whole(now["Speed camera fines"])} fines {during(p)}, {change(now["Speed camera fines"], was["Speed camera fines"])}
    a year earlier. Police caught {whole(now["drunk"])} drunk drivers, {change(now["drunk"], was["drunk"])}, and
    {whole(now["Drugs"])} drivers on drugs, {change(now["Drugs"], was["Drugs"])}.</p>
    <div class="two">
      <div>{compare(FINES, now, was, heads("Fines and decrees", p))}</div>
      <div>{compare(DRIVERS, now, was, heads("Drivers caught", p))}</div>
    </div>
    <p class="note">More fines can mean more violations, more cameras or more checks. A penalty decree is the written
    decision that sets the punishment for a more serious violation. The counts of drunk drivers and drivers on drugs leave out those who refused a test.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Fines by year</h2>
      {table(["Year", "Speed cameras", "On the spot"], yearly(("Speed camera fines", "On-the-spot fines")))}
    </div>
    <div>
      <h2>Drivers caught by year</h2>
      {table(["Year", "Drunk", "On drugs", "No license"], yearly(("drunk", "Drugs", "No licence")))}
    </div>
  </section>

  <section class="block" id="scooters">
    <h2>Electric scooter accidents, {period(s)}</h2>
    <p>Police recorded {whole(sc["Accidents"])} accidents with electric scooters and similar small electric vehicles {during(s)},
    compared with {whole(old["Accidents"])} a year earlier. In these accidents {whole(sc["Killed"])} people were killed and {whole(sc["Injured"])} injured,
    compared with {whole(old["Killed"])} and {whole(old["Injured"])}.{riders}</p>
    {table(["Period", "Accidents", "Killed", "Injured"], srows)}
  </section>

  <section class="block">
    <h2>Provinces with the most scooter accidents, {period(s)}</h2>
    {embed.visual("scooter-accidents-provinces", path, f"Electric scooter accidents by province, {period(s)}", bars(places[:10]),
                  legend=f"Accidents with electric scooters and similar vehicles, {period(s)}. The ten provinces with the most.",
                  source="Ministry of Interior (MVR), Road Police", source_url=meta["pages"]["scooters"])}
    <p class="note">Accidents with damage only are included. The people killed and injured are everyone in these accidents, not only the riders.{final}</p>
    <p class="download"><a href="/data/road-police.csv" download>Download fines and scooter accidents as CSV</a></p>
  </section>"""


def source_row(fmt_date) -> str:
    meta = json.loads(META_PATH.read_text())
    c, s = meta["pages"]["checks"], meta["pages"]["scooters"]
    return (f'<dt>Fines and scooters</dt><dd>Ministry of Interior (MVR), Road Police, monthly reports in Bulgarian on '
            f'<a href="{e(c)}">checks and penalties</a> (latest: {period(meta["latest"]["checks"])}) and '
            f'<a href="{e(s)}">accidents with electric scooters and similar vehicles</a> (latest: {period(meta["latest"]["scooters"])}). '
            f'Retrieved {fmt_date(meta["retrieved"])}.</dd>')
