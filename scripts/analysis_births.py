"""Analysis article: the EU's highest fertility rate and a record low number of births (December 31, 2026).

Every figure comes from data/analysis/births-2025/ (freeze_births_article.py): Eurostat, plus NSI's
yearly release for 2025, which Eurostat's fertility table does not cover yet.

The text goes from 2015 to 2025 and then to what comes next. Comparisons start in 2015. Eurostat's counts of women drop between January 2012 and January 2013,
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
BIRTHS_SLUG = "analysis-births-bulgaria-2015-2025"
WOMEN_SLUG = "analysis-young-women-bulgaria-2015-2025"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2026-12-31"
DIR = ROOT / "data" / "analysis" / SLUG

ESTAT_NEWS = "https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20260306-1"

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
    P = 2023                       # the year the rate per woman peaked
    births, fert = s("births"), s("fertility")
    women = lambda y, a, b: sum(s(f"women_Y{i}")[y] for i in range(a, b))  # noqa: E731
    chg = lambda new, old: 100 * (new / old - 1)  # noqa: E731

    d_births = chg(births[B], births[A])
    w0, w1 = women(A, 20, 35), women(B, 20, 35)
    d_young = chg(w1, w0)
    share = 100 * sum(s(f"births_by_age_Y{a}-{a + 4}")[L] for a in (20, 25, 30)) / s("births_by_age_TOTAL")[L]
    rank = lambda k, y, hi: ranks.order({g: s(k, g)[y] for g in EU_MEMBERS if y in s(k, g)}, high_first=hi)  # noqa: E731
    r24, first = rank("fertility", L, True), rank("first_birth_age", L, False)
    nsi = {k: s("nsi_" + k)[B] for k in ("fertility", "births", "deaths", "women_15_49_dec31", "first_birth_age_sliven",
                                         "first_birth_age_sofia", "birth_rate_sliven", "birth_rate_smolyan")}
    now_25_29, now_15_19 = women(B, 25, 30), women(B, 15, 20)
    d25, d25_rate = chg(births[B], births[L]), chg(nsi["fertility"], s("nsi_fertility")[L])
    d25_women = chg(nsi["women_15_49_dec31"], women(B, 15, 50))
    fr = s("fertility", "FR")

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (len(r24) == 27 and [g for g, _x in r24[:3]] == ["BG", "FR", "SI"] and r24[-1][0] == "MT"
          and rank("fertility", 2023, True)[0][0] == "BG" and min(births.values()) == births[B] == 50241 == nsi["births"]
          and min(births) == 1960 and round(-d_young) == 30 and -d_births < -d_young and fert[L] > fert[A]
          and s("nsi_fertility")[L] == fert[L] and first[0][0] == "BG" and len(first) == 27 and first[0][1] < first[1][1]
          and -6.5 < d25 < -5.5 and -5.5 < d25_rate < -4.5 and -1.5 < d25_women < 0
          and now_15_19 > now_25_29 and max((births[y], y) for y in range(1995, 2026))[1] == 2009
          and min((births[y], y) for y in range(1960, 2015))[1] == 1997 and 65 < share < 72
          and fr[2010] > fert[2010] and max(fr[y] for y in range(2015, 2025)) == fr[2015]
          and fr[A] - fr[L] > 0.3 and max(y for y in fert if fert[y] == max(fert.values())) == P
          and chg(fert[L], fert[P]) < -4 and -2.5 < chg(women(B, 15, 50), women(P, 15, 50)) < -1.4)
    if not ok:
        raise ValueError("analysis_births: the typed text no longer matches the data.")

    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    r2 = lambda x: f"{x:.2f}"  # noqa: E731
    hook = (f"In {A}, {n0(births[A])} babies were born in Bulgaria. By {B} the number had fallen to {n0(births[B])}, a drop of "
            f"{-d_births:.0f}% and the lowest in Eurostat's records, which go back to 1960.")
    lead = ("For most of those ten years the reason was that Bulgaria had fewer young women. Since 2024 there is a second reason: "
            "women have also been having fewer children.")
    women_p = (f"Most babies in Bulgaria are born to women aged 20 to 34. At the start of {A} there were {n0(w0)} women of that "
               f"age in the country. By the start of {B} there were {n0(w1)}, which is {-d_young:.0f}% fewer.")
    small_p = ("Many of today's young women were born in the late 1990s, when an economic crisis brought births down sharply. That "
               "generation was small from the start, and it became smaller as people moved abroad.")
    rate_p = (f"While the number of young women was falling, each of them was having slightly more children. The average went "
              f"from {r2(fert[A])} children per woman in {A} to {r2(fert[P])} in {P}. Without that increase, births would have "
              f"fallen even faster.")
    now_p = (f"The average then dropped to {r2(fert[L])} in {L} and to {r2(nsi['fertility'])} in {B}. Births went from "
             f"{n0(births[P])} in {P} to {n0(births[B])} in {B}, a fall of {-chg(births[B], births[P]):.0f}% in two years. The "
             f"number of women of childbearing age went down by only {-chg(women(B, 15, 50), women(P, 15, 50)):.0f}% over that "
             f"time, so most of the recent decline comes from women having fewer children.")
    why_p = ("The figures do not say why. Some people may only be having children later, which lowers the average for a while. "
             f'Even after the first drop, Bulgaria had <a href="{ESTAT_NEWS}">the highest average in the EU</a> in {L}. Eurostat has not '
             f"published {B} figures for other countries yet.")
    next_p = (f"The generation that is now in its late teens is larger. At the start of {B} Bulgaria had {n0(now_15_19)} women aged "
              f"15 to 19, compared with {n0(now_25_29)} aged 25 to 29. They will reach their late twenties around 2035. How many "
              f"babies are born then depends on how many of them stay and on how many children they decide to have.")

    got = _date(meta["retrieved"])
    m = meta["series"]
    url = lambda k: tp.BROWSER.format(m[k]["dataset"])  # noqa: E731
    years = lambda n: (lambda p: p if int(p) % n == 0 else "")  # noqa: E731
    pts = lambda d: [{"period": str(y), "value": x, "status": ""} for y, x in sorted(d.items())]  # noqa: E731
    span = range(A, B + 1)
    opt = dict(tick_fmt=lambda t: f"{t / 1000:g}k" if t else "0", value_fmt=n0, hover_label=str, floor_zero=True)

    def chart(name: str, values: dict, title: str) -> str:
        s1 = [{"name": name, "key": "bg", "points": pts(values)}]
        return (line_chart(s1, title, 720, 340, "wide", x_label=years(1), **opt)
                + line_chart(s1, title, 360, 280, "narrow", x_label=years(5), **opt))
    t1 = f"Babies born in Bulgaria each year, {A} to {B}"
    c1 = chart("Births", {y: births[y] for y in span}, t1)
    l1 = '<span class="key s-bg"></span>Births <span class="hint">Number of babies born alive.</span>'
    t2 = f"Women aged 20 to 34 living in Bulgaria, {A} to {B}"
    c2 = chart("Women", {y: women(y, 20, 35) for y in span}, t2)
    l2 = '<span class="key s-bg"></span>Women aged 20 to 34 <span class="hint">Number on January 1 of each year.</span>'

    rows = "\n".join(
        f'<tr><th scope="row">{name}</th><td>{fmt(a)}</td><td>{fmt(b)}</td><td>{fmt(c)}</td></tr>' for name, a, b, c, fmt in [
            ("Babies born", births[A], births[P], births[B], n0),
            ("Women aged 20 to 34, January 1", w0, women(P, 20, 35), w1, n0),
            ("Children per woman", fert[A], fert[P], nsi["fertility"], r2)])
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
    <h2>Births from {A} to {B}</h2>
    {embed.block(BIRTHS_SLUG, PATH, t1, l1, c1, f"Eurostat, dataset demo_gind, retrieved {got}", url("births"))}
  </section>

  <section class="block">
    <h2>First reason: there are fewer young women</h2>
    <div class="prose"><p>{e(women_p)}</p>
    <p>{e(small_p)}</p></div>
    {embed.block(WOMEN_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset demo_pjan, retrieved {got}", url("women"))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Until {P}, each woman had slightly more children</h2>
      <p>{e(rate_p)}</p>
      <h2>Second reason: since {L} that average has been falling</h2>
      <p>{e(now_p)}</p>
      <p>{why_p}</p>
      <h2>What comes next</h2>
      <p>{e(next_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Three years side by side</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col"></th><th scope="col">{A}</th><th scope="col">{P}</th><th scope="col">{B}</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">Newer figures appear on our <a href="/births-and-families/">births and families</a> and
    <a href="/population/">population</a> pages.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What children per woman means</h2>
      <p>It is the number of children a woman would have over her life if birth rates at every age stayed as they were in
      that year. Statisticians call it the total fertility rate. It does not depend on how many women there are.</p>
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
      <dt>Official data</dt><dd>Eurostat, {ds('fertility')}; {ds('births')}; {ds('births_by_age')}; {ds('women')}.</dd>
      <dt>National data</dt><dd>National Statistical Institute, <a href="{e(meta['nsi']['url'])}">{e(meta['nsi']['title'])}</a>: the
      average number of children per woman in {B}.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>The changes in percent are our calculation. This article was shortened and rewritten in simpler words later on the day it
    was published. No figure was corrected.</p>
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
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": BIRTHS_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
