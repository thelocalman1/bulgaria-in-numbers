"""Article: overcrowded homes in a country of homeowners (January 6, 2027).

Every survey figure comes from data/analysis/overcrowded-homes-2025/ (freeze_overcrowded_homes_article.py),
which is Eurostat's yearly survey on income and living conditions. The text goes from the early 1990s to 2016 and
2025, then compares countries, families and owners in 2025. Census figures and the 1990s ownership rate are
typed here, with their sources linked in the text.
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

SLUG = "overcrowded-homes-2025"
TIME_SLUG = "analysis-overcrowded-homes-bulgaria-2016-2025"
EU_SLUG = "analysis-overcrowded-homes-eu-2025"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-06"
DIR = ROOT / "data" / "analysis" / SLUG
LGI = "https://webarchiv.lib.cas.cz/wayback/20140106214829/http:/seb.soc.cas.cz/publikace_download/publikace/lgi/PPH-Ch7.pdf"
WORLD_BANK = "https://openknowledge.worldbank.org/server/api/core/bitstreams/0ccd582d-5ca9-5d09-9a07-f80f0dc7aad4/content"
CENSUS = "https://www.nsi.bg/file/24352/Census2021-dwellings.pdf"
NOVINITE = "https://www.novinite.com/view_news.php?id=239201"
RULE = "https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Glossary:Overcrowding_rate"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria is a country of homeowners, yet almost one in three people lives in an overcrowded home",
    "In Bulgaria 86% of people live in a home their household owns, and more than half of children live in one that is too small",
    "Overcrowded homes are less common in Bulgaria than in 2016, but only Romania and Latvia have a larger share",
]
TITLE = TITLES[0]
DEK = "Families with children are the most short of space, and owning the home makes less difference than one might expect."
TOPIC = "Housing"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "homes.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[int(r["period"])] = float(r["value"])
    EU = tp.EU
    A, B = 2016, 2025
    s = lambda k, g="BG": data[(k, g)]  # noqa: E731
    bg, eu = s("crowded"), s("crowded", EU)
    top = ranks.order({g: s("crowded", g)[B] for g in EU_MEMBERS}, high_first=True)
    top_a = ranks.order({g: s("crowded", g)[A] for g in EU_MEMBERS}, high_first=True)
    owners = ranks.order({g: s("owner", g)[B] for g in EU_MEMBERS}, high_first=True)
    loans = ranks.order({g: s("mortgage", g)[B] for g in EU_MEMBERS})
    child, old = "age_Y_LT18", "age_Y_GE65"
    families = [("Two adults, no children", "family_A2"), ("Two adults, one child", "family_A2_DCH1"),
                ("Two adults, two children", "family_A2_DCH2"), ("Two adults, three or more children", "family_A2_DCH_GE3")]
    tenures = [("Owners without a mortgage", "tenure_OWN_NL"), ("Tenants who pay market rent", "tenure_RENT_MKT"),
               ("Tenants with a reduced rent, or living free", "tenure_RENT_FR")]
    clear, rent = "tenure_OWN_NL", "tenure_RENT_MKT"
    city, town, rural = "place_DEG1", "place_DEG2", "place_DEG3"

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (30 < bg[B] < 33.4 and 1.85 < bg[B] / eu[B] < 2 and round(s("owner")[B]) == 86 and s(child)[B] > 50
          and [g for g, _v in top[:3]] == ["RO", "LV", "BG"] and [g for g, _v in top_a[:3]] == ["RO", "LV", "BG"]
          and all(bg[y + 1] < bg[y] for y in range(A, B)) and abs(eu[B] - eu[A]) < 1.5
          and [g for g, _v in owners[:7]] == ["SK", "RO", "HR", "HU", "PL", "LT", "BG"]
          and {g for g, _v in owners[:7] if s("crowded", g)[B] < eu[B]} == {"HU"}
          and [g for g, _v in loans[:2]] == ["RO", "BG"]
          and all(s(k)[B] < s(j)[B] for (_n, k), (_m, j) in zip(families, families[1:]))
          and 50 < s("family_A2_DCH2")[B] < 52 and bg[B] - s(clear)[B] < 2.5 and s(clear)[B] > s(rent, EU)[B]
          and s(city)[B] > s(town)[B] > s(rural)[B] and 50 < s(rent)[B] < 53)
    if not ok:
        raise ValueError("analysis_overcrowding: the typed text no longer matches the data.")

    n1 = lambda x: f"{x:.1f}%"  # noqa: E731
    hook = (f"In {B}, {n1(s('owner')[B])} of people in Bulgaria lived in a home that their household owns, compared with "
            f"{n1(s('owner', EU)[B])} in the EU.")
    lead = (f"In the same year, {n1(bg[B])} of people in Bulgaria lived in a home that is too small for the people in it, "
            f"almost twice the EU average of {n1(eu[B])}.")
    rule_p = ("The EU's statistics office, Eurostat, counts rooms. A household needs one shared room, one for each couple and one for every other "
              "adult. Two children under 12 can share a room, and so can two teenagers of the same sex. If a couple with a "
              "small child lives in an apartment with a living room and one bedroom, they are one room short.")
    past_p = ("Most people in Bulgaria already owned their homes when communist rule ended. Tenants of state housing had been allowed to buy "
              "it, and sooner or later most did. Bulgaria began the 1990s with a home ownership rate of 91%, according to")
    then_p = (f"In {A}, {n1(bg[A])} of people in Bulgaria lived in overcrowded homes. The share has gone down every year since, to "
              f"{n1(bg[2020])} in 2020 and {n1(bg[B])} in {B}. In the EU as a whole it changed little over the same years.")
    own_p = (f"Ownership rose slightly in that time, from {n1(s('owner')[A])} to {n1(s('owner')[B])}. Few owners owe money on their homes. "
             f"In {B} only {n1(s('mortgage')[B])} of people in Bulgaria lived in a home with a mortgage, the second lowest share in the EU after Romania.")
    eu_p = (f"In {B} only Romania and Latvia had a larger share of people in overcrowded homes than Bulgaria. The order of the first three "
            f"was the same in {A}.")
    eu2_p = ("Six EU countries have a higher rate of ownership than Bulgaria: Slovakia, Romania, Croatia, Hungary, Poland and Lithuania. In all of "
             "them except Hungary, overcrowding is above the EU average too.")
    fam_p = (f"Children are affected most. In {B}, {n1(s(child)[B])} of people under 18 in Bulgaria lived in an overcrowded home, compared with "
             f"{n1(s(old)[B])} of those aged 65 and over. Among couples with two children it was about half.")
    place_p = (f"Space is shortest in the cities, where {n1(s(city)[B])} of people live in overcrowded homes. In rural areas it is {n1(s(rural)[B])}. "
               f"Many young adults also stay in the family home: {n1(s('parents')[B])} of people aged 25 to 34 live with their parents, and the EU "
               f"average is {n1(s('parents', EU)[B])}.")
    rent_p = (f"People who rent at market prices are the most likely to be short of space, and about half of them live in overcrowded homes. They are a small group, "
              f"only {n1(s('rent')[B])} of the population. Among owners without a mortgage the share is {n1(s(clear)[B])}, close to the average for "
              f"the whole country.")
    rent2_p = (f"Owners in Bulgaria are therefore more likely to be short of space than people who rent in the EU as a whole, "
               f"where the share is {n1(s(rent, EU)[B])}.")
    empty_p = ("The 2011 census counted about 1.2 million homes in Bulgaria with nobody living in them, which was 31% of the total. In towns "
               "and cities it was 25%. The number includes holiday homes and buildings that are unfit to live in, according to a")
    size_p = ("The next census, in 2021, found that the average home has a floor area of 80 square meters (about 860 square feet). "
              "Just over half of all homes have 75 square meters or less,")

    got = _date(meta["retrieved"])
    m = meta["series"]
    url = lambda k: tp.BROWSER.format(m[k]["dataset"])  # noqa: E731
    src = lambda k: f"Eurostat, dataset {m[k]['dataset']}, retrieved {got}"  # noqa: E731
    pts = lambda d: [{"period": str(y), "value": x, "status": ""} for y, x in sorted(d.items())]  # noqa: E731
    opt = dict(tick_fmt=lambda t: f"{t:g}%", value_fmt=n1, hover_label=str, floor_zero=True,
               axis=[str(y) for y in range(A, B + 1)])
    two = [{"name": "Bulgaria", "key": "bg", "points": pts(bg)}, {"name": "EU", "key": "ea", "points": pts(eu)}]
    t1 = f"People living in overcrowded homes, Bulgaria and EU, {A} to {B}"
    shown = lambda ys: (lambda p: p if int(p) in ys else "")  # noqa: E731
    c1 = (line_chart(two, t1, 720, 340, "wide", x_label=str, **opt)
          + line_chart(two, t1, 360, 280, "narrow", x_label=shown({2016, 2019, 2022, 2025}), **opt))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU average '
          '<span class="hint">Share of people.</span>')
    t2 = f"People living in overcrowded homes in EU countries, {B}"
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
      <span class="num-label">People in Bulgaria living in an overcrowded home in {B}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>When a home counts as overcrowded</h2>
    <div class="prose"><p>{e(rule_p)}</p></div>
  </section>

  <section class="block">
    <h2>From the 1990s to {B}</h2>
    <div class="prose"><p>{e(past_p)} <a href="{LGI}">a study of housing policy</a> in the region.</p>
    <p>{e(then_p)}</p></div>
    {embed.block(TIME_SLUG, PATH, t1, l1, c1, src("crowded"), url("crowded"))}
    <div class="prose" style="margin-top:1.25rem"><p>{e(own_p)}</p></div>
  </section>

  <section class="block">
    <h2>Bulgaria and the other EU countries</h2>
    <div class="prose"><p>{e(eu_p)}</p>
    <p>{e(eu2_p)}</p></div>
    {embed.visual(EU_SLUG, PATH, t2, c2, legend=f"Share of people. EU average: {n1(eu[B])}.", source=src("crowded"), source_url=url("crowded"))}
  </section>

  <section class="block">
    <h2>Families with children have the least room</h2>
    <div class="prose"><p>{e(fam_p)}</p></div>
    {table("People in overcrowded homes, by family", families)}
    <div class="prose" style="margin-top:1.25rem"><p>{e(place_p)}</p></div>
  </section>

  <section class="block">
    <h2>What owning the home changes</h2>
    <div class="prose"><p>{e(rent_p)}</p>
    <p>{e(rent2_p)}</p></div>
    {table("People in overcrowded homes, by type of household", tenures)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Empty homes and small homes</h2>
      <p>{e(empty_p)} <a href="{WORLD_BANK}">World Bank report</a>.</p>
      <p>{e(size_p)} the <a href="{CENSUS}" hreflang="bg">National Statistical Institute</a> says. Homes with room to spare are
      uncommon. In 2025 they housed 15.8% of people in Bulgaria and 33.4% in the EU, <a href="{NOVINITE}">Novinite</a> reported.</p>
    </div>
    <p class="note">Newer figures appear on our <a href="/housing-conditions/">housing conditions</a> page, and prices of homes are on
    <a href="/house-prices/">house prices</a>.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Overcrowding</dt><dd>Eurostat, {ds('crowded')}; {ds('family_A2')}; {ds(clear)}; {ds(city)}.</dd>
      <dt>Owners and young adults</dt><dd>Eurostat, {ds('owner')}; {ds('parents')}.</dd>
      <dt>Ownership in the 1990s</dt><dd><a href="{LGI}">Housing Policy: The Stepchild of the Transition</a>, by A. Yoveva, D. Dimitrov and R. Dimitrova.</dd>
      <dt>Empty homes</dt><dd>World Bank, <a href="{WORLD_BANK}">Bulgaria Housing Sector Assessment</a>, June 2017, from the 2011 census.</dd>
      <dt>Size of homes</dt><dd>National Statistical Institute, <a href="{CENSUS}" hreflang="bg">2021 census</a> (in Bulgarian).</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>The yearly figures come from the EU survey on income and living conditions (EU-SILC), which the National Statistical Institute runs in
    Bulgaria. We start in {A} because the way Bulgaria's figures were collected changed that year. EU averages before 2019 are Eurostat
    estimates. The EU-wide rule on rooms is explained in <a href="{RULE}">Eurostat's glossary</a>.</p>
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
