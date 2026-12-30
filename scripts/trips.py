"""The part of the tourism page on border crossings: trips abroad by people living in Bulgaria and
visits by foreigners, monthly, from NSI (data/nsi-trips/). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "nsi-trips"
WAYS = {"out": "Trips abroad by Bulgarian residents", "in": "Visits to Bulgaria by foreigners"}
THE = {"Netherlands": "the Netherlands", "United Kingdom": "the United Kingdom", "United States": "the United States"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def before(p: str) -> str:
    return f"{int(p[:4]) - 1}{p[4:]}"


def count(v: float) -> str:
    return f"{v / 1e6:.2f} million" if v >= 1e6 else f"{round(v, -2):,.0f}"


def top(by: dict, way: str, p: str, n: int) -> list[tuple[str, float]]:
    got = [(k[0].split(":", 1)[1], r["value"]) for k, s in by.items()
           if k[0].startswith(f"{way}:") and (r := tp.at(s, p))]
    return sorted(got, key=lambda t: -t[1])[:n]


def so_far(s: list[dict], p: str) -> float | None:
    """January to the month p, when every month is there."""
    m = [r["value"] for r in s if r["period"][:4] == p[:4] and r["period"] <= p]
    return sum(m) if len(m) == int(p[5:]) else None


def than(new: float, old: float) -> str:
    c = round(viz.pct_change(new, old), 1)
    return "about the same as" if not c else f"{abs(c):.1f}% {'more' if c > 0 else 'fewer'} than"


def sentence(by: dict, way: str) -> str:
    s = by[(way, "BG")]
    p, v = s[-1]["period"], s[-1]["value"]
    ya = tp.at(s, before(p))
    names = [f"{THE.get(n, n)} ({count(x)})" for n, x in top(by, way, p, 3)]
    first = (f"People living in Bulgaria made {count(v)} trips abroad in {month_name(p)}" if way == "out" else
             f"Foreigners made {count(v)} visits to Bulgaria in {month_name(p)}")
    out = first + (f", {than(v, ya['value'])} a year earlier" if ya else "") + "."
    out += (" They went most often to " if way == "out" else " Most came from ") + f"{names[0]}, {names[1]} and {names[2]}."
    a, b = so_far(s, p), so_far(s, before(p))
    if a and b and not p.endswith("-01"):
        out += (f" From January to {month_name(p).split()[0]} there were {count(a)} {'trips' if way == 'out' else 'visits'}, "
                f"{than(a, b)} in the same months of {before(p)[:4]}.")
    return out


def purposes(by: dict, way: str) -> str:
    p = by[(way, "BG")][-1]["period"]
    tot = by[(way, "BG")][-1]["value"]
    sh = {k: 100 * r["value"] / tot for k in ("holiday", "work", "other") if (r := tp.at(by.get((f"{way}_{k}", "BG"), []), p))}
    if len(sh) < 3:
        return ""
    what = ("of the trips abroad were holidays" if way == "out" else "of the visits were holidays")
    rest = ("visits to family and friends, and other reasons" if way == "out" else
            "visits to family and friends, passing through the country, and other reasons")
    return f"{sh['holiday']:.1f}% {what}, {sh['work']:.1f}% were for work and {sh['other']:.1f}% were for {rest}."


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    out, inn = by[("out", "BG")], by[("in", "BG")]
    p, first = out[-1]["period"], out[0]["period"]
    title = f"Trips abroad and visits from abroad, Bulgaria, {month_name(first)} to {month_name(p)}"
    series = [{"name": "Visits", "key": "bg", "points": inn}, {"name": "Trips", "key": "ea", "points": out}]
    o = dict(tick_fmt=lambda v: f"{v / 1e6:g}m", value_fmt=lambda v: f"{v:,.0f}", hover_label=month_short,
             x_label=lambda q: q[:4] if q.endswith("-01") else "")
    chart = line_chart(series, title, 720, 340, "wide", **o) + line_chart(series, title, 360, 280, "narrow", **o)
    page_url = next(iter(meta["files"].values()))["page"]

    def table(way):
        rows = "\n".join(
            f'<tr><th scope="row">{e(n)}</th><td>{v:,.0f}</td><td>'
            + (f'{viz.signed(viz.pct_change(v, y["value"]))}%' if (y := tp.at(by[(f"{way}:{n}", "BG")], before(p))) and y["value"] else "n/a")
            + "</td></tr>" for n, v in top(by, way, p, 10))
        return f"""<div class="table-wrap"><table>
      <thead><tr><th scope="col">{"Destination" if way == "out" else "Home country"}</th><th scope="col">{month_name(p)}</th><th scope="col">Change on a year earlier</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>"""
    note = (" Figures for " + p[:4] + " are preliminary.") if out[-1]["status"] else ""
    return f"""
  <section class="block" id="border">
    <h2>Trips abroad and visits from abroad</h2>
    <p>{e(sentence(by, "out"))}</p>
    <p>{e(sentence(by, "in"))}</p>
    {embed.block("trips-abroad", path, title,
                 f'<span class="key s-bg"></span>{WAYS["in"]} <span class="key s-ea"></span>{WAYS["out"]}'
                 '<span class="hint">Per month, in millions.</span>',
                 chart, f"NSI, trips abroad and arrivals of visitors, retrieved {fmt_date(meta['retrieved'])}", page_url)}
    <p class="note">These are border crossings, counted by the Interior Ministry and published by NSI. They include people
    who stay with family or only drive through, so they are far higher than the number of hotel guests above.{note}</p>
    <h3>Where people from Bulgaria go</h3>
    <p>{e(purposes(by, "out"))}</p>
    {table("out")}
    <h3>Where visitors come from</h3>
    <p>{e(purposes(by, "in"))}</p>
    {table("in")}
    <p class="download"><a href="/data/trips-and-visits.csv" download>Download trips and visits as CSV</a> (by month, country and purpose)</p>
  </section>"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    e = html.escape
    return ("<dt>Trips and visits</dt><dd>National Statistical Institute (NSI), "
            f'<a href="{e(next(iter(meta["files"].values()))["page"])}">tourism statistics</a>, from Interior Ministry records. Files: '
            + ", ".join(f'<a href="{e(f["url"])}">{e(n)}</a>' for n, f in meta["files"].items())
            + f". Retrieved {fmt_date(meta['retrieved'])}.</dd>")
