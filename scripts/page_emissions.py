"""The climate and emissions page: greenhouse gases, hot and cold weather, and the cost of extreme weather.
build_site passes in its shared page() wrapper. No figures are typed here; every number comes from
data/emissions/ (Eurostat)."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "emissions"
PATH = "/climate-and-emissions/"
SECTORS = {"energy": "Power plants, heating plants and refineries", "transport": "Transport",
           "farming": "Farming", "processes": "Industrial processes, such as making cement",
           "factories": "Fuel burned in factories and construction", "waste": "Waste",
           "buildings": "Fuel burned in homes, offices and farms"}
OTHER = "Everything else, such as gas leaks and coal mines"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    by, meta = tp.read(DATA_DIR)
    # The newest year per person is an early estimate (p) until the full inventory is out.
    for k in [k for k in by if k[0] == "per_head"]:
        by[k] = [r for r in by[k] if "p" not in r["status"]]
    for g in ("BG", tp.EU):
        s = by.get(("total", g), [])
        if s:
            by[("index", g)] = [{**r, "value": 100 * r["value"] / s[0]["value"]} for r in s]
    return by, meta


def mt(v: float) -> str:
    return f"{v:.1f} million"


def moved(new: float, old: float) -> str:
    c = round(viz.pct_change(new, old), 1)
    return "about the same as" if not c else f"{abs(c):.1f}% {'more' if c > 0 else 'less'} than"


def sentences(by: dict) -> tuple[str, list[str]]:
    s = by[("total", "BG")]
    cur, first = s[-1], s[0]
    prev = tp.at(s, str(int(cur["period"]) - 1))
    lead = (f"Bulgaria released {mt(cur['value'])} metric tons of greenhouse gases in {cur['period']}, "
            f"{moved(cur['value'], first['value'])} in {first['period']}.")
    rest = []
    e = by.get(("total", tp.EU), [])
    a, b = tp.at(e, cur["period"]), tp.at(e, first["period"])
    if a and b:
        c = viz.pct_change(a["value"], b["value"])
        rest.append(f"Across the EU, emissions {'fell' if c < 0 else 'rose'} {abs(c):.1f}% over the same years.")
    if prev:
        rest.append(f"Bulgaria's total was {moved(cur['value'], prev['value'])} the year before.")
    if cur["value"] <= min(r["value"] for r in s):
        rest.append(f"It is the lowest since the records begin in {first['period']}.")
    return lead, rest


def person_text(by: dict) -> str:
    c = by[("per_head", "BG")][-1]
    pl = tp.place(by, "per_head", c["period"])
    return (f"That comes to {c['value']:.1f} metric tons for each person in Bulgaria in {c['period']}"
            + (f", {pl}." if pl else "."))


def sector_rows(by: dict) -> tuple[list[tuple], str]:
    """(name, tons, share, share in the EU, change since the first year), biggest first."""
    tot = by[("total", "BG")]
    p, p0 = tot[-1]["period"], tot[0]["period"]
    eu = tp.at(by[("total", tp.EU)], p)["value"]
    vals = {k: [tp.at(by[(k, g)], q)["value"] for g, q in (("BG", p), (tp.EU, p), ("BG", p0))] for k in SECTORS}
    rows = [(n, vals[k][0], 100 * vals[k][0] / tot[-1]["value"], 100 * vals[k][1] / eu,
             viz.pct_change(vals[k][0], vals[k][2])) for k, n in SECTORS.items()]
    rows.sort(key=lambda r: -r[1])
    left = [t - sum(v[i] for v in vals.values()) for i, t in enumerate((tot[-1]["value"], eu, tot[0]["value"]))]
    rows.append((OTHER, left[0], 100 * left[0] / tot[-1]["value"], 100 * left[1] / eu, viz.pct_change(left[0], left[2])))
    return rows, p


def sector_text(by: dict) -> str:
    rows, p = sector_rows(by)
    a, b = rows[0], rows[1]
    low = lambda n: n[0].lower() + n[1:]  # noqa: E731
    out = (f"In {p}, {low(a[0])} released {a[2]:.0f}% of Bulgaria's greenhouse gases and {low(b[0])} {b[2]:.0f}%.")
    up = [low(r[0]) for r in rows[:-1] if r[4] > 0]
    first = by[("total", "BG")][0]["period"]
    if len(up) == 1:
        t = next(r for r in rows if low(r[0]) == up[0])
        out += f" {t[0]} is the only source on the list that has grown since {first}, by {t[4]:.0f}%."
    land = by.get(("land", "BG"))
    if land and land[-1]["value"] < 0:
        out += (f" Forests and other land took in {-land[-1]['value']:.1f} million metric tons in {land[-1]['period']}. "
                "That is not subtracted from the totals on this page.")
    return out


def mean(s: list[dict], years: list[str]) -> float | None:
    v = [r["value"] for r in s if r["period"] in years]
    return sum(v) / len(v) if len(v) == len(years) else None


def heat_text(by: dict) -> str:
    c, h = by[("cooling", "BG")], by[("heating", "BG")]
    p, p0 = int(c[-1]["period"]), int(c[0]["period"])
    new, old = [str(y) for y in range(p - 9, p + 1)], [str(y) for y in range(p0, p0 + 10)]
    a, b, x, y = mean(c, new), mean(c, old), mean(h, new), mean(h, old)
    top = max(c, key=lambda r: r["value"])
    out = (f"Bulgaria had {c[-1]['value']:.0f} cooling degree days in {p}. "
           f"The highest figure since {p0} was {top['value']:.0f}, in {top['period']}.")
    if None not in (a, b, x, y):
        out += (f" The average for {new[0]} to {new[-1]} was {a:.0f} a year, against {b:.0f} in {old[0]} to {old[-1]}. "
                f"Over the same time, heating degree days {'fell' if x < y else 'rose'} from {y:,.0f} to {x:,.0f}.")
    return out


def losses_text(by: dict) -> str:
    s = by[("losses", "BG")]
    big = sorted(s, key=lambda r: -r["value"])[:4]
    tot = sum(r["value"] for r in s)
    yrs = sorted(r["period"] for r in big)
    out = (f"Extreme weather cost Bulgaria about €{s[-1]['value']:,.0f} million in {s[-1]['period']}. From {s[0]['period']} to "
           f"{s[-1]['period']} the damage came to about €{tot / 1000:.1f} billion, and {100 * sum(r['value'] for r in big) / tot:.0f}% "
           f"of it fell in just four years: {', '.join(yrs[:-1])} and {yrs[-1]}.")
    h, u = by[("losses_head", "BG")][-1], tp.at(by.get(("losses_head", tp.EU), []), by[("losses_head", "BG")][-1]["period"])
    if u:
        out += (f" Averaged over thirty years, the damage was €{h['value']:.0f} a year for each person in Bulgaria, "
                f"against €{u['value']:.0f} across the EU.")
    return out


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    s = by[("total", "BG")]
    cur, p, p0 = s[-1], s[-1]["period"], s[0]["period"]
    lead, rest = sentences(by)
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])

    def change(v):
        return viz.signed(v) + "%"
    title = f"Greenhouse gas emissions, Bulgaria and EU, {p0} to {p} ({p0} = 100)"
    ctitle = f"Cooling degree days, Bulgaria and EU, {by[('cooling', 'BG')][0]['period']} to {by[('cooling', 'BG')][-1]['period']}"
    rows, _p = sector_rows(by)
    srows = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{v:.1f}</td><td>{sh:.0f}%</td><td>{eu:.0f}%</td><td>{change(c)}</td></tr>'
                      for n, v, sh, eu, c in rows)
    pp = by[("per_head", "BG")][-1]["period"]
    per = {r["period"]: r["value"] for r in by[("per_head", "BG")]}
    cd, hd, lo = ({r["period"]: r["value"] for r in by[(k, "BG")]} for k in ("cooling", "heating", "losses"))
    years = sorted(set(cd) | {r["period"] for r in s}, reverse=True)[:20]
    tv = {r["period"]: r["value"] for r in s}

    def cell(d, y, f):
        return f"<td>{f.format(d[y])}</td>" if y in d else "<td>not yet</td>"
    yrows = "\n".join(f'<tr><th scope="row">{y}</th>{cell(tv, y, "{:.1f}")}{cell(per, y, "{:.1f}")}{cell(cd, y, "{:.0f}")}'
                      f'{cell(hd, y, "{:,.0f}")}{cell(lo, y, "{:,.0f}")}</tr>' for y in years)
    prev = tp.at(s, str(int(p) - 1))
    chips = [viz.chip(viz.pct_change(cur["value"], s[0]["value"]), f"{change(viz.pct_change(cur['value'], s[0]['value']))} since {p0}")]
    if prev:
        chips.append(viz.chip(viz.pct_change(cur["value"], prev["value"]), f"{change(viz.pct_change(cur['value'], prev['value']))} in a year"))
    trend = viz.trend(chips, [r["value"] for r in s], caption=f"Million metric tons a year, {p0} to {p}")
    body = f"""
<article class="indicator">
  {nav.kicker("emissions")}
  <h1>Climate and emissions in Bulgaria</h1>
  <section class="hero">
    {embed.headline("emissions-headline", PATH, "Climate and emissions in Bulgaria", f"""
      <span class="num">{cur['value']:.1f}</span>
      <span class="num-label">Million metric tons of greenhouse gases, {p}{tp.est(cur)}</span>
      {trend}""", source=src("total"), source_url=url("total"))}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
      <p>{e(person_text(by))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Emissions since {p0}, Bulgaria and the EU</h2>
    {embed.block("emissions", PATH, title, tp.legend(hint=f"{p0} = 100. Without land use and forests."),
                 tp.bg_eu_chart(by, "index", title, lambda v: f"{v:.0f}", every=5, floor_zero=True), src("total"), url("total"))}
    <p class="note">Much of Bulgaria's drop came in the 1990s, when heavy industry shrank after the end of communism.</p>
  </section>

  <section class="block">
    <h2>Where the emissions come from</h2>
    <p>{e(sector_text(by))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Source, {p}</th><th scope="col">Million metric tons</th><th scope="col">Share in Bulgaria</th><th scope="col">Share in the EU</th><th scope="col">Bulgaria, change since {p0}</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table></div>
  </section>
{tp.ranking_block(by, "per_head", pp, f"Emissions per person across the EU, {pp}", "Countries are listed from the highest emissions per person to the lowest.", lambda v: f"{v:.1f} t", f"Metric tons of greenhouse gases per person, {pp}, without land use and forests.",
                  slug="emissions-eu", path=PATH, title=f"Greenhouse gas emissions per person across the EU, {pp}", source=src("per_head"))}

  <section class="block">
    <h2>Hotter summers, milder winters</h2>
    <p>{e(heat_text(by))}</p>
    {embed.block("cooling-degree-days", PATH, ctitle, tp.legend(hint="Higher means more hot days, or hotter ones."),
                 tp.bg_eu_chart(by, "cooling", ctitle, lambda v: f"{v:.0f}", every=5, floor_zero=True), src("cooling"), url("cooling"))}
    <p class="note">Degree days show how much heating or cooling buildings need. For every day with an average of 24°C or more,
    the degrees above 21°C are added up as cooling degree days. For every day with an average of 15°C or less, the degrees below
    18°C are added up as heating degree days.</p>
  </section>

  <section class="block">
    <h2>What extreme weather costs</h2>
    <p>{e(losses_text(by))}</p>
    <p class="note">Losses from storms, floods, landslides, heat, cold, drought and wildfires, at constant prices. They are estimates,
    and small events are often missing.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What is counted</h2>
      <p>The total covers carbon dioxide, methane, nitrous oxide and fluorinated gases released inside
      Bulgaria. Gases other than carbon dioxide are converted by how strongly they warm the air. International flights
      and shipping, and goods made abroad, are not included.</p>
    </div>
    <div>
      <h2>Why the figures are late</h2>
      <p>Each country sends its full emissions inventory to the EU and the United Nations once a year,
      more than a year after the period it covers. Figures for earlier years are recalculated each time, so they can change a little.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Emissions, million metric tons</th><th scope="col">Per person, metric tons</th><th scope="col">Cooling degree days</th><th scope="col">Heating degree days</th><th scope="col">Weather losses, € million</th></tr></thead>
      <tbody>
{yrows}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/climate-and-emissions.csv" download>Download all figures as CSV</a> (from 1980, all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union. Emissions and weather losses come from the European Environment Agency, degree days from the European Commission's Joint Research Centre.</dd>
      {tp.source_rows(meta, fmt_date, {"total": "Emissions", "per_head": "Emissions per person", "cooling": "Cooling degree days", "heating": "Heating degree days", "losses": "Weather losses"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. Shares, changes and averages over several years are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series']['total']['dataset']}", "url": url("total"),
                          "retrieved": meta["retrieved"]}}
    return page(f"Climate and emissions in Bulgaria: {cur['value']:.1f} million metric tons in {p}", lead, PATH, body), summary
