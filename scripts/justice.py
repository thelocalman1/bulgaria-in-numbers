"""The part of the crime page on courts, convicted people and children, from NSI
(data/justice/, fetch_justice.py). No figures are typed here."""
from __future__ import annotations

import csv
import html
import json

import embed
import viz
from chart import line_chart
from common import ROOT
from fetch_justice import AGES, OFFENCES
from road_report import share, table, whole

DATA_DIR = ROOT / "data" / "justice"
# Our wording for NSI's results in court.
OUTCOME_NAMES = {"Effective sentence": "Sentence to be served", "Conditional sentence": "Suspended sentence",
                 "Release from penalty": "Released from punishment, usually with a fine instead",
                 "Acquittal sentence": "Acquitted", "Suspension": "Case closed without a verdict"}
PENALTY_ROWS = [("Prison, up to 6 months", ["Up to 6 months"]), ("Prison, 6 months to 1 year", ["From 6 months to 1 year"]),
                ("Prison, 1 to 3 years", ["From 1 to 3 years"]),
                ("Prison, 3 to 10 years", ["From 3 to 4 years", "From 4 to 5 years", "From 5 to 10 years"]),
                ("Prison, 10 to 30 years", ["From 10 to 15 years", "From 15 to 20 years", "From 20 to 30 years"]),
                ("Life in prison", ["Life imprisonment", "Life imprisonment without parole"]),
                ("Probation", ["Probation"]), ("Fine", ["Fine"]), ("Other", ["Others"])]
e = html.escape


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load() -> tuple[dict, dict]:
    """({(table, key): {year: value}}, meta)"""
    by: dict = {}
    with (DATA_DIR / "justice.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            by.setdefault((r["table"], r["key"]), {})[r["year"]] = float(r["value"])
    return by, json.loads((DATA_DIR / "meta.json").read_text())


def sentence(by: dict) -> str:
    c = by[("convicted", "Total")]
    y, first = max(c), min(c)
    prev = str(int(y) - 1)
    ch = viz.pct_change(c[y], c[prev])
    out = f"Courts in Bulgaria convicted and punished {whole(c[y])} people in {y}, "
    out += f"{abs(ch):.1f}% {'fewer' if ch < 0 else 'more'} than in {prev}." if round(ch, 1) else f"about as many as in {prev}."
    ch = viz.pct_change(c[y], c[first])
    return out + f" In {first} the number was {whole(c[first])}."


def sections(path: str, fmt_date) -> str:
    by, meta = load()
    c = by[("convicted", "Total")]
    y, first = max(c), min(c)
    prev = str(int(y) - 1)
    source = f"NSI, crimes, accused and convicted persons, retrieved {fmt_date(meta['retrieved'])}"
    title = f"People convicted of a crime in Bulgaria, {first} to {y}"
    s = [{"name": "People convicted", "key": "bg", "points": [{"period": q, "value": v, "status": ""} for q, v in sorted(c.items())]}]
    o = dict(tick_fmt=lambda v: f"{v / 1000:g}k", value_fmt=whole, hover_label=str, x_label=lambda q: q if int(q) % 2 else "")
    chart = line_chart(s, title, 720, 340, "wide", **o) + line_chart(s, title, 360, 280, "narrow", **{
        **o, "x_label": lambda q: q if (int(q) - int(first)) % 4 == 0 else ""})
    rate = by[("convicted", "Per 100,000")]
    men = by[("convicted", "Men")]

    oc = {k: by[("outcome", k)] for k in OUTCOME_NAMES}
    tot = by[("outcome", "Total")]
    oy = max(tot)
    op = str(int(oy) - 1)
    outcomes = table(["Result", oy, f"Share, {oy}", op],
                     [[OUTCOME_NAMES[k], whole(v[oy]), share(v[oy], tot[oy]), whole(v[op])]
                      for k, v in sorted(oc.items(), key=lambda x: -x[1][oy])] + [["All crimes tried", whole(tot[oy]), "100%", whole(tot[op])]])

    off = {k: by[("offence", k)] for k in OFFENCES if k != "Total"}
    order = sorted(off, key=lambda k: -off[k].get(y, 0))
    offences = table(["Crime", first, prev, y, f"Share, {y}"],
                     [[k, *(whole(off[k][q]) if q in off[k] else "n/a" for q in (first, prev, y)),
                       f"{100 * off[k].get(y, 0) / c[y]:.1f}%"] for k in order])

    pen = lambda ks: sum(by.get(("penalty", k), {}).get(y, 0) for k in ks)  # noqa: E731
    penalties = table(["Punishment", "People", "Share"], [[n, whole(pen(ks)), f"{100 * pen(ks) / c[y]:.1f}%"] for n, ks in PENALTY_ROWS])

    age = lambda who, a: by[("age", f"{who} {a}")][y]  # noqa: E731
    ages = table(["Age", "Men", "Women"], [[a.replace("-", " to "), whole(age("Men", a)), whole(age("Women", a))] for a in AGES])

    kids = [("On file", ("children registered", "Total")), ("Crimes", ("children acts", "Crimes")),
            ("Convicted", ("convicted 14-17", "Total")), ("Victims", ("children victims", "Total"))]
    kid_years = sorted(by[kids[0][1]], reverse=True)[:8]
    children = table(["Year", *(n for n, _k in kids)],
                     [[q, *(whole(by[k][q]) if q in by[k] else "n/a" for _n, k in kids)] for q in kid_years])
    ky = kid_years[0]
    acts = by[("children acts", "Crimes")][ky]
    theft = by[("children acts", "Theft")][ky]
    vy = max(by[kids[3][1]])
    late = f" NSI's figures on child victims run to {vy}." if vy < ky else ""
    drug = off["Drug crimes"]
    return f"""
  <section class="block" id="courts">
    <h2>People convicted in court since {first}</h2>
    <p>{e(sentence(by))} The {y} figure comes to {whole(rate[y])} for every 100,000 people aged 14 and
    over, and {share(men[y], c[y])} of those convicted were men.</p>
    {embed.block("people-convicted", path, title, '<span class="key s-bg"></span>People convicted<span class="hint">People convicted and given a punishment, by year.</span>', chart, source, meta["files"]["JST_3.6_en.xlsx"]["page"])}
    <p class="note">A case often reaches a verdict years after the crime, so these figures do not match the crimes the police registered in the same year.</p>
  </section>

  <section class="block">
    <h2>What people were convicted of, {y}</h2>
    <p>{e(order[0])} were the largest group, with {whole(off[order[0]][y])} people. Convictions for drug crimes went from
    {whole(drug[first])} in {first} to {whole(drug[y])} in {y}, and for theft from {whole(off["Theft"][first])} to {whole(off["Theft"][y])}.</p>
    {offences}
    <p class="note">A selection of crimes, so the rows do not add up to the total. Traffic and transport crimes (Articles 340 to 345a of the
    Penal Code) include driving drunk, on drugs or without a license, and causing a deadly crash. A person convicted of several crimes is counted once, under the most serious one.</p>
  </section>

  <section class="block two">
    <div>
      <h2>How cases ended, {oy}</h2>
      <p>Courts finished cases about {whole(tot[oy])} crimes in {oy}. {share(oc["Conditional sentence"][oy], tot[oy])} ended with a suspended
      sentence and {share(oc["Effective sentence"][oy], tot[oy])} with one to be served.</p>
      {outcomes}
    </div>
    <div>
      <h2>Punishments, {y}</h2>
      <p>Prison terms here include the suspended ones, which are served only if the person commits another crime within a set period.</p>
      {penalties}
    </div>
  </section>

  <section class="block">
    <h2>Convicted people by age, {y}</h2>
    {ages}
  </section>

  <section class="block" id="children">
    <h2>Children and crime</h2>
    <p>The police recorded {whole(acts)} crimes committed by children aged 8 to 17 in {ky}, and {share(theft, acts)} of them were thefts.
    Children can be taken to court from the age of 14.{late}</p>
    {children}
    <p class="note">On file: children aged 8 to 17 on the books of the police's child units (child pedagogical rooms). Crimes: what was recorded for them.
    Convicted: people aged 14 to 17 convicted in court. Victims: children aged 8 to 17 who were victims of a crime.</p>
    <p class="download"><a href="/data/courts-and-convictions-nsi.csv" download>Download courts, convictions and children as CSV</a></p>
  </section>"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    files = ", ".join(f'<a href="{e(f["page"])}">{e(name)}</a>' for name, f in meta["files"].items())
    return (f'<dt>Courts and children</dt><dd>NSI, <a href="{e(meta["page"])}">justice and crime</a>, files {files}. '
            f'Latest year: {meta["latest"]}. Retrieved {fmt_date(meta["retrieved"])}.</dd>')
