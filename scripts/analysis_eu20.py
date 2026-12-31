"""Analysis article: Bulgaria's 20 years in the EU (January 1, 2027).

Every official figure comes from data/analysis/eu-20-years/ (freeze_eu20_article.py), all Eurostat.
Every section compares the time before joining (2006) with the latest year, in that order. Values where
the EU average is 100 are written as euros for every 100 euros in the EU. News reports cited are linked below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from chart import line_chart
from common import ROOT
import embed
import ranks
import seo
import topic_page as tp
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "eu-20-years"
TREND_SLUG = "analysis-gdp-bulgaria-romania-2006-2025"
POP_SLUG = "analysis-population-bulgaria-2007-2026"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-01"
DIR = ROOT / "data" / "analysis" / SLUG
EU = tp.EU

NOVINITE = "https://www.novinite.com/view_news.php?id=242203"
EPRS = "https://www.europarl.europa.eu/RegData/etudes/BRIE/2026/797039/EPRS_BRI(2026)797039_EN.pdf"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria has closed half of its income gap with the EU in 20 years and is still at the bottom",
    "After 20 years in the EU, Bulgaria is much richer and has 1.1 million fewer people",
    "Bulgaria and Romania joined the EU as near equals, and Romania has since pulled ahead",
]
TITLE = TITLES[0]
DEK = "Romania joined on the same day and has moved up faster."
TOPIC = "Economy"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "eu20.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[r["period"]] = float(r["value"])
    v = lambda k, g, y: data[(k, g)][str(y)]  # noqa: E731
    A, B, L = 2006, 2025, 2024      # before accession, latest year, latest year for life expectancy
    low = lambda k, y: ranks.order({g: data[(k, g)][str(y)] for g in EU_MEMBERS if str(y) in data.get((k, g), {})})  # noqa: E731
    gdp = {(g, y): v("gdp_pps", g, y) for g in ("BG", "RO") for y in (A, B)}
    pop0, pop1 = v("population", "BG", 2007), v("population", "BG", 2026)
    lost = pop0 - pop1
    natural = -sum(v("natural", "BG", y) for y in range(2007, 2026))
    change = {g: v("gdp_pps", g, B) - v("gdp_pps", g, A) for g in EU_MEMBERS}
    crank = ranks.order(change, high_first=True)
    life_low0, life_low1 = low("life", A), low("life", L)
    cons, price0, price1 = low("consumption_pps", B), low("price_level", A), low("price_level", B)
    bottom = [g for g, x in low("gdp_pps", B) if x == gdp[("BG", B)]]

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    closed = (gdp[("BG", B)] - gdp[("BG", A)]) / (100 - gdp[("BG", A)])
    ok = (0.5 <= closed < 0.55 and sorted(bottom) == ["BG", "LV"] and low("gdp_pps", B)[0][1] == gdp[("BG", B)]
          and low("gdp_pps", A)[0][0] == "BG" and 1_100_000 < lost < 1_150_000
          and gdp[("RO", A)] - gdp[("BG", A)] == 1 and gdp[("RO", B)] - gdp[("BG", B)] == 9
          and [g for g, _x in crank[:3]] == ["IE", "RO", "BG"]
          and life_low0[3][0] == "BG" and life_low1[0][0] == "BG" and len(life_low1) == 27
          and [g for g, _x in cons[:2]] == ["HU", "LV"] and cons[2][1] == v("consumption_pps", "BG", B)
          and low("consumption_pps", A)[0][0] == "BG"
          and price0[0][0] == "BG" and [g for g, _x in price1[:2]] == ["RO", "BG"]
          and 0.7 < natural / lost < 0.8
          and v("exports", "BG", B) - v("exports", "BG", A) < v("exports", EU, B) - v("exports", EU, A)
          and all(v("gdp_pps", "RO", y) > v("gdp_pps", "BG", y) for y in range(A, B + 1)))
    if not ok:
        raise ValueError("analysis_eu20: the typed text no longer matches the data.")

    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    eur = lambda k, g, y: f"\u20ac{v(k, g, y):.0f}"  # noqa: E731
    hook = (f"When Bulgaria joined the European Union on January 1, 2007, it was the poorest of today's 27 members. In {A}, the "
            f"last year before joining, it produced {eur('gdp_pps', 'BG', A)} per person for every \u20ac100 produced per person in "
            f"the EU, according to Eurostat. The comparison allows for Bulgaria's lower prices.")
    lead = (f"By {B} the figure had reached {eur('gdp_pps', 'BG', B)}, so about half of the gap is gone. Bulgaria is still in last "
            f"place, now together with Latvia, because other countries in the region grew too.")

    ro_p = (f"Romania joined on the same day and started almost level with Bulgaria, at {eur('gdp_pps', 'RO', A)} for every \u20ac100 "
            f"in the EU. It had reached {eur('gdp_pps', 'RO', B)} by {B}, \u20ac{v('gdp_pps', 'RO', B) - v('gdp_pps', 'BG', B):.0f} "
            f"more than Bulgaria.")
    rise_p = ("Only Ireland and Romania have gained more against the EU average than Bulgaria. Ireland's figure is inflated by the "
              "profits of foreign companies based there.")
    cons_p = (f"What people actually use, from food and housing to health care and schools, has moved closer to the EU "
              f"level too. Before joining, it was worth {eur('consumption_pps', 'BG', A)} per person in Bulgaria for every \u20ac100 in the EU. "
              f"In {B} it was worth {eur('consumption_pps', 'BG', B)}, which is more than in Hungary and Latvia.")
    price_p = (f"Prices have risen toward EU levels as well. Shopping that cost \u20ac100 on average in the EU cost "
               f"{eur('price_level', 'BG', A)} in Bulgaria before it joined, the least of all members. The same comparison gave "
               f"{eur('price_level', 'BG', B)} in {B}, and only Romania was cheaper.")
    pop_p = (f"Bulgaria had {n0(pop0)} residents on the day it joined and {n0(pop1)} on January 1, 2026. That is "
             f"{n0(lost)} fewer, or {100 * lost / pop0:.0f}%. About three quarters of the decline comes from deaths outnumbering "
             f"births. The rest comes from emigration and from corrections made after population censuses.")
    life_p = (f"A child born in Bulgaria before it joined could expect to live {v('life', 'BG', A):.1f} years. Life expectancy has "
              f"since risen to {v('life', 'BG', L):.1f} years in {L}, the latest figure. Latvia, Lithuania and Romania had shorter "
              f"lives than Bulgaria at the start, and all three have since moved ahead, which leaves Bulgaria last in the EU.")
    eu_p = (f'On December 23 Bulgaria received the last payment of its EU recovery plan, €1.762 billion, '
            f'<a href="{NOVINITE}">Novinite reported</a>. In a Eurobarometer survey from spring 2026, 57% of Bulgarians said '
            f'the country had benefited from membership, compared with 74% of respondents across the EU, according to a '
            f'<a href="{EPRS}">European Parliament briefing</a> on the anniversary.')

    got = _date(meta["retrieved"])
    m = meta["series"]
    ppp = tp.BROWSER.format("prc_ppp_ind_1")
    src = f"Eurostat, dataset prc_ppp_ind_1, retrieved {got}"
    money = lambda x: f"\u20ac{x:.0f}"  # noqa: E731
    years = lambda n, first=A: (lambda p: p if int(p) % n == 0 or int(p) == first else "")  # noqa: E731

    t1 = f"GDP per person in Bulgaria and Romania for every \u20ac100 in the EU, {A} to {B}"
    line = lambda g: [{"period": y, "value": x, "status": ""} for y, x in sorted(data[("gdp_pps", g)].items()) if int(y) >= A]  # noqa: E731
    s1 = [{"name": "Bulgaria", "key": "bg", "points": line("BG")}, {"name": "Romania", "key": "ea", "points": line("RO")}]
    o1 = dict(tick_fmt=lambda t: f"\u20ac{t:g}", value_fmt=money, hover_label=str, floor_zero=True)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=years(5), **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=years(5), **o1))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Romania '
          '<span class="hint">Adjusted for price differences between countries.</span>')

    t2 = "People living in Bulgaria on January 1, 2007 to 2026"
    s2 = [{"name": "Bulgaria", "key": "bg", "points": [{"period": y, "value": x / 1e6, "status": ""}
                                                       for y, x in sorted(data[("population", "BG")].items())]}]
    o2 = dict(tick_fmt=lambda t: f"{t:g}m", value_fmt=lambda x: f"{x:.2f}m", hover_label=str, floor_zero=True)
    c2 = (line_chart(s2, t2, 720, 340, "wide", x_label=years(5, 2007), **o2)
          + line_chart(s2, t2, 360, 280, "narrow", x_label=years(5, 2007), **o2))
    l2 = '<span class="key s-bg"></span>Bulgaria <span class="hint">Millions of people.</span>'

    def row(name, key, y0, y1, fmt):
        return (f'<tr><th scope="row">{e(name)}</th><td>{fmt(v(key, "BG", y0))} ({y0})</td>'
                f'<td>{fmt(v(key, "BG", y1))} ({y1})</td></tr>')
    rows = "\n".join([
        row("GDP per person for every \u20ac100 in the EU", "gdp_pps", A, B, money),
        row("Consumption per person for every \u20ac100 in the EU", "consumption_pps", A, B, money),
        row("Cost of shopping that is \u20ac100 in the EU", "price_level", A, B, money),
        row("Population on January 1", "population", 2007, 2026, n0),
        row("Life expectancy, years", "life", A, L, lambda x: f"{x:.1f}")])

    ds = lambda k: (f'<a href="{tp.BROWSER.format(m[k]["dataset"])}">{e(m[k]["label"])}</a> ({m[k]["dataset"]}), updated '  # noqa: E731
                    f'{_date(m[k]["eurostat_updated"])}')
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{money(gdp[('BG', B)])}</span>
      <span class="num-label">Bulgaria's GDP per person for every \u20ac100 in the EU, {B}. Before joining it was {money(gdp[('BG', A)])}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Romania started almost level and is now ahead</h2>
    <div class="prose"><p>{e(ro_p)}</p>
    <p>{e(rise_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, src, ppp)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Households use more and pay more</h2>
      <p>{e(cons_p)}</p>
      <p>{e(price_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>1.1 million fewer people</h2>
    <div class="prose"><p>{e(pop_p)}</p></div>
    {embed.block(POP_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset demo_gind, retrieved {got}", tp.BROWSER.format("demo_gind"))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Lives are longer but still the shortest in the EU</h2>
      <p>{e(life_p)}</p>
      <h2>EU money and public opinion</h2>
      <p>{eu_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Bulgaria before joining and now</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col"></th><th scope="col">Before joining</th><th scope="col">Latest</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">The EU means today's 27 members in every year. Newer figures appear on our
    <a href="/gdp-per-person/">GDP per person</a>, <a href="/population/">population</a> and <a href="/health/">health</a> pages.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Why 2006 is the starting point</h2>
      <p>It was the last year before Bulgaria joined. Population is
      counted from January 1, 2007, the day of joining.</p>
    </div>
    <div>
      <h2>What these figures cannot show</h2>
      <p>They describe what changed during membership. They do not tell how much of it was caused by the EU, since
      Bulgaria's income was already rising before 2007 and the financial crisis and the pandemic fell in the same period.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, {ds('gdp_pps')}; {ds('life')}; {ds('population')}.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>Status</dt><dd>Some of the latest figures for Romania, other countries and the EU are provisional or estimated and may be revised.</dd>
      <dt>News and briefings</dt><dd>Recovery plan payment: Novinite, December 23, 2026. Eurobarometer: European
      Parliamentary Research Service, November 2026.</dd>
    </dl>
    <p>The change in population and the rankings are our calculations from Eurostat's figures.</p>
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
             "sources": "Eurostat, the European Parliament and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
