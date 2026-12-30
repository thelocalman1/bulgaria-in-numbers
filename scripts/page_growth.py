"""The economic growth page: quarterly GDP and employment. build_site passes in its shared
page() wrapper. No figures are typed here; every number comes from data/growth/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT
from page_house_prices import q_long, q_short, signed

DATA_DIR = ROOT / "data" / "growth"
PATH = "/economic-growth/"
YOY, QOQ, MEUR, JOBS, JOBS_THS = "gdp_yoy", "gdp_qoq", "gdp_meur", "employment_yoy", "employment_ths"
INDEX = "gdp_index"
BASE = "2006"   # the last year before Bulgaria and Romania joined the EU
CHART_SINCE = "2005-Q1"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def moved(v: float, up: str, down: str, same: str) -> str:
    """'grew 0.6%' / 'shrank 0.6%' / 'did not change', judged on the value as shown."""
    v = round(v, 1)
    return f"{up} {v:.1f}%" if v > 0 else f"{down} {-v:.1f}%" if v < 0 else same


def sentences(by: dict) -> tuple[str, list[str]]:
    cur = by[(YOY, "BG")][-1]
    p, v = cur["period"], round(cur["value"], 1)
    size = f"{v:.1f}% larger" if v > 0 else f"{-v:.1f}% smaller" if v < 0 else "the same size"
    than = "than" if v else "as"
    lead = (f"Bulgaria's economy was {size} in {q_long(p)} {than} a year earlier, once price changes are "
            f"taken out, according to {'provisional ' if 'p' in cur['status'] else ''}figures from Eurostat.")
    rest = []
    eu = tp.at(by.get((YOY, tp.EU), []), p)
    if eu:
        rest.append(f"The EU economy {moved(eu['value'], 'grew', 'shrank', 'did not grow')} over the same year.")
    ph = tp.place(by, YOY, p)
    if ph:
        rest.append(f"Bulgaria's growth rate was {ph}.")
    q = tp.at(by.get((QOQ, "BG"), []), p)
    if q:
        rest.append(f"Compared with the previous quarter, the economy "
                    f"{moved(q['value'], 'grew', 'shrank', 'did not change')}.")
    return lead, rest


def jobs_sentence(by: dict) -> str:
    js = by.get((JOBS, "BG"))
    if not js:
        return ""
    j = js[-1]
    s = (f"The number of people working in Bulgaria {moved(j['value'], 'rose', 'fell', 'did not change')} "
         f"in {q_long(j['period'])} compared with a year earlier{tp.est(j)}")
    n = tp.at(by.get((JOBS_THS, "BG"), []), j["period"])
    if n:
        s += f", to {n['value'] / 1000:.2f} million" if round(j["value"], 1) else f" and stood at {n['value'] / 1000:.2f} million"
    s += "."
    eu = tp.at(by.get((JOBS, tp.EU), []), j["period"])
    if eu:
        s += f" Across the EU, employment {moved(eu['value'], 'rose', 'fell', 'did not change')}."
    return s


def since_joining(by: dict) -> dict:
    """{geo: rows} with GDP without price changes as an index, 2006 = 100."""
    out = {}
    for (k, g), s in by.items():
        base = tp.at(s, BASE) if k == INDEX else None
        if base:
            out[(k, g)] = [{**r, "value": r["value"] / base["value"] * 100} for r in s if r["period"] >= BASE]
    return out


def joining_text(ix: dict) -> str:
    bg = ix[(INDEX, "BG")][-1]
    p = bg["period"]
    ro, eu = (tp.at(ix.get((INDEX, g), []), p) for g in ("RO", tp.EU))

    def grown(r):
        d = round(r["value"] - 100)
        return f"{abs(d)}% {'larger' if d >= 0 else 'smaller'}"
    out = f"Bulgaria and Romania joined the EU on January 1, 2007. In {p}, Bulgaria's economy was {grown(bg)} than in {BASE}, after inflation"
    if ro and eu:
        out += f". Romania's was {grown(ro)}{tp.est(ro)}, and the economy of the EU as a whole was {grown(eu)}"
    return out + "."


def joining_section(by: dict, meta: dict, fmt_date) -> str:
    ix = since_joining(by)
    if (INDEX, "BG") not in ix or (INDEX, "RO") not in ix or (INDEX, tp.EU) not in ix:
        return ""
    p = ix[(INDEX, "BG")][-1]["period"]
    ds = meta["series"][INDEX]["dataset"]
    title = f"Size of the economy after inflation, Bulgaria, Romania and EU, {BASE} to {p}"
    series = [{"name": n, "key": k, "points": [r for r in ix[(INDEX, g)] if r["period"] <= p]}
              for n, k, g in (("Bulgaria", "bg", "BG"), ("Romania", "hr", "RO"), ("EU", "ea", tp.EU))]
    o = dict(tick_fmt=lambda v: f"{v:g}", value_fmt=lambda v: f"{v:.0f}", hover_label=str, floor_zero=False)
    every = lambda n: (lambda q: q if (int(q) - int(BASE)) % n == 0 else "")  # noqa: E731
    chart = (line_chart(series, title, 720, 340, "wide", x_label=every(2), **o)
             + line_chart(series, title, 360, 280, "narrow", x_label=every(5), **o))
    return f"""
  <section class="block" id="since-joining">
    <h2>How much the economy has grown since joining the EU</h2>
    <p>{html.escape(joining_text(ix))}</p>
    {embed.block("growth-since-joining", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-hr"></span>Romania <span class="key s-ea"></span>EU '
                 f'<span class="hint">GDP without price changes, {BASE} = 100.</span>',
                 chart, f"Eurostat, dataset {ds}, our calculation, retrieved {fmt_date(meta['retrieved'])}", tp.BROWSER.format(ds))}
    <p class="note">This shows how much each economy grew, not how rich it is. See <a href="/gdp-per-person/">GDP per person</a> for that.</p>
  </section>"""


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(YOY, "BG")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    ds = meta["series"][YOY]["dataset"]
    start = max(CHART_SINCE, bg[0]["period"])
    src = f"Eurostat, dataset {ds}, retrieved {fmt_date(meta['retrieved'])}"
    title = f"Economic growth, change in GDP from a year earlier, Bulgaria and EU, {q_short(start)} to {q_short(p)}"

    jobs = ""
    if by.get((JOBS, "BG")):
        jp = by[(JOBS, "BG")][-1]["period"]
        jds = meta["series"][JOBS]["dataset"]
        jt = f"Employment, change from a year earlier, Bulgaria and EU, {q_short(start)} to {q_short(jp)}"
        chart = tp.bg_eu_chart(by, JOBS, jt, lambda v: f"{v:.1f}%", tick_fmt=lambda t: f"{t:g}%", since=start,
                               hover_label=q_short)
        jobs = f"""
  <section class="block">
    <h2>Is the economy adding jobs?</h2>
    <p>{e(jobs_sentence(by))}</p>
    {embed.block("employment-growth", PATH, jt, tp.legend(hint="People employed, change from the same quarter a year earlier."),
                 chart, f"Eurostat, dataset {jds}, retrieved {fmt_date(meta['retrieved'])}", tp.BROWSER.format(jds))}
  </section>"""

    money = ""
    m = by.get((MEUR, "BG"))
    if m:
        money = (f" At the prices of the day, the goods and services produced in Bulgaria in "
                 f"{q_long(m[-1]['period'])} were worth €{m[-1]['value'] / 1000:.1f} billion{tp.est(m[-1])}.")

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, geo, q, fmt=signed):
        r = idx.get((key, geo), {}).get(q)
        return fmt(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{q_short(r["period"])}{tp.est(r)}</th><td>{signed(r["value"])}</td>'
        f'<td>{cell(QOQ, "BG", r["period"])}</td><td>{cell(YOY, tp.EU, r["period"])}</td>'
        f'<td>{cell(MEUR, "BG", r["period"], lambda v: f"€{v / 1000:.1f}bn")}</td>'
        f'<td>{cell(JOBS, "BG", r["period"])}</td></tr>' for r in reversed(bg[-24:]))
    trend = viz.trend([], [r["value"] for r in bg[-12:]],
                      caption=f"Change from a year earlier, {q_short(bg[-12:][0]['period'])} to {q_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("growth")}
  <h1>Economic growth in Bulgaria</h1>
  <section class="hero">
    {embed.headline("economic-growth-headline", PATH, "Economic growth in Bulgaria", f"""
      <span class="num">{signed(cur['value'])}</span>
      <span class="num-label">Change in GDP from a year earlier, {q_short(p)}{tp.est(cur)}</span>
      {trend}""",
                    like="economic-growth")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Growth since {start[:4]}, Bulgaria and the EU</h2>
    {embed.block("economic-growth", PATH, title,
                 tp.legend(hint="GDP without price changes, compared with the same quarter a year earlier."),
                 tp.bg_eu_chart(by, YOY, title, lambda v: f"{v:.1f}%", tick_fmt=lambda t: f"{t:g}%", since=start,
                                hover_label=q_short),
                 src, tp.BROWSER.format(ds))}
  </section>
{joining_section(by, meta, fmt_date)}
{tp.ranking_block(by, YOY, p, f"Growth in {q_short(p)} across the EU", "Countries are listed from the fastest growth to the slowest.", signed, f"Change in GDP from the same quarter a year earlier, {q_short(p)}.",
                  slug="economic-growth-eu", path=PATH, title=f"Economic growth across the EU, {q_short(p)}", source=src, when=q_short(p))}
{jobs}

  <section class="block two">
    <div>
      <h2>What GDP growth measures</h2>
      <p>Gross domestic product (GDP) is the value of everything produced in the country. The growth
      rate compares one quarter with another after removing the effect of price increases, so a
      year of high inflation does not look like a year of high output.{e(money)}</p>
    </div>
    <div>
      <h2>Why the figures get revised</h2>
      <p>Statisticians publish a first figure about ten weeks after a quarter ends and correct it as
      company accounts and tax records come in. Quarters marked provisional can still change, and a
      revision of a few tenths of a point is common. How GDP per person compares with the rest of the EU is
      on the <a href="/gdp-per-person/">GDP per person</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Quarter by quarter</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">GDP, change from a year earlier</th><th scope="col">GDP, change on the previous quarter</th><th scope="col">EU GDP, change from a year earlier</th><th scope="col">GDP in current prices</th><th scope="col">Employment, change from a year earlier</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/economic-growth.csv" download>Download as CSV</a> (all EU countries, from {bg[0]['period'][:4]})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from national accounts compiled in Bulgaria by the National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {YOY: "Growth on a year earlier", QOQ: "Growth on the previous quarter", MEUR: "GDP in euros", JOBS: "Employment, change", JOBS_THS: "Employment, number", INDEX: "GDP, yearly index"})}
      <dt>Latest period</dt><dd>{q_short(p)}{tp.est(cur)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Rates of change are those published by Eurostat; the
    rankings are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {ds}", "url": tp.BROWSER.format(ds),
                          "retrieved": meta["retrieved"]}}
    return page(f"Economic growth in Bulgaria: {signed(cur['value'])} in {q_short(p)}", lead, PATH, body), summary
