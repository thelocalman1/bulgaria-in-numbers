"""Analysis article: Bulgaria's 20 years in the EU (January 1, 2027).

Every official figure comes from data/analysis/eu-20-years/ (freeze_eu20_article.py), all Eurostat.
2006, the last year before accession, is compared with 2025. News reports cited are linked below.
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
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "eu-20-years"
TREND_SLUG = "analysis-gdp-bulgaria-romania-2000-2025"
CHANGE_SLUG = "analysis-gdp-change-eu-2006-2025"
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
    grow = {g: 100 * (v("gdp_real", g, B) / v("gdp_real", g, A) - 1) for g in ("BG", "RO", EU)}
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
    hook = (f"Bulgaria and Romania joined the European Union on January 1, 2007. In {A}, the year before, Bulgaria's GDP "
            f"per person was {gdp[('BG', A)]:.0f}% of the EU average after adjusting for prices, the lowest of today's 27 "
            f"members. By {B} it had reached {gdp[('BG', B)]:.0f}%, according to Eurostat.")
    lead = (f"That closed half of the distance to the average. Bulgaria is still at the bottom of the table, now level "
            f"with Latvia, because other countries in the region grew too.")

    ro_p = (f"The two countries started almost side by side, with Romania at {gdp[('RO', A)]:.0f}% of the EU average in {A}. "
            f"Romania is now at {gdp[('RO', B)]:.0f}%, nine points ahead of Bulgaria. Its economy grew {grow['RO']:.0f}% in "
            f"real terms between {A} and {B}, compared with {grow['BG']:.0f}% in Bulgaria and {grow[EU]:.0f}% in the EU.")
    rise_p = (f"Measured by how far each country moved against the average, Bulgaria's gain of {change['BG']:.0f} points is "
              f"the third largest in the EU, after Ireland and Romania. Ireland's GDP is inflated by the profits of "
              f"foreign multinationals based there. Greece, Bulgaria's southern neighbor, fell from "
              f"{v('gdp_pps', 'EL', A):.0f}% of the average to {v('gdp_pps', 'EL', B):.0f}%.")
    cons_p = (f"GDP counts everything a country produces, and only part of it reaches households. Eurostat's measure of what "
              f"people actually consume, including public services such as health care and schools, puts Bulgaria at "
              f"{v('consumption_pps', 'BG', B):.0f}% of the EU average, up from {v('consumption_pps', 'BG', A):.0f}%. On that "
              f"measure Hungary and Latvia are now lower.")
    price_p = (f"Prices have risen toward EU levels as well. The goods and services households use cost "
               f"{v('price_level', 'BG', A):.0f}% of the EU average in {A} and {v('price_level', 'BG', B):.0f}% in {B}. "
               f"Bulgaria was the cheapest country in the EU then, and today only Romania is cheaper.")
    exp_p = (f"Exports of goods and services went from {v('exports', 'BG', A):.0f}% of GDP to {v('exports', 'BG', B):.0f}%. "
             f"In the EU as a whole the share grew more, from {v('exports', EU, A):.0f}% to {v('exports', EU, B):.0f}%.")
    pop_p = (f"Bulgaria had {n0(pop0)} residents on the day it joined and {n0(pop1)} on January 1, 2026, a drop of "
             f"{n0(lost)} or {100 * lost / pop0:.0f}%. From 2007 to {B}, deaths outnumbered births by {n0(natural)}, which "
             f"accounts for about three quarters of the decline. The rest comes from emigration and from corrections made "
             f"after population censuses.")
    life_p = (f"Life expectancy at birth rose from {v('life', 'BG', A):.1f} years in {A} to {v('life', 'BG', L):.1f} in {L}. "
              f"The increase was slightly bigger than the EU's, but Latvia, Lithuania and Romania, which all had lower "
              f"figures than Bulgaria in {A}, gained more. Bulgaria had the fourth lowest life expectancy in the EU before it "
              f"joined and had the lowest in {L}.")
    eu_p = (f'On December 23 Bulgaria received the last payment of its EU recovery plan, €1.762 billion, '
            f'<a href="{NOVINITE}">Novinite reported</a>. In a Eurobarometer survey from spring 2026, 57% of Bulgarians said '
            f'the country had benefited from membership, compared with 74% of respondents across the EU, according to a '
            f'<a href="{EPRS}">European Parliament briefing</a> on the anniversary.')

    got = _date(meta["retrieved"])
    m = meta["series"]
    ppp = tp.BROWSER.format("prc_ppp_ind_1")
    src = f"Eurostat, dataset prc_ppp_ind_1, retrieved {got}"
    idx = lambda x: f"{x:.0f}"  # noqa: E731

    t1 = f"GDP per person in Bulgaria and Romania, 2000 to {B}, EU average = 100"
    line = lambda g: [{"period": y, "value": x, "status": ""} for y, x in sorted(data[("gdp_pps", g)].items())]  # noqa: E731
    s1 = [{"name": "Bulgaria", "key": "bg", "points": line("BG")}, {"name": "Romania", "key": "ea", "points": line("RO")}]
    years = lambda n: (lambda p: p if int(p) % n == 0 else "")  # noqa: E731
    o1 = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=idx, hover_label=str, floor_zero=True)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=years(5), **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=years(10), **o1))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Romania '
          '<span class="hint">Adjusted for price differences, EU average = 100 in every year.</span>')

    t2 = f"Change in GDP per person against the EU average, {A} to {B}"
    pts = lambda x: viz.signed(x, 0)  # noqa: E731
    c2 = viz.diverging([(COUNTRY[g], x) for g, x in crank], pts, bold="Bulgaria")
    l2 = '<span class="hint">Percentage points of the EU average, adjusted for price differences.</span>'

    def row(name, key, y0, y1, fmt):
        cells = "".join(f"<td>{fmt(v(key, g, y))}</td>" for g in ("BG", EU) for y in (y0, y1))
        return f'<tr><th scope="row">{e(name)}{"" if y1 == B else f" ({y0} and {y1})"}</th>{cells}</tr>'
    rows = "\n".join([
        row("GDP per person, EU = 100", "gdp_pps", A, B, idx),
        row("Consumption per person, EU = 100", "consumption_pps", A, B, idx),
        row("Consumer price level, EU = 100", "price_level", A, B, idx),
        row("Exports, % of GDP", "exports", A, B, lambda x: f"{x:.1f}%"),
        row("Life expectancy, years", "life", A, L, lambda x: f"{x:.1f}"),
        row("Population, January 1", "population", 2007, 2026, n0)])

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
      <span class="num">{gdp[('BG', B)]:.0f}%</span>
      <span class="num-label">Bulgaria's GDP per person as a share of the EU average, {B}. In {A} it was {gdp[('BG', A)]:.0f}%</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Romania started one point ahead and now leads by nine</h2>
    <div class="prose"><p>{e(ro_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, src, ppp)}
  </section>

  <section class="block">
    <h2>Only Ireland and Romania gained more ground</h2>
    <div class="prose"><p>{e(rise_p)}</p></div>
    {embed.block(CHANGE_SLUG, PATH, t2, l2, c2, src, ppp)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Households consume more and pay prices closer to the EU's</h2>
      <p>{e(cons_p)}</p>
      <p>{e(price_p)}</p>
      <p>{e(exp_p)}</p>
      <h2>A smaller population with the EU's shortest lives</h2>
      <p>{e(pop_p)}</p>
      <p>{e(life_p)}</p>
      <h2>EU money and public opinion</h2>
      <p>{eu_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Before accession and now</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col"></th><th scope="col">Bulgaria, {A}</th><th scope="col">Bulgaria, {B}</th><th scope="col">EU, {A}</th><th scope="col">EU, {B}</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">EU figures are for today's 27 members in every year. Newer figures appear on our
    <a href="/gdp-per-person/">GDP per person</a>, <a href="/population/">population</a> and <a href="/health/">health</a> pages.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Why 2006 is the starting point</h2>
      <p>It was the last full year before Bulgaria joined, so the comparison covers the whole time in the EU. Population
      is counted from January 1, 2007, the day of accession.</p>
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
      <dt>Official data</dt><dd>Eurostat, {ds('gdp_pps')}; {ds('gdp_real')}; {ds('life')}; {ds('population')}.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>Status</dt><dd>Some of the latest figures for Romania, other countries and the EU are provisional or estimated and may be revised.</dd>
      <dt>News and briefings</dt><dd>Recovery plan payment: Novinite, December 23, 2026. Eurobarometer: European
      Parliamentary Research Service, November 2026.</dd>
    </dl>
    <p>Growth between {A} and {B}, changes in points and rankings are our calculations from Eurostat's figures.</p>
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
