"""Article: satisfaction with life in Bulgaria, 2013 to 2025 (January 4, 2027).

Every figure comes from data/analysis/life-satisfaction-2025/ (freeze_life_satisfaction_article.py),
which is Eurostat's yearly survey on income and living conditions. The text goes from 2013 to 2025, then
compares countries, ages, incomes and places in 2025.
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
from eurostat import EU_MEMBERS

SLUG = "life-satisfaction-2025"
TIME_SLUG = "analysis-life-satisfaction-bulgaria-2013-2025"
EU_SLUG = "analysis-life-satisfaction-eu-2025"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-04"
DIR = ROOT / "data" / "analysis" / SLUG
ESTAT_NEWS = "https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20250122-2"
CSO = ("https://www.cso.ie/en/releasesandpublications/ep/p-wbsilc/"
       "well-being-surveyonincomeandlivingconditionssilc2025/backgroundnotes")

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria is still the EU's least satisfied country, but no other has improved as much since 2013",
    "People in Bulgaria rate their lives 6.3 out of 10, up from 4.8 in 2013 and still the lowest score in the EU",
    "Young people in Bulgaria are almost as satisfied with life as the young elsewhere in the EU, while older people are far behind",
]
TITLE = TITLES[0]
DEK = "The gap with the EU average has narrowed from 2.2 points to 0.9. It is smallest among the young and widest among the old."
TOPIC = "Quality of life"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "life.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[int(r["period"])] = float(r["value"])
    EU = tp.EU
    A, B = 2013, 2025
    s = lambda k, g="BG": data[(k, g)]  # noqa: E731
    bg, eu = s("life"), s("life", EU)
    gap = lambda k, y=B: round(s(k, EU)[y] - s(k)[y], 1)  # noqa: E731
    rise = lambda k, g="BG": round(s(k, g)[B] - s(k, g)[A], 1)  # noqa: E731
    low = {y: ranks.order({g: s("life", g)[y] for g in EU_MEMBERS if y in s("life", g)}) for y in bg}
    top = low[B][::-1]
    rises = sorted(((rise("life", g), g) for g in EU_MEMBERS), reverse=True)
    ages = [("16 to 24", "age_Y16-24"), ("25 to 34", "age_Y25-34"), ("35 to 49", "age_Y35-49"), ("50 to 64", "age_Y50-64"),
            ("65 to 74", "age_Y65-74"), ("75 and over", "age_Y_GE75")]
    incomes = [("Poorest fifth", "income_QU1"), ("Second fifth", "income_QU2"), ("Middle fifth", "income_QU3"),
               ("Fourth fifth", "income_QU4"), ("Richest fifth", "income_QU5")]
    young, oldest, poor, rich = "age_Y16-24", "age_Y_GE75", "income_QU1", "income_QU5"
    city, rural = "place_DEG1", "place_DEG3"

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (sorted(bg) == [2013, 2018, 2021, 2022, 2023, 2024, 2025] and bg[A] == 4.8 and bg[B] == 6.3
          and all(r[0][0] == "BG" and r[0][1] < r[1][1] for r in low.values()) and len(low[A]) == len(low[B]) == 27
          and rises[0][1] == "BG" and rises[0][0] > rises[1][0] and rises[1][1] == "CY"
          and gap("life", A) == 2.2 and gap("life") == 0.9 and [y for y in sorted(bg) if bg[y] > 6][0] == 2024
          and bg[2018] < bg[2021] > bg[2022] < bg[2023] < bg[2024] < bg[B]
          and {g for g, v in top if v == top[0][1]} == {"RO", "FI"} and {g for g, _v in low[B][1:3]} == {"EL", "LV"}
          and low[B][1][1] == low[B][2][1] < low[B][3][1]
          and all(gap(k) < gap(j) for (_n, k), (_m, j) in zip(ages, ages[1:])) and gap(young) == 0.3
          and all(s(k)[B] < s(j)[B] for (_n, k), (_m, j) in zip(incomes, incomes[1:])) and s(rich)[B] < eu[B]
          and rise(poor) == max(rise(k) for _n, k in incomes) and s("low")[A] > 60 and 33 < s("low")[B] < 40
          and abs(s(rural, EU)[B] - s(city, EU)[B]) < 0.2 and s(city)[B] - s(rural)[B] > 0.7)
    if not ok:
        raise ValueError("analysis_life: the typed text no longer matches the data.")

    n1 = lambda x: f"{x:.1f}"  # noqa: E731
    hook = (f"An EU survey asks people how satisfied they are with their lives, from 0 (not at all) to 10 (completely). "
            f"In {B} the average answer in Bulgaria was {n1(bg[B])}. The EU average was {n1(eu[B])}.")
    lead = (f"Bulgaria has had the lowest score in the EU every time the question was asked. When it was first asked, in {A}, "
            f"the average was {n1(bg[A])}.")
    then_p = (f"In {A}, {s('low')[A]:.0f}% of people in Bulgaria gave their lives a score of 5 or less. The average rose to {n1(bg[2018])} in "
              f"2018 and {n1(bg[2021])} in 2021. It slipped to {n1(bg[2022])} in 2022 and has gone up every year since.")
    now_p = (f"In 2024 it passed 6 for the first time. By {B} the share of people giving 5 or less was down to "
             f"{s('low')[B]:.0f}%, and {s('high')[B]:.0f}% gave a 9 or a 10, compared with {s('high')[A]:.0f}% in {A}.")
    eu_p = (f"Between {A} and {B} Bulgaria's average went up by {n1(rises[0][0])} points. The next largest increase was in Cyprus, with "
            f"{n1(rises[1][0])}. The average for the whole EU changed little, from {n1(eu[A])} to {n1(eu[B])}.")
    eu2_p = (f"Even so, Bulgaria is still {n1(low[B][1][1] - bg[B])} points behind Greece and Latvia, the two countries just above it. Romania and "
             f"Finland share first place with {n1(top[0][1])}. Romania is one of the EU's poorer members, so a country's income does not "
             f"settle the order on its own.")
    age_p = (f"People aged 16 to 24 in Bulgaria gave their lives {n1(s(young)[B])}, only {n1(gap(young))} points below the EU average for "
             f"their age. The gap grows with each older group. Among people aged 75 and over it is {n1(gap(oldest))} points.")
    age2_p = (f"Older people in Bulgaria have become more satisfied as well. In {A} those aged 75 and over gave their lives "
              f"{n1(s(oldest)[A])} on average.")
    money_p = (f"The poorest fifth of people in Bulgaria gave their lives {n1(s(poor)[B])} in {B} and the richest fifth {n1(s(rich)[B])}. The same "
               f"pattern exists across the EU, but even the richest fifth in Bulgaria is slightly below the average for all people in the EU.")
    money2_p = (f"The poorest have gained the most. Their average was {n1(s(poor)[A])} in {A}, so it has risen by {n1(rise(poor))} points, "
                f"while the average of the richest fifth rose by {n1(rise(rich))}.")
    place_p = (f"Where people live matters too. In Bulgaria's cities the average was {n1(s(city)[B])}, and in rural areas it was "
               f"{n1(s(rural)[B])}. Across the EU there is almost no difference between the two.")
    why_p = "The survey records how people feel but not the reason."
    why2_p = ("says age, education, family and money can all play a part. People in different countries may also use the scale "
              "differently, so changes within one country over time are easier to read than small differences between countries.")

    got = _date(meta["retrieved"])
    m = meta["series"]
    url = lambda k: tp.BROWSER.format(m[k]["dataset"])  # noqa: E731
    src = lambda k: f"Eurostat, dataset {m[k]['dataset']}, retrieved {got}"  # noqa: E731
    pts = lambda d: [{"period": str(y), "value": x, "status": ""} for y, x in sorted(d.items())]  # noqa: E731
    opt = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=n1, hover_label=str, floor_zero=True,
               axis=[str(y) for y in range(A, B + 1)])
    two = [{"name": "Bulgaria", "key": "bg", "points": pts(bg)}, {"name": "EU", "key": "ea", "points": pts(eu)}]
    t1 = f"Satisfaction with life from 0 to 10, Bulgaria and EU, {A} to {B}"
    shown = lambda ys: (lambda p: p if int(p) in ys else "")  # noqa: E731
    c1 = (line_chart(two, t1, 720, 340, "wide", x_label=shown(set(bg)), **opt)
          + line_chart(two, t1, 360, 280, "narrow", x_label=shown({2013, 2018, 2021, 2025}), **opt))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU average '
          '<span class="hint">People aged 16 and over. There are no figures for 2014 to 2017, 2019 and 2020, and none for the EU in 2021.</span>')
    t2 = f"Satisfaction with life from 0 to 10 in EU countries, {B}"
    c2 = f'<ol class="ranking">\n{ranks.bars(top, n1)}\n</ol>'

    def table(head: str, rows: list) -> str:
        body = "\n".join(f'<tr><th scope="row">{name}</th><td>{n1(s(k)[A])}</td><td>{n1(s(k)[B])}</td><td>{n1(s(k, EU)[B])}</td></tr>'
                         for name, k in rows)
        return f"""<div class="table-wrap">
    <table>
      <thead><tr><th scope="col">{head}</th><th scope="col">Bulgaria, {A}</th><th scope="col">Bulgaria, {B}</th><th scope="col">EU, {B}</th></tr></thead>
      <tbody>
{body}
      </tbody>
    </table>
    </div>"""
    ds = lambda k: (f'<a href="{url(k)}">{e(m[k]["label"])}</a> ({m[k]["dataset"]}), updated '  # noqa: E731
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
      <span class="num">{n1(bg[B])}</span>
      <span class="num-label">How people in Bulgaria rated their lives in {B}, on a scale from 0 to 10</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>From {n1(bg[A])} in {A} to {n1(bg[B])} in {B}</h2>
    <div class="prose"><p>{e(then_p)}</p>
    <p>{e(now_p)}</p></div>
    {embed.block(TIME_SLUG, PATH, t1, l1, c1, src("life"), url("life"))}
  </section>

  <section class="block">
    <h2>Bulgaria and the other EU countries</h2>
    <div class="prose"><p>{e(eu_p)}</p>
    <p>{e(eu2_p)}</p></div>
    {embed.visual(EU_SLUG, PATH, t2, c2, legend=f"Average answer of people aged 16 and over. EU average: {n1(eu[B])}.", source=src("life"), source_url=url("life"))}
  </section>

  <section class="block">
    <h2>The young are close to the EU average</h2>
    <div class="prose"><p>{e(age_p)}</p>
    <p>{e(age2_p)}</p></div>
    {table("Age", ages)}
  </section>

  <section class="block">
    <h2>How much income and place matter</h2>
    <div class="prose"><p>{e(money_p)}</p>
    <p>{e(money2_p)}</p></div>
    {table("Household income", incomes)}
    <div class="prose" style="margin-top:1.25rem"><p>{e(place_p)}</p></div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>What the scores leave out</h2>
      <p>{e(why_p)} <a href="{ESTAT_NEWS}">Eurostat</a> {e(why2_p)}</p>
    </div>
    <p class="note">Newer figures appear on our <a href="/quality-of-life/">quality of life</a> page.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, {ds('life')}; {ds(poor)}; {ds('low')}.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>The figures come from the EU survey on income and living conditions (EU-SILC), which the National Statistical Institute runs in
    Bulgaria. Differences are our calculations from the published averages, which have one decimal. Eurostat groups the answers into low,
    medium and high. Ireland's statistics office <a href="{CSO}">describes these groups</a> as 0 to 5, 6 to 8, and 9 and 10. Eurostat marks
    the {A} figures for the EU and several countries as less reliable, and the series has breaks in some countries, but not in Bulgaria.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The data is from Eurostat (&copy; European Union).</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TIME_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
