"""Analysis article: labor costs in Bulgaria, Q3 2026 and 2025 (December 24, 2026).

Every official figure comes from data/analysis/labor-costs-2026/ (freeze_labor_costs_article.py).
The quarterly growth rates cover the whole economy except farming. The euro amounts per hour
also leave out public administration, so the two are never combined in one calculation.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from common import ROOT
import embed
import ranks
import seo
import topic_page as tp
from analysis_photo import photo_html, photo_entry
from page_house_prices import q_long, q_short, signed

SLUG = "labor-costs-2026"
GROWTH_SLUG = "analysis-labor-costs-growth-2026"
LEVEL_SLUG = "analysis-hourly-labor-cost-eu-2025"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-24"
DIR = ROOT / "data" / "analysis" / "labor-costs-2026"
EU = "EU27_2020"
TOTAL, WAGES, HOUR = "lci_total", "lci_wages", "hourly_cost"

# Cited in the text.
BIA = "https://en.bia-bg.com/news/view/36519/"
NOVINITE = "https://www.novinite.com/view_news.php?id=241484"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Labor costs in Bulgaria are rising fastest in the EU and are still the lowest, at €12 an hour",
    "Labor costs rose 13% in Bulgaria and 4% in the EU in 2025, and both added €1.40 an hour",
    "An hour of work costs €12 in Bulgaria and €34.90 in the EU, a wider gap in euros than in 2008",
]
TITLE = TITLES[0]
DEK = "In percent Bulgaria is catching up, but the difference in euros did not shrink in 2025."
TOPIC = "Labor costs"

SECTORS = [("J", "Information and communication"), ("K", "Finance and insurance"),
           ("Q", "Health and social work"), ("P", "Education"), ("G", "Trade"), ("F", "Construction"),
           ("C", "Manufacturing"), ("I", "Hotels and restaurants")]


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def _read(file: str) -> list[dict]:
    with (DIR / file).open(newline="", encoding="utf-8") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f) if r["value"]]


def eur(v: float) -> str:
    return f"€{v:.2f}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    Q, Y = meta["quarter"], meta["year"]
    LAST = str(int(Y) - 1)
    by: dict = {}
    for r in _read("labor-costs.csv"):
        # Frozen at this quarter and year, whatever a later copy of the file may hold.
        if r["period"] <= (Y if r["series"] == HOUR else Q):
            by.setdefault((r["series"], r["geo"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    v = {(k, g, r["period"]): r["value"] for (k, g), s in by.items() for r in s}
    x = {(r["query"], r["item"], r["geo"], r["period"]): r["value"] for r in _read("extra.csv")}
    hicp = {(r["geo"], r["period"]): r["value"] for r in _read("inflation.csv")}

    bg, eu = v[(TOTAL, "BG", Q)], v[(TOTAL, EU, Q)]
    h, he = v[(HOUR, "BG", Y)], v[(HOUR, EU, Y)]
    h1, he1 = v[(HOUR, "BG", LAST)], v[(HOUR, EU, LAST)]
    h0, he0 = v[(HOUR, "BG", "2008")], v[(HOUR, EU, "2008")]
    ro = v[(HOUR, "RO", Y)]
    quarters = [r["period"] for r in by[(TOTAL, "BG")]]
    top = {q: tp.ranked(by, TOTAL, q, high_first=True) for q in quarters[-6:]}
    firsts = [q for q, r in top.items() if r[0][0] == "BG" and r[0][1] > r[1][1]]
    fast, low = top[Q], tp.ranked(by, HOUR, Y)
    second = [(tp.country(g), n) for g, n in fast[1:3]]
    q3 = [hicp[("BG", f"2026-0{m}")] for m in (7, 8, 9)]
    infl = sum(q3) / 3
    real = 100 * ((1 + bg / 100) / (1 + infl / 100) - 1)
    share, share_eu = (x[("share", "D2-D4_MD5_RAT", g, Y)] for g in ("BG", EU))
    prod, prod_eu = (x[("productivity", "RLPR_HW", g, Y)] - 100 for g in ("BG", EU))
    ulc, ulc_eu = (x[("productivity", "NULC_HW", g, Y)] - 100 for g in ("BG", EU))
    price = x[("prices", "A01", "BG", Y)]
    sec = {k: (x[("sectors", k, "BG", Y)], x[("sectors", k, EU, Y)]) for k, _n in SECTORS}
    ind, con, ser, pub = (v[(f"lci_{k}", "BG", Q)] for k in ("industry", "construction", "services", "public"))
    pub1 = v[("lci_public", "BG", "2026-Q1")]
    under10 = [q for q in quarters if q >= "2021-Q3" and v[(TOTAL, "BG", q)] < 10]
    years = [r["period"] for r in by[(HOUR, "BG")]]

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (Q == "2026-Q3" and Y == "2025"
          and firsts == ["2025-Q2", "2025-Q3", "2026-Q2", "2026-Q3"]
          and all(r[1][0] == "BG" for q, r in top.items() if q not in firsts)
          and all(tp.ranked(by, HOUR, y)[0][0] == "BG" for y in years) and low[1][0] == "RO"
          and h == 12 and he == 34.9 and round(100 * (h / h1 - 1)) == 13 and round(100 * (he / he1 - 1)) == 4
          and round(h - h1, 1) == round(he - he1, 1) == 1.4 and he - h > he0 - h0 + 3
          and under10 == ["2026-Q2"] and pub < 7 < 15 < pub1 and min(ind, con, ser) > 11
          and 0.45 < real / bg < 0.55 and ulc > 2 * ulc_eu and prod > 5 * prod_eu
          and max(sec.values())[0] == sec["J"][0] and min(sec.values())[0] == sec["I"][0]
          and 0.45 < sec["J"][0] / sec["J"][1] < 0.52 and 0.31 < sec["I"][0] / sec["I"][1] < 0.35)
    if not ok:
        raise ValueError("analysis_labor_costs: the typed text no longer matches the data.")

    hook = (f"An hour of work cost employers in Bulgaria {bg:.1f}% more in {q_long(Q)} than a year earlier, according to "
            f"provisional Eurostat figures. That was the fastest rise among the {len(fast)} EU countries with data, "
            f"ahead of {second[0][0]} ({second[0][1]:.1f}%) and {second[1][0]} ({second[1][1]:.1f}%). The EU average was "
            f"{eu:.1f}%.")
    lead = (f"The amount in euros is still small. In {Y}, the latest full year, an hour of work cost {eur(h)} in Bulgaria, "
            f"the lowest figure in the EU, and {eur(he)} in the EU as a whole. Labor cost here means the gross wage plus the "
            f"contributions and taxes that the employer pays on top of it.")

    speed_p = (f"Bulgaria has led this ranking in four of the last six quarters and came second in the other two. The pace "
               f"has eased, though. Hourly costs grew by more than 10% a year in every quarter from {q_long('2021-Q3')} "
               f"until {q_long('2026-Q1')}, then slowed to {v[(TOTAL, 'BG', '2026-Q2')]:.1f}% in the second quarter and "
               f"{bg:.1f}% in the third.")
    infl_p = (f"Prices account for about half of the latest rise. Inflation in Bulgaria averaged {infl:.1f}% from July to "
              f"September by the EU's harmonized measure. With that taken out, an hour of work cost about {real:.0f}% more "
              f"than a year earlier.")
    pub_p = (f"The slowdown was sharpest in the public sector and related services. In public administration, education, "
             f"health and other services, growth fell from {pub1:.1f}% in the first quarter to {pub:.1f}% in the third. It "
             f"was {ind:.1f}% in industry, {con:.1f}% in construction and {ser:.1f}% in business services, trade and "
             f"transport.")
    bia_p = (f'Wages per hour in public administration and defense rose by just 0.3% in the second quarter, according to '
             f'<a href="{BIA}">National Statistical Institute data</a> cited by the Bulgarian Industrial Association.')

    gap_p = (f"A fast percentage rise from a low base adds few euros. Between {LAST} and {Y} the hourly cost grew by "
             f"{100 * (h / h1 - 1):.0f}% in Bulgaria and by {100 * (he / he1 - 1):.0f}% in the EU. In both cases the "
             f"increase was {eur(h - h1)}, so the difference between them stayed at {eur(he - h)}.")
    long_p = (f"Over a longer period the two ways of measuring point in opposite directions. In 2008 an hour of work in "
              f"Bulgaria cost {100 * h0 / he0:.0f}% of the EU average, and by {Y} it was {100 * h / he:.0f}%. The difference "
              f"in euros grew from {eur(he0 - h0)} to {eur(he - h)} over the same years. Romania, the second cheapest "
              f"country, was at {eur(ro)} in {Y}.")
    price_p = (f"Lower prices make up for part of this. Consumer goods and services in Bulgaria cost {price:.0f}% of the EU "
               f"average in {Y}, while an hour of work cost {100 * h / he:.0f}%.")

    sec_p = (f"The average hides large differences between sectors. An hour in information and communication, which includes "
             f"software companies, cost {eur(sec['J'][0])} in {Y}, about half the EU figure for the same sector. In hotels "
             f"and restaurants it was {eur(sec['I'][0])}, about a third.")
    share_p = (f"Bulgarian employers also pay relatively little on top of wages. Social security contributions and other "
               f"non-wage costs made up {share:.1f}% of the total in {Y}, compared with {share_eu:.1f}% in the EU.")

    prod_p = (f"Whether the economy can carry these increases depends partly on how much each hour of work produces. "
              f"Between 2020 and {Y}, output per hour in Bulgaria grew by {prod:.1f}% after inflation, against "
              f"{prod_eu:.1f}% in the EU. Hourly labor costs rose by {100 * (h / v[(HOUR, 'BG', '2020')] - 1):.0f}% in Bulgaria "
              f"over the same years. As a result, the labor cost of producing one unit of output went up by {ulc:.0f}% in Bulgaria and by {ulc_eu:.0f}% in the EU.")
    prod2_p = ("Economists watch this figure, known as the unit labor cost, because a rapid rise can make a country's goods "
               "and services harder to sell abroad or push up prices at home. It is measured before inflation, "
               "so some of the increase reflects higher prices in general.")
    next_p = (f'Two decisions will affect the figures for early 2027. The monthly minimum wage goes up from €620.20 to €660 on '
              f'January 1. The 2027 budget raises basic pay by 5% for most public employees and by 7.5% for teachers, while '
              f'some groups, including the security services, stay at 2026 levels, <a href="{NOVINITE}">Novinite '
              f'reported in November</a>.')

    m = meta["labor_costs"]["series"]
    got = _date(meta["retrieved"])
    ds, hds = m[TOTAL]["dataset"], m[HOUR]["dataset"]

    # Chart 1: yearly growth, Bulgaria and the EU.
    since = "2015-Q1"
    t1 = f"Hourly labor costs, change from a year earlier, Bulgaria and the EU, {q_short(since)} to {q_short(Q)}"
    c1 = tp.bg_eu_chart(by, TOTAL, t1, lambda n: f"{n:.1f}%", tick_fmt=lambda n: f"{n:g}%", since=since,
                        hover_label=q_short, every=2)
    l1 = tp.legend(hint="Change from the same quarter a year earlier. Bulgaria's figures from 2024 on are provisional.")

    # Chart 2: hourly cost in every EU country.
    why = f", which was at {eur(v[(HOUR, 'BE', LAST)])} in {LAST}"
    t2 = f"Labor cost per hour worked in EU countries, {Y}"
    c2 = f'<ol class="ranking">\n{ranks.bars(low, eur)}\n</ol>'
    l2 = f'<span class="hint">EU: {eur(he)}. Public administration and farming are not included.{e(ranks.missing(low, Y, why))}</span>'

    grows = "\n".join(
        f'<tr><th scope="row">{y}</th><td>{eur(v[(HOUR, "BG", y)])}</td><td>{eur(v[(HOUR, EU, y)])}</td>'
        f'<td>{eur(v[(HOUR, EU, y)] - v[(HOUR, "BG", y)])}</td>'
        f'<td>{100 * v[(HOUR, "BG", y)] / v[(HOUR, EU, y)]:.0f}%</td></tr>' for y in years)
    srows = "\n".join(
        f'<tr><th scope="row">{e(n)}</th><td>{eur(sec[k][0])}</td><td>{eur(sec[k][1])}</td>'
        f'<td>{100 * sec[k][0] / sec[k][1]:.0f}%</td></tr>'
        for k, n in sorted(SECTORS, key=lambda s: -sec[s[0]][0]))

    pr, pl = meta["extra"]["productivity"], meta["extra"]["prices"]
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{signed(bg)}</span>
      <span class="num-label">Change in the cost of an hour of work in Bulgaria from a year earlier, {q_short(Q)} (provisional). EU: {signed(eu)}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Growth has slowed from its peak but still leads the EU</h2>
    <div class="prose"><p>{e(speed_p)}</p><p>{e(infl_p)}</p><p>{e(pub_p)} {bia_p}</p></div>
    {embed.block(GROWTH_SLUG, PATH, t1, l1, c1, f"Eurostat, dataset {ds}, retrieved {got}", tp.BROWSER.format(ds))}
  </section>

  <section class="block">
    <h2>The same €1.40 in Bulgaria and in the EU</h2>
    <div class="prose"><p>{e(gap_p)}</p><p>{e(long_p)}</p><p>{e(price_p)}</p></div>
    {embed.block(LEVEL_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset {hds}, retrieved {got}", tp.BROWSER.format(hds))}
  </section>

  <section class="block">
    <h2>Labor cost per hour since 2008</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria</th><th scope="col">EU</th><th scope="col">Difference</th><th scope="col">% of EU</th></tr></thead>
      <tbody>
{grows}
      </tbody>
    </table>
    </div>
    <p class="note">Eurostat publishes these figures for every fourth year from 2008 to 2020 and for every year since then.</p>
  </section>

  <section class="block">
    <h2>Half the EU cost in tech, a third in hotels</h2>
    <div class="prose"><p>{e(sec_p)}</p><p>{e(share_p)}</p></div>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Labor cost per hour, {Y}</th><th scope="col">Bulgaria</th><th scope="col">EU</th><th scope="col">% of EU</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table>
    </div>
    <p class="note">A selection of sectors. For the latest quarterly figures, see our <a href="/labor-costs/">labor costs page</a>.</p>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Output per hour has grown more slowly than labor costs</h2>
      <p>{e(prod_p)}</p>
      <p>{e(prod2_p)}</p>
      <h2 class="sub">Pay changes due on January 1</h2>
      <p>{next_p}</p>
    </div>
  </section>

  <section class="block two">
    <div>
      <h2>Two measures with different coverage</h2>
      <p>The quarterly growth rates cover the whole economy except farming and are adjusted for the number of working days.
      The amounts in euros per hour also leave out public administration and defense, and
      they come out once a year.</p>
    </div>
    <div>
      <h2>Labor cost and take-home pay</h2>
      <p>These figures show what employers spend. An employee receives less, after their own
      contributions and income tax. Gross monthly pay is on our <a href="/wages/">wages page</a>.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, <a href="{tp.BROWSER.format(ds)}">{e(m[TOTAL]['dataset_label'])}</a> ({e(ds)}), updated {_date(m[TOTAL]['eurostat_updated'])};
      <a href="{tp.BROWSER.format(hds)}">{e(m[HOUR]['dataset_label'])}</a> ({e(hds)}), updated {_date(m[HOUR]['eurostat_updated'])};
      <a href="{tp.BROWSER.format(pr['dataset'])}">{e(pr['label'])}</a> ({e(pr['dataset'])}), updated {_date(pr['eurostat_updated'])};
      <a href="{tp.BROWSER.format(pl['dataset'])}">{e(pl['label'])}</a> ({e(pl['dataset'])}), updated {_date(pl['eurostat_updated'])};
      <a href="{tp.BROWSER.format('prc_hicp_minr')}">HICP, annual rate of change</a> (prc_hicp_minr). The minimum wage is set by
      Council of Ministers decrees, listed on our <a href="/wages/">wages page</a>.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>Reports and news</dt><dd>Bulgarian Industrial Association, September 23, 2026. Novinite, November 6, 2026.</dd>
    </dl>
    <p>Rankings, differences in euros, shares of the EU average and the inflation adjustment are our calculations.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ol class=\"ranking\">.*?</ol>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, the Bulgarian Industrial Association and Novinite",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": GROWTH_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
