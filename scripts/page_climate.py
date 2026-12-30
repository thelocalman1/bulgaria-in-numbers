"""The business climate page: NSI's monthly business surveys, and economic sentiment and consumer
confidence across the EU. build_site passes in its shared page() wrapper. No figures are typed
here; all come from data/nsi-climate/ and data/sentiment/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data"
NSI_DIR = ROOT / "data" / "nsi-climate"
EU_DIR = ROOT / "data" / "sentiment"
PATH = "/business-climate/"
TOTAL = "total"
SECTORS = {"industry": "Industry", "construction": "Construction", "retail": "Retail trade", "services": "Services"}
OBSTACLES = {
    "uncertainty": "Uncertain economic environment", "labor": "Shortage of workers",
    "competition": "Competition in the sector", "material_costs": "Cost of materials",
    "demand": "Too little demand", "demand_home": "Too little demand at home",
    "demand_abroad": "Too little demand abroad", "laws": "Weak economic legislation",
    "weather": "Bad weather", "finance": "Financial problems", "imports": "Competing imports",
    "supply": "Too little supply", "materials": "Shortage of materials or equipment",
    "space": "Shortage of space", "energy": "Shortage of energy"}
LINE = {k: v.lower() for k, v in OBSTACLES.items()}


def available() -> bool:
    return (NSI_DIR / "meta.json").exists() and (EU_DIR / "meta.json").exists()


def load():
    by, meta = tp.read(NSI_DIR)
    eu, eu_meta = tp.read(EU_DIR)
    return by, meta, eu, eu_meta


def num(v: float) -> str:
    """One decimal, with a real minus sign."""
    return f"{round(v, 1) + 0:.1f}".replace("-", "\u2212")


def back(period: str, months: int) -> str:
    n = int(period[:4]) * 12 + int(period[5:]) - 1 - months
    return f"{n // 12}-{n % 12 + 1:02d}"


def moved(new: float, old: float) -> str:
    d = round(new - old, 1)
    return "unchanged from" if not d else f"{'up' if d > 0 else 'down'} from"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(TOTAL, "BG")]
    cur, p = bg[-1], bg[-1]["period"]
    prev, ya = tp.at(bg, back(p, 1)), tp.at(bg, back(p, 12))
    lead = f"Bulgaria's business climate indicator stood at {num(cur['value'])}% in {month_name(p)}"
    if prev:
        lead += (f", unchanged from {month_name(prev['period'])}" if moved(cur["value"], prev["value"]).startswith("un")
                 else f", {moved(cur['value'], prev['value'])} {num(prev['value'])}% in {month_name(prev['period'])}")
    lead += "."
    rest = []
    if ya:
        rest.append(f"A year earlier it was {num(ya['value'])}%.")
    low = min(bg, key=lambda r: r["value"])
    if low["period"] == p and len(bg) > 12:
        rest.append(f"This is the lowest reading since at least {month_name(bg[0]['period'])}, where our data starts.")
    have = {k: r for k in SECTORS if (r := tp.at(by.get((k, "BG"), []), p))}
    if len(have) == len(SECTORS):
        o = sorted(have, key=lambda k: have[k]["value"])
        rest.append(f"Of the four sectors surveyed, managers in {SECTORS[o[-1]].lower()} are the most positive "
                    f"({num(have[o[-1]]['value'])}%) and those in {SECTORS[o[0]].lower()} the least "
                    f"({num(have[o[0]]['value'])}%).")
    return lead, rest


def top_obstacles(by: dict, sector: str, p: str, n: int = 2) -> list[tuple[str, float]]:
    got = [(k, r["value"]) for k in OBSTACLES if (r := tp.at(by.get((f"{sector}:{k}", "BG"), []), p))]
    return sorted(got, key=lambda t: -t[1])[:n]


def obstacles_text(by: dict, p: str) -> str:
    first = {s: t[0] for s in SECTORS if (t := top_obstacles(by, s, p, 1))}
    if len(first) == len(SECTORS) and len({k for k, _v in first.values()}) == 1:
        k = next(iter(first.values()))[0]
        vals = [v for _k, v in first.values()]
        out = (f"The complaint heard most often in all four sectors is the {LINE[k]}, named by "
               f"{num(min(vals))}% to {num(max(vals))}% of companies.")
    else:
        out = "The most common complaint is " + "; ".join(
            f"{LINE[k]} in {SECTORS[s].lower()} ({num(v)}%)" for s, (k, v) in first.items()) + "."
    lab = {s: r["value"] for s in SECTORS if (r := tp.at(by.get((f"{s}:labor", "BG"), []), p))}
    if lab:
        s = max(lab, key=lab.get)
        out += f" A shortage of workers is felt most in {SECTORS[s].lower()}, where {num(lab[s])}% of companies report it."
    return out


def eu_text(eu: dict) -> str:
    bg = eu[("sentiment", "BG")]
    p, v = bg[-1]["period"], bg[-1]["value"]
    u = tp.at(eu.get(("sentiment", tp.EU), []), p)
    out = (f"In {month_name(p)}, economic sentiment in Bulgaria was {num(v)}, "
           f"{'below' if v < 100 else 'above'} the long-term average of 100")
    out += f". In the EU it was {num(u['value'])}." if u else "."
    pl = tp.place(eu, "sentiment", p)
    if pl:
        out += f" Bulgaria's reading was {pl}."
    return out


def consumers_text(eu: dict) -> str:
    bg = eu[("consumers", "BG")]
    p, v = bg[-1]["period"], bg[-1]["value"]
    u, ya = tp.at(eu.get(("consumers", tp.EU), []), p), tp.at(bg, back(p, 12))
    out = (f"Consumer confidence in Bulgaria was {num(v)} in {month_name(p)}"
           + (f", against {num(u['value'])} in the EU" if u else "") + ".")
    if ya:
        out += f" A year earlier it was {num(ya['value'])}."
    pl = tp.rank_phrase(eu, "consumers", p, "lowest")
    if pl:
        out += f" It is {pl}."
    return out + (" The figure is the share of hopeful answers minus the share of gloomy ones, so a number below zero "
                  "means that the pessimists outnumber the optimists.")


def capacity_text(eu: dict) -> str:
    bg = eu.get(("capacity", "BG"))
    if not bg:
        return ""
    p, v = bg[-1]["period"], bg[-1]["value"]
    u = tp.at(eu.get(("capacity", tp.EU), []), p)
    q = f"the {['first', 'second', 'third', 'fourth'][int(p[-1]) - 1]} quarter of {p[:4]}"
    return (f"Factories in Bulgaria were using {num(v)}% of their capacity in {q}"
            + (f", against {num(u['value'])}% across the EU." if u else "."))


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta, eu, eu_meta = load()
    e = html.escape
    bg = by[(TOTAL, "BG")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    got = fmt_date(meta["retrieved"])
    start = bg[0]["period"]
    nsi_page = meta["files"]["Obsht_BKlimat_en.xlsx"]["page"]
    src = f"NSI, business surveys, retrieved {got}"

    def year(q):
        return q[:4] if q.endswith("-01") else ""

    def pc(v):
        return num(v) + "%"
    title = f"Business climate in Bulgaria, {month_name(start)} to {month_name(p)}"
    opts = dict(tick_fmt=lambda v: f"{v:g}%".replace("-", "\u2212"), value_fmt=pc, hover_label=month_short, x_label=year)
    series = [{"name": "Bulgaria", "key": "bg", "points": bg}]
    chart = line_chart(series, title, 720, 320, "wide", **opts) + line_chart(series, title, 360, 260, "narrow", **opts)

    def cell(key, q, fmt=pc):
        r = tp.at(by.get((key, "BG"), []), q)
        return fmt(r["value"]) if r else "n/a"
    srows = "\n".join(
        f'<tr><th scope="row">{e(n)}</th><td>{cell(k, p)}</td><td>{cell(k, back(p, 1))}</td><td>{cell(k, back(p, 12))}</td></tr>'
        for k, n in [(TOTAL, "All four sectors"), *SECTORS.items()])

    def worst(k):
        return max((r["value"] for s in SECTORS if (r := tp.at(by.get((f"{s}:{k}", "BG"), []), p))), default=-1)

    def ob(s, k):
        r = tp.at(by.get((f"{s}:{k}", "BG"), []), p)
        return pc(r["value"]) if r else "not asked"
    orows = "\n".join(
        f'<tr><th scope="row">{e(OBSTACLES[k])}</th>' + "".join(f"<td>{ob(s, k)}</td>" for s in SECTORS) + "</tr>"
        for k in sorted(OBSTACLES, key=lambda k: -worst(k)) if worst(k) >= 0)
    prows = "\n".join(
        f'<tr><th scope="row">{e(n)}</th><td>{cell(k + "_prices", p, num)}</td><td>{cell(k + "_prices", back(p, 12), num)}</td>'
        f'<td>{cell(k + "_jobs", p, num)}</td><td>{cell(k + "_jobs", back(p, 12), num)}</td></tr>'
        for k, n in SECTORS.items())
    mrows = "\n".join(
        f'<tr><th scope="row">{month_name(r["period"])}</th><td>{pc(r["value"])}</td>'
        + "".join(f'<td>{cell(k, r["period"])}</td>' for k in SECTORS) + "</tr>" for r in reversed(bg[-24:]))

    def esrc(key):
        return f"Eurostat, dataset {eu_meta['series'][key]['dataset']}, retrieved {fmt_date(eu_meta['retrieved'])}"

    def eurl(key):
        return tp.BROWSER.format(eu_meta["series"][key]["dataset"])
    ep = eu[("sentiment", "BG")][-1]["period"]
    es0 = eu[("sentiment", "BG")][0]["period"]
    cp, cs0 = eu[("consumers", "BG")][-1]["period"], eu[("consumers", "BG")][0]["period"]
    etitle = f"Economic sentiment, Bulgaria and EU, {month_short(es0)} to {month_short(ep)}"
    ctitle = f"Consumer confidence, Bulgaria and EU, {month_short(cs0)} to {month_short(cp)}"

    def tick(v):
        return f"{v:g}".replace("-", "\u2212")
    trend = viz.trend([], [r["value"] for r in bg[-24:]], caption=f"{month_short(bg[-24:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("climate")}
  <h1>Business climate in Bulgaria</h1>
  <section class="hero">
    {embed.headline("business-climate-headline", PATH, "Business climate in Bulgaria", f"""
      <span class="num">{pc(cur['value'])}</span>
      <span class="num-label">Business climate indicator, {month_name(p)}</span>
      {trend}""",
                    like="business-climate")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month since {month_name(start)}</h2>
    {embed.block("business-climate", PATH, title, '<span class="key s-bg"></span>Business climate, industry, construction, retail trade and services together',
                 chart, src, nsi_page)}
    <p class="note">The higher the figure, the more managers see business as good and expect it to improve. Above zero, positive answers outnumber negative ones.</p>
  </section>

  <section class="block">
    <h2>The four sectors</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Business climate</th><th scope="col">{month_name(p)}</th><th scope="col">{month_name(back(p, 1))}</th><th scope="col">{month_name(back(p, 12))}</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table></div>
  </section>

  <section class="block">
    <h2>What holds companies back</h2>
    <p>{e(obstacles_text(by, p))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Share of companies, {month_name(p)}</th>{"".join(f'<th scope="col">{e(n)}</th>' for n in SECTORS.values())}</tr></thead>
      <tbody>
{orows}
      </tbody>
    </table></div>
    <p class="note">Companies can name more than one obstacle. The list of answers differs from sector to sector.</p>
  </section>

  <section class="block">
    <h2>Prices and jobs over the next three months</h2>
    <p>Managers also say whether they expect their selling prices and their number of staff to go up or down. The figures are the share expecting a rise minus the share expecting a fall.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Sector</th><th scope="col">Selling prices, {month_short(p)}</th><th scope="col">Selling prices, {month_short(back(p, 12))}</th><th scope="col">Jobs, {month_short(p)}</th><th scope="col">Jobs, {month_short(back(p, 12))}</th></tr></thead>
      <tbody>
{prows}
      </tbody>
    </table></div>
  </section>

  <section class="block">
    <h2>Economic sentiment, Bulgaria and the EU</h2>
    <p>{e(eu_text(eu))}</p>
    {embed.block("economic-sentiment", PATH, etitle, tp.legend(hint="Long-term average = 100."),
                 tp.bg_eu_chart(eu, "sentiment", etitle, num, tick_fmt=tick, hover_label=month_short), esrc("sentiment"), eurl("sentiment"))}
    <p class="note">This indicator combines the answers of managers in industry, services, retail trade and construction with those of consumers. The questions are the same in every EU country.</p>
  </section>
{tp.ranking_block(eu, "sentiment", ep, f"Economic sentiment across the EU, {month_name(ep)}", "Countries are listed from the highest reading to the lowest. Each is compared with its own long-term average of 100.", num, f"Economic sentiment indicator, {month_name(ep)}. Long-term average = 100.",
                  slug="economic-sentiment-eu", path=PATH, title=f"Economic sentiment across the EU, {month_name(ep)}", source=esrc("sentiment"), when=month_name(ep))}

  <section class="block">
    <h2>Consumer confidence</h2>
    <p>{e(consumers_text(eu))}</p>
    {embed.block("consumer-confidence", PATH, ctitle, tp.legend(hint="Hopeful answers minus gloomy ones, percentage points."),
                 tp.bg_eu_chart(eu, "consumers", ctitle, num, tick_fmt=tick, hover_label=month_short), esrc("consumers"), eurl("consumers"))}
  </section>

  <section class="block two">
    <div>
      <h2>How the business climate is measured</h2>
      <p>Every month the National Statistical Institute asks managers in industry, construction,
      retail trade and services how they judge their company's business now and what they expect over
      the next six months. The indicator combines the balances of the two answers: the share who say
      good or improving, minus the share who say bad or worsening. It records opinions, not sales or output.</p>
    </div>
    <div>
      <h2>How busy the factories are</h2>
      <p>{e(capacity_text(eu))} What they actually produce is on the
      <a href="/industrial-production/">industrial production</a> page, and what they charge is on the
      <a href="/producer-prices/">producer prices</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>The latest months</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">All four sectors</th>{"".join(f'<th scope="col">{e(n)}</th>' for n in SECTORS.values())}</tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/business-climate.csv" download>Download the NSI surveys as CSV</a> &middot; <a href="/data/economic-sentiment.csv" download>Download sentiment and consumer confidence as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Business climate</dt><dd>National Statistical Institute (NSI), <a href="{e(nsi_page)}">business surveys</a>. Files: {", ".join(f'<a href="{e(f["url"])}">{e(n)}</a>' for n, f in meta["files"].items())}</dd>
      {tp.source_rows(eu_meta, fmt_date, {"sentiment": "Economic sentiment", "consumers": "Consumer confidence", "capacity": "Use of factory capacity"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by NSI and Eurostat;
    rankings and comparisons over time are our calculation.</p>
  </section>
{tp.reuse().replace("The underlying data is", "Business survey data from NSI. The EU data is")}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": "", "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": "NSI, business surveys", "url": nsi_page, "retrieved": meta["retrieved"]}}
    return page(f"Business climate in Bulgaria: {pc(cur['value'])} in {month_name(p)}", lead, PATH, body), summary
