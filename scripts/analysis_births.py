"""Analysis article: the EU's highest fertility rate and a record low number of births (December 31, 2026).

Every figure comes from data/analysis/births-2025/ (freeze_births_article.py): Eurostat, plus NSI's
yearly release for 2025, which Eurostat's fertility table does not cover yet.

Comparisons start in 2015. Eurostat's counts of women drop between January 2012 and January 2013,
where the figures were recalculated after a census, so earlier years are not comparable by age.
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

SLUG = "births-2025"
INDEX_SLUG = "analysis-births-and-young-women-2015-2025"
FRANCE_SLUG = "analysis-fertility-bulgaria-france-2000-2024"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2026-12-31"
DIR = ROOT / "data" / "analysis" / SLUG

ESTAT_NEWS = "https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20260306-1"
NOVINITE = "https://www.novinite.com/articles/238273/"
SOFIA_GLOBE = "https://sofiaglobe.com/2026/03/06/eurostat-bulgaria-had-eus-highest-fertility-rate-in-2024/"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria tops the EU in children per woman, but it has 30% fewer young women than in 2015",
    "Bulgaria had the EU's highest fertility rate in 2024 and its own lowest number of births a year later",
    "Births in Bulgaria fell to a record low of 50,241, and this time a shortage of young women explains only part of it",
]
TITLE = TITLES[2]
DEK = "A year earlier the country had the highest fertility rate in the EU."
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
    with (DIR / "births.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[int(r["period"])] = float(r["value"])
    s = lambda k, g="BG": data[(k, g)]  # noqa: E731
    A, B, L = 2015, 2025, 2024     # first year, latest year, latest year for rates in all EU countries
    births, fert = s("births"), s("fertility")
    ages = lambda a, b: range(a, b)  # noqa: E731
    women = lambda y, a, b: sum(s(f"women_Y{i}")[y] for i in ages(a, b))  # noqa: E731
    chg = lambda new, old: 100 * (new / old - 1)  # noqa: E731

    def modeled(rates: int, people: int) -> float:
        """Births if women had the birth rates of one year and the numbers (average of two Januaries) of another."""
        return sum(s(f"rate_by_age_Y{i}")[rates] * (s(f"women_Y{i}")[people] + s(f"women_Y{i}")[people + 1]) / 2
                   for i in ages(15, 50))
    d_births = chg(births[B], births[A])
    w0, w1 = women(A, 20, 35), women(B, 20, 35)
    d_young = chg(w1, w0)
    d_all = chg(women(B, 15, 50), women(A, 15, 50))
    share = 100 * sum(s(f"births_by_age_Y{a}-{a + 4}")[L] for a in (20, 25, 30)) / s("births_by_age_TOTAL")[L]
    old_rates = modeled(A, L)
    rank = lambda k, y, hi: ranks.order({g: s(k, g)[y] for g in EU_MEMBERS if y in s(k, g)}, high_first=hi)  # noqa: E731
    r24, first = rank("fertility", L, True), rank("first_birth_age", L, False)
    nsi = {k: s("nsi_" + k)[B] for k in ("fertility", "births", "deaths", "women_15_49_dec31", "first_birth_age_sliven",
                                         "first_birth_age_sofia", "birth_rate_sliven", "birth_rate_smolyan")}
    girls = sum(s("girls_born")[y] for y in range(1995, 2000))
    now_25_29, now_15_19 = women(B, 25, 30), women(B, 15, 20)
    gone = -chg(now_25_29, girls)
    d25, d25_rate = chg(births[B], births[L]), chg(nsi["fertility"], s("nsi_fertility")[L])
    d25_women = chg(nsi["women_15_49_dec31"], women(B, 15, 50))
    d25_young = chg(w1, women(L, 20, 35))
    fr = s("fertility", "FR")

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (len(r24) == 27 and [g for g, _x in r24[:3]] == ["BG", "FR", "SI"] and r24[-1][0] == "MT"
          and rank("fertility", 2023, True)[0][0] == "BG" and min(births.values()) == births[B] == 50241 == nsi["births"]
          and min(births) == 1960 and round(-d_young) == 30 and -d_births < -d_young and fert[L] > fert[A]
          and s("nsi_fertility")[L] == fert[L] and first[0][0] == "BG" and len(first) == 27 and first[0][1] < first[1][1]
          and 49_500 < old_rates < 50_500 and abs(modeled(L, L) / births[L] - 1) < 0.01
          and abs(modeled(A, A) / births[A] - 1) < 0.01
          and -6.5 < d25 < -5.5 and -5.5 < d25_rate < -4.5 and -1.5 < d25_women < 0
          and now_15_19 > now_25_29 and max((births[y], y) for y in range(1995, 2026))[1] == 2009
          and min((births[y], y) for y in range(1960, 2015))[1] == 1997 and 65 < share < 72
          and fr[2010] > fert[2010] and max(fr[y] for y in range(2015, 2025)) == fr[2015]
          and fr[A] - fr[L] > 0.3)
    if not ok:
        raise ValueError("analysis_births: the typed text no longer matches the data.")

    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    r2 = lambda x: f"{x:.2f}"  # noqa: E731
    th = lambda x: f"{round(x, -3):,.0f}"  # noqa: E731
    hook = (f"Women in Bulgaria had more children in {L} than women anywhere else in the European Union, at a rate of "
            f"{r2(fert[L])} per woman. A year later the country recorded {n0(births[B])} births, the fewest in Eurostat's "
            f"records, which go back to 1960.")
    lead = (f"The rate says how many children each woman has, and the number of births also depends on how many women there "
            f"are. Bulgaria had {-d_young:.0f}% fewer women aged 20 to 34 in {B} than in {A}.")

    women_p = (f"About {share:.0f}% of babies born in Bulgaria in {L} had a mother aged 20 to 34. There were {n0(w0)} women of "
               f"that age in the country at the start of {A} and {n0(w1)} at the start of {B}. Births fell more slowly over the "
               f"same years, by {-d_births:.0f}%, because the rate per woman went up from {r2(fert[A])} in {A} to "
               f"{r2(fert[L])} in {L}.")
    model_p = (f"The two effects can be separated. If women in {L} had been having children at the rates of {A}, there would "
               f"have been about {th(old_rates)} births that year. The actual number was {n0(births[L])}.")
    small_p = (f"Women who were 25 to 29 at the start of {B} were born between 1995 and 1999. Births had collapsed during the "
               f"economic crisis of the 1990s, from {n0(births[1990])} in 1990 to {n0(births[1997])} in 1997, which remained "
               f"the lowest figure until {next(y for y in range(1998, 2026) if births[y] < births[1997])}.")
    gone_p = (f"About {th(girls)} girls were born in Bulgaria in those five years, and {n0(now_25_29)} women of that "
              f"age lived in the country at the start of {B}, {gone:.0f}% fewer. The gap comes from emigration, deaths "
              f"and corrections made after censuses, and these figures do not show how much each contributed.")
    france_p = (f"Bulgaria reached first place with a small increase. Its rate rose by {fert[L] - fert[A]:.2f} between {A} "
                f"and {L}, while the rate in France, for years the highest in the EU, fell from {r2(fr[A])} to {r2(fr[L])}. "
                f"Bulgaria has been alone at the top since 2023. The EU average dropped to 1.34 in {L}, "
                f"<a href=\"{ESTAT_NEWS}\">according to Eurostat</a>, the lowest since its series began in 2001.")
    early_p = (f"Mothers in Bulgaria are also the youngest in the EU. The average age at the birth of a first child was "
               f"{first[0][1]:.1f} in {L}, against {first[-1][1]:.1f} in Italy, by Eurostat's count. No EU country reaches the "
               f"2.1 children per woman that would keep a population stable without migration.")
    now_p = (f"The latest drop looks different. Births fell by {-d25:.0f}% in {B}, or {n0(births[L] - births[B])} babies, although "
             f"the number of women aged 15 to 49 went down by only {-d25_women:.0f}% during the year. Bulgaria's National "
             f"Statistical Institute (NSI) puts the {B} rate at {r2(nsi['fertility'])} children per woman, compared with "
             f"{r2(fert[L])} in {L}. Most of the decline therefore came from women having fewer children that year. The figures "
             f"do not say why, and a rate can also dip when people postpone having children.")
    rank_p = (f"Whether Bulgaria kept first place in {B} is not known yet, because Eurostat has not published rates for that "
              f"year. Deaths outnumbered births by {n0(nsi['deaths'] - nsi['births'])}, and the population shrank for that "
              f'reason even though more people moved in than left, as <a href="{NOVINITE}">Novinite reported</a> in April.')
    region_p = (f"Birth rates differ widely between provinces. Sliven had {nsi['birth_rate_sliven']:.1f} births per "
                f"1,000 people in {B}, the most in the country, and Smolyan had {nsi['birth_rate_smolyan']:.1f}, the fewest. Women "
                f"in Sliven had their first child at {nsi['first_birth_age_sliven']:.1f} on average and women in Sofia at "
                f"{nsi['first_birth_age_sofia']:.1f}.")
    next_p = (f"The next generation is somewhat larger. Births recovered in the 2000s and peaked at {n0(births[2009])} in 2009, and "
              f"{n0(now_15_19)} women aged 15 to 19 lived in Bulgaria at the start of {B}, {chg(now_15_19, now_25_29):.0f}% more "
              f"than those aged 25 to 29. They will reach their late twenties around 2035. How many babies are born then "
              f"depends on how many of them stay and on how many children they decide to have.")

    got = _date(meta["retrieved"])
    m = meta["series"]
    url = lambda k: tp.BROWSER.format(m[k]["dataset"])  # noqa: E731
    years = lambda n: (lambda p: p if int(p) % n == 0 else "")  # noqa: E731
    pts = lambda d: [{"period": str(y), "value": x, "status": ""} for y, x in sorted(d.items())]  # noqa: E731
    span = range(A, B + 1)

    t1 = f"Births and women aged 20 to 34 in Bulgaria, {A} to {B}, {A} = 100"
    c_series = [{"name": "Births", "key": "bg", "points": pts({y: 100 * births[y] / births[A] for y in span})},
                {"name": "Women 20-34", "key": "ea", "points": pts({y: 100 * women(y, 20, 35) / w0 for y in span})}]
    o1 = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=lambda x: f"{x:.0f}", hover_label=str, floor_zero=False, pad_r=100)
    c1 = (line_chart(c_series, t1, 720, 340, "wide", x_label=years(1), **o1)
          + line_chart(c_series, t1, 360, 280, "narrow", x_label=years(5), **o1))
    l1 = ('<span class="key s-bg"></span>Births <span class="key s-ea"></span>Women aged 20 to 34 on January 1 '
          f'<span class="hint">Index, {A} = 100. The scale does not start at zero.</span>')

    t2 = f"Children per woman in Bulgaria and France, 2000 to {L}"
    f_series = [{"name": "Bulgaria", "key": "bg", "points": pts(fert)}, {"name": "France", "key": "ea", "points": pts(fr)}]
    o2 = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=r2, hover_label=str, floor_zero=False)
    c2 = (line_chart(f_series, t2, 720, 340, "wide", x_label=years(4), **o2)
          + line_chart(f_series, t2, 360, 280, "narrow", x_label=years(8), **o2))
    l2 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>France '
          f'<span class="hint">Total fertility rate. The {L} figure for France is provisional. The scale does not start at zero.</span>')

    sg = lambda x: ("+" if x > 0 else "\u2212") + f"{abs(x):.0f}%"  # noqa: E731
    rows = []
    for a in range(15, 50, 5):
        wa, wb = women(A, a, a + 5), women(B, a, a + 5)
        ba, bb = (s(f"births_by_age_Y{a}-{a + 4}")[y] for y in (A, L))
        rows.append(f'<tr><th scope="row">{a} to {a + 4}</th><td>{n0(wa)}</td><td>{n0(wb)}</td><td>{sg(chg(wb, wa))}</td>'
                    f'<td>{n0(ba)}</td><td>{n0(bb)}</td><td>{sg(chg(bb, ba))}</td></tr>')
    table = "\n".join(rows)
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
      <span class="num">{n0(births[B])}</span>
      <span class="num-label">Babies born in Bulgaria in {B}. In {A} there were {n0(births[A])}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The number of young women fell faster than births</h2>
    <div class="prose"><p>{e(women_p)}</p>
    <p>{e(model_p)}</p></div>
    {embed.block(INDEX_SLUG, PATH, t1, l1, c1, f"Eurostat, datasets demo_gind and demo_pjan, retrieved {got}", url("women"))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>The small generation of the 1990s</h2>
      <p>{e(small_p)}</p>
      <p>{e(gone_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>First place came as France fell</h2>
    <div class="prose"><p>{france_p}</p>
    <p>{e(early_p)}</p></div>
    {embed.block(FRANCE_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset demo_find, retrieved {got}", url("fertility"))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>In {B} the rate dropped too</h2>
      <p>{e(now_p)}</p>
      <p>{rank_p}</p>
      <h2>Sliven and Smolyan at opposite ends</h2>
      <p>{e(region_p)}</p>
      <h2>A larger group turns 25 in the 2030s</h2>
      <p>{e(next_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Women and births by age</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Age</th><th scope="col">Women, {A}</th><th scope="col">Women, {B}</th><th scope="col">Change</th><th scope="col">Births, {A}</th><th scope="col">Births, {L}</th><th scope="col">Change</th></tr></thead>
      <tbody>
{table}
      </tbody>
    </table>
    </div>
    <p class="note">Women living in Bulgaria on January 1. Births by the mother's age are available up to {L}. Newer figures
    appear on our <a href="/births-and-families/">births and families</a> and <a href="/population/">population</a> pages.</p>
  </section>

  <section class="block two">
    <div>
      <h2>How the fertility rate is worked out</h2>
      <p>Statisticians take the birth rates of women at every age in one year and add them up. The result is the number of
      children a woman would have if those rates stayed the same throughout her life. It is not affected by how many women
      there are.</p>
    </div>
    <div>
      <h2>Why the comparison starts in {A}</h2>
      <p>Bulgaria's population figures were recalculated after its censuses, and the number of women of childbearing age drops
      abruptly between 2012 and 2013 in Eurostat's table. The years from {A} on avoid that jump.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, {ds('fertility')}; {ds('births')}; {ds('births_by_age')}; {ds('women')}; {ds('rate_by_age')}.</dd>
      <dt>National data</dt><dd>National Statistical Institute, <a href="{e(meta['nsi']['url'])}">{e(meta['nsi']['title'])}</a>: the
      {B} fertility rate, deaths, women aged 15 to 49 at the end of {B} and the figures for provinces.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>News reports</dt><dd>EU average for {L}: Eurostat, March 6, 2026, also reported by
      <a href="{SOFIA_GLOBE}">The Sofia Globe</a>. Population in {B}: Novinite, April 29, 2026.</dd>
    </dl>
    <p>The changes in percent and the estimate of births at {A} rates are our calculations. For the estimate, the {A} birth rate at
    each age from 15 to 49 is multiplied by the average number of women of that age in {L}.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat and the National Statistical Institute", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": INDEX_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
