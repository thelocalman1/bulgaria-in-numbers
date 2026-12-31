"""Article: more people move to Bulgaria than leave it (January 3, 2027).

Figures come from data/analysis/migration-2025/ (freeze_jan_2027_articles.py): NSI, and Eurostat for births,
deaths and the revised migration figures. The text goes from 2015 to 2025, then says who came, what the
count misses and why the population still shrinks.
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
import seo
import topic_page as tp
from analysis_photo import photo_html, photo_entry

SLUG = "migration-2025"
FLOW_SLUG = "analysis-migration-bulgaria-2015-2025"
BG_SLUG = "analysis-bulgarians-returning-2015-2025"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-03"
DIR = ROOT / "data" / "analysis" / SLUG

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "More people are moving to Bulgaria than leaving it, but the population is still shrinking",
    "Bulgaria gained 35,085 people through migration in 2025 and lost 49,238 because deaths outnumbered births",
    "Bulgarians coming home now outnumber those moving away by nearly four to one, official records show",
]
TITLE = TITLES[0]
DEK = "Nearly 45,000 people came in 2025, and two in five of them were Bulgarian citizens."
TOPIC = "Population"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "migration.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault(r["series"], {})[int(r["period"])] = float(r["value"])
    A, B, P = 2015, 2025, 2023     # first year, latest year, year with the most arrivals
    came, left, net = data["immigrants"], data["emigrants"], data["net"]
    home, away = data["immigrants_bulgarian"], data["emigrants_bulgarian"]
    noneu, eu = data["immigrants_non_eu"][B], data["immigrants_eu"][B]
    share = lambda x: 100 * x / came[B]  # noqa: E731
    births, deaths, natural, jan = data["LBIRTH"][B], data["DEATH"][B], data["NATGROW"][B], data["JAN"]
    fall = jan[B] - jan[B + 1]
    span = range(A, B + 1)
    before = range(A, 2020)
    nsi_gap = -sum(net[y] for y in before) / len(before)
    rev_gap = -sum(data["CNMIGRAT"][y] for y in before) / len(before)
    src_share = [data[f"from_{c}"][B] for c in ("turkey", "ukraine", "germany")]

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (all(net[y] < 0 for y in range(2010, 2020)) and all(net[y] > 0 for y in range(2020, B + 1))
          and net[B] == 35085 and natural == -49238 == births - deaths and net[B] + natural == -fall
          and max(came, key=came.get) == P and came[P] > came[2024] > came[B] and 44_500 < came[B] < 45_000
          and 38 < share(home[B]) < 41 and home[B] + noneu + eu == came[B] and 3.7 < home[B] / away[B] < 3.95
          and all(home[y] < away[y] for y in range(2012, 2020)) and home[2021] < away[2021]
          and all(home[y] > away[y] for y in range(2022, B + 1)) and home[2020] > away[2020]
          and min(away[y] for y in span if y != 2020) == away[B] and data["CNMIGRAT"][B] == net[B]
          and 40_000 < rev_gap < 50_000 and nsi_gap < 6_000 and 1.9 < deaths / births < 2
          and all(jan[y + 1] < jan[y] for y in span))
    if not ok:
        raise ValueError("analysis_migration: the typed text no longer matches the data.")

    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    k0 = lambda x: f"{round(x, -3):,.0f}"  # noqa: E731
    hook = (f"In {B}, {n0(came[B])} people moved to Bulgaria from abroad and {n0(left[B])} moved away, according to the National "
            f"Statistical Institute (NSI). Migration added {n0(net[B])} people to the country.")
    lead = (f"The population still fell by {n0(fall)} over the year, because deaths outnumbered births by {n0(-natural)}.")
    then_p = (f"For years, more people left Bulgaria than moved to it. NSI recorded this every year from 2010 to 2019. In {A}, "
              f"{n0(came[A])} people came and {n0(left[A])} left.")
    turn_p = (f"In 2020, the first year of the pandemic, departures dropped sharply, and arrivals have been higher than departures ever since. "
              f"They reached a peak of {n0(came[P])} in {P}. In the two years after that fewer people came, but fewer left as well.")
    who_p = (f"The largest group in {B} were people with citizenship from outside the EU. Bulgarian citizens came second, and the rest "
             f"were citizens of other EU countries.")
    from_p = (f"NSI also looks at where people came from. A quarter of them ({src_share[0]:.1f}%) moved from T\u00fcrkiye, {src_share[1]:.1f}% from Ukraine "
              f"and {src_share[2]:.1f}% from Germany. For its size, the province of Kardzhali in the south, near the borders with Greece and T\u00fcrkiye, gained the "
              f"most from migration, followed by Burgas and Varna on the Black Sea.")
    bg_p = (f"For Bulgarian citizens the change came later. In 2019, {n0(away[2019])} of them moved abroad and {n0(home[2019])} came back. After "
            f"the disruption of the pandemic, returns have been higher than departures every year since 2022. In {B}, {n0(home[B])} Bulgarians "
            f"came home and {n0(away[B])} moved away.")
    miss_p = ("These figures count people who officially change their address. Many Bulgarians who go abroad to work or study never do that, "
              "so the real number of departures is higher.")
    miss2_p = (f"The census of 2021 showed how large the difference can be. For {A} to 2019, the yearly records had Bulgaria losing about "
               f"{k0(nsi_gap)} people a year through migration. After the census, the estimate for the same years was raised to about "
               f"{k0(rev_gap)} a year. The figures since 2022 have not been checked against a census yet.")
    pop_p = (f"In {B}, {n0(births)} babies were born in Bulgaria and {n0(deaths)} people died, so there were {n0(-natural)} more deaths than "
             f"births. Migration made up for {n0(net[B])} of that. The remaining {n0(fall)} is how much the population fell.")
    pop2_p = (f"On January 1, {B + 1}, Bulgaria had {n0(jan[B + 1])} residents. Without migration, the decline in {B} would have been more than "
              f"three times as large.")

    if not 3 < -natural / fall < 4:
        raise ValueError("analysis_migration: 'more than three times' no longer holds.")

    mg, pm = meta["migration"], meta["population"]
    got = _date(mg["retrieved"])
    years = lambda n: (lambda p: p if (int(p) - A) % n == 0 else "")  # noqa: E731
    line = lambda d: [{"period": str(y), "value": d[y], "status": ""} for y in span]  # noqa: E731
    opt = dict(tick_fmt=lambda t: f"{t / 1000:g}k" if t else "0", value_fmt=n0, hover_label=str, floor_zero=True)

    def chart(a: tuple, b: tuple, title: str) -> str:
        two = [{"name": a[0], "key": "bg", "points": line(a[1])}, {"name": b[0], "key": "ea", "points": line(b[1])}]
        return (line_chart(two, title, 720, 340, "wide", x_label=years(1), **opt)
                + line_chart(two, title, 360, 280, "narrow", x_label=years(5), **opt))
    t1 = f"People who moved to Bulgaria and away from it, {A} to {B}"
    c1 = chart(("Moved to Bulgaria", came), ("Moved away", left), t1)
    l1 = ('<span class="key s-bg"></span>Moved to Bulgaria <span class="key s-ea"></span>Moved away '
          '<span class="hint">People per year, all citizenships.</span>')
    t2 = f"Bulgarian citizens who came back and who moved abroad, {A} to {B}"
    c2 = chart(("Came back", home), ("Moved abroad", away), t2)
    l2 = ('<span class="key s-bg"></span>Came back <span class="key s-ea"></span>Moved abroad '
          '<span class="hint">Bulgarian citizens per year.</span>')
    rows = "\n".join(f'<tr><th scope="row">{name}</th><td>{n0(x)}</td><td>{share(x):.1f}%</td></tr>' for name, x in [
        ("Citizens of countries outside the EU", noneu), ("Bulgarian citizens", home[B]), ("Citizens of other EU countries", eu), ("All", came[B])])

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{n0(came[B])}</span>
      <span class="num-label">People who moved to Bulgaria in {B}. In the same year {n0(left[B])} moved away</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Until 2019 more people left than came</h2>
    <div class="prose"><p>{e(then_p)}</p>
    <p>{e(turn_p)}</p></div>
    {embed.block(FLOW_SLUG, PATH, t1, l1, c1, f"National Statistical Institute (NSI), {mg['age']['file']}, retrieved {got}", mg["age"]["page"])}
  </section>

  <section class="block">
    <h2>Who came in {B}</h2>
    <div class="prose"><p>{e(who_p)}</p></div>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">People who moved to Bulgaria in {B}</th><th scope="col">Number</th><th scope="col">Share</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <div class="prose" style="margin-top:1.25rem"><p>{e(from_p)}</p></div>
  </section>

  <section class="block">
    <h2>More Bulgarians now come back than move away</h2>
    <div class="prose"><p>{e(bg_p)}</p></div>
    {embed.block(BG_SLUG, PATH, t2, l2, c2, f"National Statistical Institute (NSI), {mg['citizenship']['file']}, retrieved {got}", mg["citizenship"]["page"])}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Some departures are never recorded</h2>
      <p>{e(miss_p)}</p>
      <p>{e(miss2_p)}</p>
      <h2>Why the population is still shrinking</h2>
      <p>{e(pop_p)}</p>
      <p>{e(pop2_p)}</p>
    </div>
    <p class="note">Newer figures appear on our <a href="/migration/">migration</a> and <a href="/population/">population</a> pages.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Arrivals and departures</dt><dd>National Statistical Institute, <a href="{e(mg['age']['page'])}">{e(mg['age']['title'])}</a> and
      <a href="{e(mg['citizenship']['page'])}">{e(mg['citizenship']['title'])}</a>.</dd>
      <dt>Countries and provinces</dt><dd>National Statistical Institute, <a href="{e(meta['nsi']['url'])}">{e(meta['nsi']['title'])}</a>.</dd>
      <dt>Population, births, deaths and revised migration</dt><dd>Eurostat, <a href="{tp.BROWSER.format('demo_gind')}">{e(pm['dataset_label'])}</a>
      (demo_gind), updated {_date(pm['eurostat_updated'])}.</dd>
      <dt>Retrieved</dt><dd>{_date(meta['frozen'])}</dd>
    </dl>
    <p>Shares and yearly averages are our calculations. NSI counts stateless people and people whose citizenship is unknown as citizens of
    countries outside the EU. Eurostat's revised figure is net migration plus statistical adjustment, which is the change in population that
    births and deaths do not explain.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The data is from the National Statistical Institute and Eurostat
    (&copy; European Union).</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "the National Statistical Institute and Eurostat", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": FLOW_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
