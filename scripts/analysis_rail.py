"""Analysis article: Bulgaria's rail accident rate in 2025, the highest in the EU.

Every figure comes from data/rail/ (Eurostat tran_sf_railac, tran_sf_railvi, rail_tf_trainmv and
NSI's railway accident table), read through page_rail. The article is dated, so it reads the
data only up to LAST_YEAR and its text does not change when Eurostat adds a new year. The news
reports cited are linked in the constants below, one outlet per claim.
"""
from __future__ import annotations

import html
import json
from datetime import date

from common import ROOT
from chart import line_chart
import embed
import ranks
import seo
import page_rail
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "rail-accidents-bulgaria"
CHART_SLUG = "analysis-rail-accident-rate-eu"
TREND_SLUG = "analysis-rail-bulgaria-trend"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-16"
LAST_YEAR = "2025"
FIRST_YEAR = "2010"
DIR = ROOT / "data" / "analysis" / "rail-accidents"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
EARTH_KM = 40_075  # equatorial circumference of the Earth, for the plain-English comparison

# News reports cited in the text, one outlet per claim (Novinite once).
BNT_PEVTSITE = ("https://bntnews.bg/news/train-hit-and-killed-a-child-at-level-crossing-in-the-"
                "village-of-pevtsite-1345487news.html")
N_SLIVEN = ("https://www.novinite.com/articles/236140/Sofia-Burgas+Train+Hits+Horse-Cart%3A+Mother+"
            "and+Toddler+Die%2C+Others+Survive")
BTA_TRYAVNA = "https://www.bta.bg/en/news/1099523-train-derails-in-central-bulgaria-due-to-rockslide-four-injured"

TITLE = "Bulgaria's railways in 2025: 36 accidents, 19 deaths and a rate 3.4 times the EU's"
DEK = "Eurostat's figures for 2025 put Bulgaria first of the countries with data."
TOPIC = "Transport"

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
         9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}


def available() -> bool:
    return (page_rail.DATA_DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _w(n: float) -> str:
    n = int(round(n))
    return WORDS.get(n, str(n))


def _frozen(rows: list[dict]) -> list[dict]:
    return [r for r in rows if FIRST_YEAR <= r["period"] <= LAST_YEAR]


def build(page) -> tuple[str, dict]:
    acc, vic, tkm, nsi, meta = page_rail.load()
    acc, vic, tkm, nsi = _frozen(acc), _frozen(vic), _frozen(tkm), _frozen(nsi)
    t = page_rail.totals(acc, vic, tkm)
    e = html.escape
    y = LAST_YEAR
    bg, eu = t["BG"][y], t["EU27_2020"][y]
    r2 = page_rail.r2

    rate_ranked = page_rail.ranked(t, y)
    death_ranked = page_rail.ranked(t, y, "death_rate")
    rank_txt = ranks.phrase(rate_ranked, "highest")
    death_txt = ranks.phrase(death_ranked, "highest")
    is_first = rate_ranked[0][0] == "BG"
    n_c = len(rate_ranked)
    km_per_acc = bg["tkm"] * 1000 / bg["acc"]          # train-km per significant accident
    laps = km_per_acc / EARTH_KM

    def kil(geo, cat):
        return next((r["value"] for r in vic if r["geo"] == geo and r["period"] == y
                     and r["victim"] == "KIL" and r["pers_cat"] == cat), 0)

    def acc_n(geo, kind):
        return next((r["value"] for r in acc if r["geo"] == geo and r["period"] == y
                     and r["accident"] == kind), 0)

    tres, lvl, staff, pas = kil("BG", "UA_PER"), kil("BG", "LV_USR"), kil("BG", "EMP"), kil("BG", "PAS")
    eu_tres, eu_lvl = kil("EU27_2020", "UA_PER"), kil("EU27_2020", "LV_USR")
    hit, crossings = acc_n("BG", "RSTK_MOT"), acc_n("BG", "LVLCROS")
    derail, collis, fire = acc_n("BG", "DERAIL"), acc_n("BG", "COLLIS"), acc_n("BG", "RSTK_FIRE")

    years = sorted(p for p, d in t["BG"].items() if "rate" in d)
    worst = max(years, key=lambda p: t["BG"][p]["rate"])
    best = min(years, key=lambda p: t["BG"][p]["rate"])
    peak_km = max(years, key=lambda p: t["BG"][p]["tkm"])
    lower_km = [p for p in years if p < y and t["BG"][p]["tkm"] < bg["tkm"]]
    km_since = f"the lowest since {max(lower_km)}" if lower_km else f"the lowest since at least {years[0]}"
    km_drop = 100 * (1 - bg["tkm"] / t["BG"][peak_km]["tkm"])
    first_rate = t["BG"][years[0]]["rate"]

    # Bulgaria's place in each year since 2015 among the countries with data.
    places = {}
    for p in years:
        if p < "2015":
            continue
        rk = page_rail.ranked(t, p)
        if rk and "BG" in dict(rk):
            places[p] = [g for g, _v in rk].index("BG") + 1
    worst_place = max(places.values())
    firsts = [p for p, k in places.items() if k == 1]

    # The headline is typed, so check its figures against the data.
    want = f"{bg['acc']:.0f} accidents, {bg['killed']:.0f} deaths and a rate {bg['rate'] / eu['rate']:.1f} times"
    if want not in TITLE:
        raise ValueError(f"analysis_rail: headline does not match the data ({want})")

    # Text. Every number below is computed from the data above.
    hook = (f"Eurostat published its railway safety figures for {y} on {_date(meta['accidents']['eurostat_updated'][:10])}. "
            f"Bulgaria recorded {bg['acc']:.0f} significant rail accidents that year, in which "
            f"{bg['killed']:.0f} people died and {bg['injured']:.0f} were seriously injured.")
    lead = (f"Set against the distance its trains covered, that is {r2(bg['rate'])} accidents for every "
            f"million train-kilometers, against an EU average of {r2(eu['rate'])}. Put another way, "
            f"Bulgarian trains had a significant accident about once every {km_per_acc / 1000:,.0f},000 "
            f"kilometers, roughly {laps:.0f} trips around the Earth. Across the EU the distance was "
            f"about {bg['rate'] / eu['rate']:.1f} times as long.")
    rank_p = (f"Bulgaria's rate was {rank_txt}. " if rank_txt else "")
    rank_p += (f"This is not a one-year result. In every year since {min(places)}, Bulgaria "
               f"was among the {_w(worst_place)} countries with the highest rate"
               + (f", and it ranked first in {' and '.join(firsts)}." if firsts else "."))
    death_p = (f"Deaths tell a similar story. Bulgaria had {r2(bg['death_rate'])} deaths per million "
               f"train-kilometers, compared with {r2(eu['death_rate'])} across the EU, "
               f"{death_txt}.")

    who_p = (f"Of the {bg['killed']:.0f} people who died on Bulgaria's railways in {y}, {tres:.0f} were "
             f"on the tracks without permission and {lvl:.0f} were crossing the line at a level "
             f"crossing. {_w(staff).capitalize()} {'was' if staff == 1 else 'were'} railway staff and "
             f"{_w(pas)} {'was a passenger' if pas == 1 else 'were passengers'}.")
    eu_p = (f"The pattern is much the same across the EU, where {100 * eu_tres / eu['killed']:.0f}% of "
            f"rail deaths in {y} were trespassers and {100 * eu_lvl / eu['killed']:.0f}% were people "
            f"at level crossings. The difference in Bulgaria is how often it happens for the distance "
            f"trains run.")
    kind_p = (f"The most common kind of accident was a person being hit by a moving train, with "
              f"{hit:.0f} of the {bg['acc']:.0f}. There were {crossings:.0f} accidents at level "
              f"crossings, {derail:.0f} derailments, {collis:.0f} collisions between trains or with "
              f"obstacles and {fire:.0f} fire on a train.")
    news_p = (f'News reports from {y} show what the level crossing figures mean. On July 2, a passenger '
              f'train hit a horse-drawn cart at a crossing in the village of Pevtsite near Karlovo and '
              f'killed a 14-year-old, <a href="{BNT_PEVTSITE}">BNT reported</a>; initial information '
              f'said the cart had crossed with the barriers down. On December 27, a mother and her '
              f'two-year-old son died when the Sofia to Burgas train hit their cart at a crossing near '
              f'Sliven, <a href="{N_SLIVEN}">according to Novinite</a>.')
    tryavna_p = (f'Accidents from 2026 are not in these figures yet. They include the derailment of a '
                 f'passenger train after a rockslide between Tsareva Livada and Tryavna on April 4, '
                 f'in which four passengers were lightly hurt, <a href="{BTA_TRYAVNA}">BTA reported</a>.')

    same = abs(bg["rate"] - first_rate) < 0.05
    trend_p = (f"Bulgaria's accident rate has moved up and down since {years[0]}. The worst year was "
               f"{worst}, at {r2(t['BG'][worst]['rate'])}, and the best was {best}, at "
               f"{r2(t['BG'][best]['rate'])}. The rate in {y} was "
               + ("almost exactly where it was in " + years[0] if same else
                  ("higher" if bg["rate"] > first_rate else "lower") + f" than in {years[0]}")
               + f". With so few accidents each year, a handful more or fewer moves the rate visibly.")
    acc_drop = 100 * (1 - bg["acc"] / t["BG"][peak_km]["acc"])
    rate_move = abs(bg["rate"] - t["BG"][peak_km]["rate"]) < 0.1
    km_p = (f"Trains also ran less. Bulgaria's trains covered {bg['tkm'] / 1000:.1f} million kilometers in "
            f"{y}, {km_since} and {km_drop:.0f}% below the peak of {peak_km}. The number of significant "
            f"accidents {'fell' if acc_drop > 0 else 'rose'} by {abs(acc_drop):.0f}% over the same years, "
            + ("so the rate barely moved." if rate_move else
               f"so the rate went from {r2(t['BG'][peak_km]['rate'])} to {r2(bg['rate'])}."))

    nsi_p = ""
    n = next((x for x in nsi if x["period"] == y), None)
    if n:
        nsi_p = (f"The National Statistical Institute (NSI) keeps its own count, with {n['accidents']:.0f} "
                 f"railway accidents, {n['killed']:.0f} people killed and {n['injured']:.0f} injured in "
                 f"{y}. Its figures come from a different reporting channel and do not match Eurostat's "
                 f"exactly. Eurostat's figures are used here because they allow a comparison across the EU.")

    # Chart 1: EU ranking for the year (bar list, also the article's preview image).
    no_tkm = [COUNTRY[g] for g in EU_MEMBERS if g not in page_rail.NO_RAIL and g not in dict(rate_ranked)]
    miss = ""
    if no_tkm:
        miss = (" No train-kilometer figure for " + y + " for "
                + (", ".join(no_tkm[:-1]) + " and " + no_tkm[-1] if len(no_tkm) > 1 else no_tkm[0]) + ".")
    miss = miss.replace(" Netherlands", " the Netherlands") + " Cyprus and Malta have no railways."
    ctitle = f"Significant rail accidents per million train-km, EU countries, {y}"
    bars = f'<ol class="ranking">\n{ranks.bars(rate_ranked, r2)}\n</ol>'
    legend1 = (f'<span class="hint">Highest rate first. EU average: {r2(eu["rate"])}.{e(miss)}</span>')

    # Chart 2: Bulgaria's accident and death rates over time.
    ttitle = f"Rail accidents and deaths per million train-km, Bulgaria, {years[0]} to {y}"
    series = [{"name": "Accidents", "key": "bg",
               "points": [{"period": p, "value": t["BG"][p]["rate"], "status": ""} for p in years]},
              {"name": "Deaths", "key": "ea",
               "points": [{"period": p, "value": t["BG"][p]["death_rate"], "status": ""}
                          for p in years if "death_rate" in t["BG"][p]]}]
    opts = dict(tick_fmt=lambda v: f"{v:g}", value_fmt=r2, hover_label=str)
    trend = (line_chart(series, ttitle, 720, 340, "wide", x_label=lambda p: p if int(p) % 2 == 0 else "", **opts)
             + line_chart(series, ttitle, 360, 280, "narrow", x_label=lambda p: p if int(p) % 5 == 0 else "", **opts))
    legend2 = ('<span class="key s-bg"></span>Significant accidents <span class="key s-ea"></span>Deaths '
               '<span class="hint">Per million train-km.</span>')

    rows = "\n".join(
        f'<tr><th scope="row">{p}</th><td>{t["BG"][p]["acc"]:.0f}</td><td>{t["BG"][p].get("killed", 0):.0f}</td>'
        f'<td>{t["BG"][p].get("injured", 0):.0f}</td><td>{t["BG"][p]["tkm"] / 1000:.1f}</td>'
        f'<td>{r2(t["BG"][p]["rate"])}</td></tr>' for p in reversed(years))

    am, vm, km = meta["accidents"], meta["victims"], meta["train_km"]
    nm = meta.get("nsi", {})
    retrieved = _date(meta["retrieved"])
    src = f"Eurostat, datasets {am['dataset']}, {vm['dataset']} and {km['dataset']}, retrieved {retrieved}"
    head1 = (f"Bulgaria came first of {n_c} countries in {y}" if is_first
             else f"Where Bulgaria stood among {n_c} countries in {y}")

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Analysis</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{r2(bg['rate'])}</span>
      <span class="num-label">Significant rail accidents per million train-kilometers in Bulgaria, {y}. EU average: {r2(eu['rate'])}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>{e(head1)}</h2>
    <div class="prose"><p>{e(rank_p)}</p><p>{e(death_p)}</p></div>
    {embed.block(CHART_SLUG, PATH, ctitle, legend1, bars, src, BROWSER.format(am['dataset']))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Most of the dead were on the tracks, not on board</h2>
      <p>{e(who_p)}</p>
      <p>{e(eu_p)}</p>
      <h2 class="sub">People hit by trains and carts at crossings</h2>
      <p>{e(kind_p)}</p>
      <p>{news_p}</p>
      <p>{tryavna_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Fewer train-kilometers, a similar accident rate</h2>
    <div class="prose"><p>{e(trend_p)}</p><p>{e(km_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, ttitle, legend2, trend, src, BROWSER.format(am['dataset']))}
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Significant accidents</th><th scope="col">Killed</th><th scope="col">Seriously injured</th><th scope="col">Train-km, millions</th><th scope="col">Accidents per million train-km</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    {f'<p class="note">{e(nsi_p)}</p>' if nsi_p else ''}
    <p class="note">For the latest figures, see our <a href="/rail-safety/">rail safety page</a>, which updates when Eurostat does.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What counts as a significant accident</h2>
      <p>Under EU railway safety rules, an accident is significant when a moving train is involved
      and at least one person is killed or seriously injured, or the damage reaches €150,000, or
      traffic on a main line stops for six hours or more. Suicides are counted separately and are
      not included here.</p>
    </div>
    <div>
      <h2>Why the rate uses train-kilometers</h2>
      <p>A country with more trains on the move has more chances for an accident. Dividing the
      number of accidents by the distance all trains traveled makes small and large networks
      comparable. The rates are our calculation from Eurostat's accident counts and its
      train-kilometer table.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, <a href="{BROWSER.format(am['dataset'])}">{e(am['dataset_label'])}</a> ({e(am['dataset'])}),
      <a href="{BROWSER.format(vm['dataset'])}">{e(vm['dataset_label'])}</a> ({e(vm['dataset'])}) and
      <a href="{BROWSER.format(km['dataset'])}">{e(km['dataset_label'])}</a> ({e(km['dataset'])}).
      National figures: {e(nm.get('institution', 'NSI'))}, <a href="{e((nm.get('pages') or [''])[0])}">railway accidents, persons killed and injured</a>.</dd>
      <dt>Updated by Eurostat</dt><dd>{_date(am['eurostat_updated'][:10])}</dd>
      <dt>Retrieved</dt><dd>{retrieved}, API queries: <a href="{e(am['query_url'])}">accidents</a>, <a href="{e(vm['query_url'])}">victims</a>, <a href="{e(km['query_url'])}">train-km</a></dd>
      <dt>News reports</dt><dd>Pevtsite: BNT, July 2, 2025. Sliven: Novinite, December 27, 2025. Tryavna: BTA, April 4, 2026.</dd>
    </dl>
    <p>Rates, ranks, shares and the distance per accident are our calculations from Eurostat's figures.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    import re as _re
    words = len(_re.sub(r"<svg.*?</svg>|<table.*?</table>|<ol.*?</ol>|<[^>]+>", " ", body, flags=_re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, NSI, BNT, BTA and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": CHART_SLUG, "chart_title": ctitle}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
