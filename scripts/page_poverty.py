"""The poverty and inequality page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/poverty/."""
from __future__ import annotations

import html
import json

import embed
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT
from eurostat import EU_MEMBERS, load_csv

DATA_DIR = ROOT / "data" / "poverty"
PATH = "/poverty-and-inequality/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"

# indicator -> (name in the comparison table, how to show a value, is a share in %)
NAMES = {
    "poverty": ("At risk of poverty (income below the poverty line)", True),
    "arope": ("At risk of poverty or social exclusion", True),
    "deprivation": ("Severe material and social deprivation", True),
    "cold_home": ("Cannot keep the home warm enough", True),
    "meal": ("Cannot afford a proper meal every second day", True),
    "poverty_child": ("Children under 18 at risk of poverty", True),
    "poverty_65": ("People 65 and over at risk of poverty", True),
    "gini": ("Gini coefficient of income (0 = equal, 100 = one person has all)", False),
    "s80s20": ("Income of the richest fifth compared with the poorest fifth", False),
}

SOURCE_NAMES = {"poverty": "At risk of poverty", "poverty_child": "Children at risk of poverty",
                "poverty_65": "People 65 and over at risk of poverty",
                "arope": "At risk of poverty or social exclusion",
                "deprivation": "Severe material and social deprivation", "gini": "Gini coefficient",
                "s80s20": "Income quintile share ratio S80/S20", "cold_home": "Cannot keep the home warm",
                "meal": "Cannot afford a proper meal",
                "threshold_single": "Poverty line, single adult",
                "threshold_family": "Poverty line, two adults and two children",
                "median_income": "Median income"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by: dict[tuple, list[dict]] = {}
    for r in load_csv(DATA_DIR / "poverty_living_standards.csv"):
        by.setdefault((r["indicator"], r["geo"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def pct(v: float) -> str:
    return f"{v:.1f}%"


def fmt(ind: str, v: float) -> str:
    if ind == "s80s20":
        return f"{v:.1f} times"
    if ind == "gini":
        return f"{v:.1f}"
    return pct(v)


def eur(v: float) -> str:
    return f"€{v:,.0f}"


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def ranked(by: dict, ind: str, period: str) -> list[tuple[str, float]]:
    vals = {g: r["value"] for g in EU_MEMBERS for r in by.get((ind, g), []) if r["period"] == period}
    return ranks.order(vals, high_first=True)


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[("poverty", "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead = (f"In the {y} survey, {pct(cur['value'])} of people in Bulgaria lived in a household with an "
            f"income below the poverty line, which Eurostat sets at 60% of the country's median income.")
    rest = []
    th = at(by.get(("threshold_single", "BG"), []), y)
    if th:
        rest.append(f"For a single adult that line was {eur(th['value'])} a year, about "
                    f"{eur(th['value'] / 12)} a month.")
    eu = at(by.get(("poverty", "EU27_2020"), []), y)
    if eu:
        rest.append(f"Across the EU the share was {pct(eu['value'])}.")
    ph = ranks.phrase(ranked(by, "poverty", y), "highest")
    if ph:
        rest.append(f"Bulgaria's rate was {ph}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    ds = meta["datasets"]
    bg = by[("poverty", "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    eu = by.get(("poverty", "EU27_2020"), [])
    start = max(bg[0]["period"], eu[0]["period"] if eu else bg[0]["period"])
    series = [{"name": "Bulgaria", "key": "bg", "points": [r for r in bg if r["period"] >= start]},
              {"name": "EU", "key": "ea", "points": [r for r in eu if r["period"] >= start]}]
    title = f"Share of people at risk of poverty, Bulgaria and EU, {start} to {y}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}%", value_fmt=pct, hover_label=str,
                x_label=lambda p: p if int(p) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 4 == 0 else ""}))

    crow = []
    for ind, (name, _share) in NAMES.items():
        b = by.get((ind, "BG"), [])
        if not b:
            continue
        last = b[-1]
        ev = at(by.get((ind, "EU27_2020"), []), last["period"])
        r = ranked(by, ind, last["period"])
        pos = next((i + 1 for i, (g, _v) in enumerate(r) if g == "BG"), None)
        crow.append(f'<tr><th scope="row">{e(name)}</th><td>{fmt(ind, last["value"])}</td>'
                    f'<td>{fmt(ind, ev["value"]) if ev else "n/a"}</td>'
                    f'<td>{f"{pos} of {len(r)}" if pos else "n/a"}</td><td>{last["period"]}</td></tr>')

    r = ranked(by, "poverty", y)
    tf = at(by.get(("threshold_family", "BG"), []), y)
    th = at(by.get(("threshold_single", "BG"), []), y)
    mi = at(by.get(("median_income", "BG"), []), y)
    mie = at(by.get(("median_income", "EU27_2020"), []), y)
    line_p = []
    if th:
        line_p.append(f"In the {y} survey the poverty line for a single adult was {eur(th['value'])} a year "
                      f"({eur(th['value'] / 12)} a month).")
    if tf:
        line_p.append(f"For two adults with two children under 14 it was {eur(tf['value'])} a year "
                      f"({eur(tf['value'] / 12)} a month).")
    if mi:
        line_p.append(f"Half of people in Bulgaria lived on more than {eur(mi['value'])} a year per adult "
                      f"equivalent, and half on less"
                      + (f"; across the EU the middle income was {eur(mie['value'])}." if mie else "."))
    s80 = at(by.get(("s80s20", "BG"), []), y)
    ineq = ""
    if s80:
        ineq = (f" In Bulgaria the richest fifth of people had {s80['value']:.1f} times as much income as "
                f"the poorest fifth in the {y} survey.")
        e80 = at(by.get(("s80s20", "EU27_2020"), []), y)
        if e80:
            ineq += f" Across the EU the ratio was {e80['value']:.1f}."

    def col(ind, geo="BG"):
        return {x["period"]: x for x in by.get((ind, geo), [])}
    ar, gi, ss, cold = col("arope"), col("gini"), col("s80s20"), col("cold_home")
    ee = {x["period"]: x for x in eu}

    def c(d, k, ind):
        return fmt(ind, d[k]["value"]) if k in d else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{x["period"]}</th><td>{pct(x["value"])}</td><td>{c(ar, x["period"], "arope")}</td>'
        f'<td>{c(cold, x["period"], "cold_home")}</td><td>{c(gi, x["period"], "gini")}</td>'
        f'<td>{c(ss, x["period"], "s80s20")}</td><td>{c(ee, x["period"], "poverty")}</td></tr>'
        for x in reversed(bg))
    _trend = viz.trend([], [x["value"] for x in bg[-10:]], mode="line",
                       caption=f"Share at risk of poverty, {bg[-10:][0]['period']} to {y}")
    dl = "".join(
        f'<dt>{e(SOURCE_NAMES.get(k, k))}</dt>'
        f'<dd><a href="{BROWSER.format(v["dataset"])}">{e(v.get("dataset_label") or v["dataset"])}</a>, '
        f'code {e(v["dataset"])}. Updated by Eurostat {fmt_date(v.get("eurostat_updated", ""))}. '
        f'<a href="{e(v["query_url"])}">API query</a></dd>' for k, v in ds.items())
    meal = ""
    ms = by.get(("meal", "BG"))
    if ms:
        my = ms[-1]["period"]
        me = by.get(("meal", "EU27_2020"), [])
        mds = ds["meal"]["dataset"]
        eu_now = at(me, my)
        text = (f"In the {my} survey, {pct(ms[-1]['value'])} of people in Bulgaria lived in a household that could not "
                f"afford a meal with meat, chicken, fish or a vegetarian equivalent every second day")
        text += f", against {pct(eu_now['value'])} across the EU." if eu_now else "."
        mr = ranked(by, "meal", my)
        mph = ranks.phrase(mr, "highest")
        if mph and not mph.startswith("number"):
            text += f" Bulgaria's share was {mph}."
        old = at(ms, str(int(my) - 10))
        if old:
            text += f" Ten years earlier it was {pct(old['value'])}."
        mstart = max(ms[0]["period"], me[0]["period"] if me else ms[0]["period"])
        mt = f"People who cannot afford a proper meal every second day, Bulgaria and EU, {mstart} to {my}"
        mser = [{"name": "Bulgaria", "key": "bg", "points": [r_ for r_ in ms if r_["period"] >= mstart]},
                {"name": "EU", "key": "ea", "points": [r_ for r_ in me if r_["period"] >= mstart]}]
        mchart = (line_chart(mser, mt, 720, 340, "wide", **opts)
                  + line_chart(mser, mt, 360, 280, "narrow",
                               **{**opts, "x_label": lambda p: p if int(p) % 4 == 0 else ""}))
        meal = f"""
  <section class="block">
    <h2>Who cannot afford a proper meal</h2>
    <p>{e(text)}</p>
    {embed.block("proper-meal", PATH, mt, '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">Share of people who cannot afford a meal with meat, fish or a vegetarian equivalent every second day.</span>',
                 mchart, f"Eurostat, EU-SILC, dataset {mds}, retrieved {fmt_date(meta['retrieved'])}", BROWSER.format(mds))}
  </section>

  <section class="block">
    <h2>Unable to afford a proper meal across the EU, {e(my)}</h2>
    <p>Countries are listed from the highest share to the lowest.</p>
    {embed.visual("proper-meal-eu", PATH, f"People who cannot afford a proper meal every second day across the EU, {my}", f"""<ol class="ranking">
{ranks.bars(mr, pct)}
    </ol>""", legend=f"Share of people, {my} survey.", like="proper-meal")}
  </section>
"""
    body = f"""
<article class="indicator">
  {nav.kicker("poverty")}
  <h1>Poverty and inequality in Bulgaria</h1>
  <section class="hero">
    {embed.headline("poverty-headline", PATH, "Risk of poverty in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Share of people at risk of poverty, {y} survey</span>
      {_trend}""",
                    like="poverty")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Share at risk of poverty since {start}, Bulgaria and the EU</h2>
    {embed.block("poverty", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">Share of people with income below 60% of the national median.</span>',
                 chart, f"Eurostat, EU-SILC, dataset {ds['poverty']['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(ds["poverty"]["dataset"]))}
  </section>

  <section class="block">
    <h2>Living standards compared with the EU</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Measure</th><th scope="col">Bulgaria</th><th scope="col">EU</th><th scope="col">Bulgaria's place, from the highest</th><th scope="col">Survey</th></tr></thead>
      <tbody>{"".join(crow)}</tbody>
    </table></div>
    <p class="note">Place 1 is the EU country with the highest value. For every measure in this table a higher value means more hardship or more inequality.</p>
  </section>

  <section class="block">
    <h2>Where the poverty line is</h2>
    <p>{e(" ".join(line_p))} The line is relative and moves up when typical incomes rise.{e(ineq)}</p>
  </section>

  <section class="block">
    <h2>Share at risk of poverty in {y} across the EU</h2>
    {embed.visual("poverty-eu", PATH, f"Share of people at risk of poverty across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(r, pct)}
    </ol>""",
                  legend=f"Income below 60% of the national median, {y} survey.",
                  like="poverty")}
    <p class="note">Share of people with income below 60% of the national median, {y} survey.{ranks.missing(r, y)}</p>
  </section>

{meal}
  <section class="block two">
    <div>
      <h2>How these figures are measured</h2>
      <p>All figures come from the EU survey on income and living conditions (EU-SILC), which
      the National Statistical Institute carries out in Bulgaria every year. Income is counted
      after taxes and social payments and adjusted for the size of the household, so that a
      family of four is not compared directly with a person living alone. Incomes in each
      survey refer to the year before it.</p>
    </div>
    <div>
      <h2>Poverty, exclusion and deprivation</h2>
      <p>"At risk of poverty" depends on income alone. "At risk of poverty or social exclusion"
      also counts people who cannot afford basic things or live in households where adults
      work very little. "Severe material and social deprivation" means a household cannot
      afford at least 7 of 13 items, such as paying bills on time, a week's holiday or keeping
      the home warm.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year in Bulgaria</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Survey</th><th scope="col">At risk of poverty</th><th scope="col">Poverty or social exclusion</th><th scope="col">Cannot keep home warm</th><th scope="col">Gini</th><th scope="col">Richest to poorest fifth</th><th scope="col">EU, at risk of poverty</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/poverty-living-standards.csv" download>Download as CSV</a> (all EU countries, every measure)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from the EU survey on income and living conditions (EU-SILC), carried out in Bulgaria by the National Statistical Institute</dd>
      {dl}
      <dt>Latest survey</dt><dd>{y}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Rates, ratios and poverty lines are those
    published by Eurostat; the monthly amounts and the rankings are our calculation.</p>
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
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {ds['poverty']['dataset']}",
                          "url": BROWSER.format(ds["poverty"]["dataset"]), "retrieved": meta["retrieved"]}}
    return page(f"Poverty in Bulgaria: {pct(cur['value'])} at risk in {y}", lead, PATH, body), summary
