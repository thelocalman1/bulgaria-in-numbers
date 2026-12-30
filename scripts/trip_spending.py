"""The part of the tourism page on what people in Bulgaria spend on trips, quarterly, from NSI
(data/nsi-trip-spending/). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT
from page_house_prices import q_long, q_short

DATA_DIR = ROOT / "data" / "nsi-trip-spending"
KINDS = {"food": "Food", "accommodation": "Accommodation", "transport": "Transport", "others": "Other"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def mn(v: float) -> str:
    return f"€{v / 1000:,.0f} million"


def before(p: str) -> str:
    return f"{int(p[:4]) - 1}{p[4:]}"


def than(new: float, old: float) -> str:
    c = round(viz.pct_change(new, old), 1)
    return "about the same as" if not c else f"{abs(c):.1f}% {'more' if c > 0 else 'less'} than"


def sentence(by: dict) -> str:
    g = lambda k, p: (r["value"] if (r := tp.at(by[(k, "BG")], p)) else None)  # noqa: E731
    p = by[("total", "BG")][-1]["period"]
    v, y = g("total", p), g("total", before(p))
    out = f"People living in Bulgaria spent {mn(v)} on tourist trips in {q_long(p)}"
    out += f", {than(v, y)} a year earlier." if y else "."
    out += f" Trips inside the country took {mn(g('home', p))} and trips abroad {mn(g('abroad', p))}."
    f = 100 * g("food", p) / v
    if f == max(100 * g(k, p) / v for k in KINDS):
        out += f" Food was the biggest expense, at {f:.0f}% of the total."
    n = int(p[-1])
    qs = [f"{p[:-1]}{i}" for i in range(1, n + 1)]
    a, b = [g("total", q) for q in qs], [g("total", before(q)) for q in qs]
    if n > 1 and None not in a + b:
        what = {2: "first half", 3: "first nine months", 4: "whole"}[n]
        out += f" Over the {what} of {p[:4]}, spending came to {mn(sum(a))}, {than(sum(a), sum(b))} in the same period of {before(p)[:4]}."
    return out


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    tot = by[("total", "BG")]
    p = tot[-1]["period"]
    title = f"Spending on tourist trips by people in Bulgaria, {q_short(tot[0]['period'])} to {q_short(p)}"
    series = [{"name": "In Bulgaria", "key": "bg", "points": by[("home", "BG")]},
              {"name": "Abroad", "key": "ea", "points": by[("abroad", "BG")]}]
    o = dict(tick_fmt=lambda v: f"{v / 1000:g}", value_fmt=lambda v: f"€{v / 1000:,.0f}m", hover_label=q_short, x_label=lambda q: q[:4] if q.endswith("Q1") else "")
    chart = line_chart(series, title, 720, 340, "wide", **o) + line_chart(series, title, 360, 280, "narrow", **o)

    def row(k, name):
        c = []
        for w in ("", "home_", "abroad_"):
            key = {"": k, "home_": "home" if k == "total" else f"home_{k}", "abroad_": "abroad" if k == "total" else f"abroad_{k}"}[w]
            now, old = tp.at(by[(key, "BG")], p)["value"], tp.at(by[(key, "BG")], before(p))
            c.append(f"<td>{now / 1000:,.1f}" + (f" ({viz.signed(viz.pct_change(now, old['value']))}%)" if old and old["value"] else "") + "</td>")
        return f'<tr><th scope="row">{e(name)}</th>{"".join(c)}</tr>'
    rows = "\n".join([row(k, n) for k, n in KINDS.items()] + [row("total", "All spending")])
    page_url = next(iter(meta["files"].values()))["page"]
    note = f" Figures for {p[:4]} are preliminary." if tot[-1]["status"] else ""
    return f"""
  <section class="block" id="trip-spending">
    <h2>What people in Bulgaria spend on trips</h2>
    <p>{e(sentence(by))}</p>
    {embed.block("trip-spending", path, title,
                 '<span class="key s-bg"></span>Trips in Bulgaria <span class="key s-ea"></span>Trips abroad'
                 '<span class="hint">Per quarter, € million, package holidays not included.</span>',
                 chart, f"NSI, expenditure on tourist trips, retrieved {fmt_date(meta['retrieved'])}", page_url)}
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">{q_short(p)}, € million (change in a year)</th><th scope="col">All trips</th><th scope="col">In Bulgaria</th><th scope="col">Abroad</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">From a household survey of people aged 15 and over. Package holidays bought from a tour operator are left out.
    Prices rise too, so higher spending does not always mean more trips.{note}</p>
    <p class="download"><a href="/data/trip-spending.csv" download>Download spending on trips as CSV</a> (thousand euro, by quarter)</p>
  </section>"""


def source_row(fmt_date) -> str:
    m = load()[1]
    n, f = next(iter(m["files"].items()))
    return (f'<dt>Spending on trips</dt><dd>National Statistical Institute (NSI), <a href="{html.escape(f["page"])}">expenditure on tourist '
            f'trips of persons aged 15 and over</a>, without tourist packages, file <a href="{html.escape(f["url"])}">{html.escape(n)}</a>. '
            f'Retrieved {fmt_date(m["retrieved"])}.</dd>')
