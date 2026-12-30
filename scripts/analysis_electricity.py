"""Analysis article: Bulgaria's electricity prices in autumn 2026, on the exchange and at home.

Every figure comes from data/analysis/electricity-prices-2026/, frozen copies (December 20, 2026)
of the files behind /electricity-prices/: IBEX day-ahead daily prices (from Pesho's monthly
download), Ember's monthly wholesale prices (ENTSO-E data, CC BY 4.0, not an official source)
and Eurostat household and business prices (nrg_pc_204, nrg_pc_205). The article is dated, so
its text does not change when those files are updated. News reports cited are linked below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from collections import defaultdict
from datetime import date

from common import ROOT, month_name, month_short
from chart import line_chart
import embed
import ranks
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY
from page_electricity import half_short, ibex_months, kwh_c, mwh

SLUG = "electricity-prices-autumn-2026"
TREND_SLUG = "analysis-electricity-wholesale-2016-2026"
REGION_SLUG = "analysis-electricity-region-nov-2026"
HOUSE_SLUG = "analysis-electricity-households-eu-2026"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2026-12-20"
DIR = ROOT / "data" / "analysis" / "electricity-prices-2026"
IBEX_PAGE = "https://ibex.bg/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"

# News reports cited in the text (Novinite once).
NOVINITE = "https://www.novinite.com/articles/241443/Bulgaria"
GAS_REPORT = "https://electricity.trade/european-power-prices-top-e210-mwh-as-ttf-gas-jumps-184/"
ROMANIA_REPORT = "https://www.romania-insider.com/uncapped-electricity-prices-inflation-romania-august-2025"

# Ember's monthly file: markets shown in the regional comparison.
REGION = {"BG": "Bulgaria", "RO": "Romania", "EL": "Greece", "HU": "Hungary", "RS": "Serbia",
          "MK": "North Macedonia", "HR": "Croatia", "SI": "Slovenia", "SK": "Slovakia", "AT": "Austria",
          "IT": "Italy", "DE": "Germany"}

# Pesho picks one of three; the code checks the chosen one against the data.
TITLES = [
    "Bulgaria's wholesale electricity price doubles in a year, while households still pay the third lowest rate in the EU",
    "Electricity at €253 a megawatt-hour: Bulgaria's exchange price climbs to a level last seen in 2022",
    "Dear on the exchange, cheap at home: what electricity costs in Bulgaria this autumn",
]
TITLE = TITLES[1]
DEK = "November's exchange price was the highest since 2022, and the rise reached the whole region."
TOPIC = "Energy"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}"


def _read(file: str) -> list[dict]:
    with (DIR / file).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load():
    ember = defaultdict(dict)
    for r in _read("wholesale_monthly_ember.csv"):
        ember[r["geo"]][r["period"]] = float(r["value"])
    daily = [{**r, "base": float(r["base"]), "low": float(r["low"]), "high": float(r["high"])}
             for r in _read("ibex_day_ahead_daily.csv")]
    house, business = defaultdict(dict), defaultdict(dict)
    for name, target in (("household_prices.csv", house), ("business_prices.csv", business)):
        for r in _read(name):
            target[r["geo"]][r["period"]] = float(r["value"])
    return ember, daily, house, business


def _ordinal(n: int) -> str:
    return {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh",
            8: "eighth", 9: "ninth", 10: "tenth", 11: "eleventh", 12: "twelfth"}[n]


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    src_meta = json.loads((DIR / "source_meta.json").read_text())
    e = html.escape
    P = meta["period"]
    ember, daily, house, business = _load()
    daily = [d for d in daily if d["date"] <= meta["ibex_last_day"]]

    # Bulgaria's monthly series: IBEX for months we hold in full, Ember before that.
    ib = ibex_months(daily)
    bg = {m: v for m, v in ember["BG"].items() if m <= P}
    src = {m: "Ember" for m in bg}
    for m, v in ib.items():
        if m <= P:
            bg[m], src[m] = v, "IBEX"
    bg = dict(sorted(bg.items()))
    if src.get(P) != "IBEX":
        raise ValueError("analysis_electricity: the article assumes IBEX data for its main month.")
    prev_m = list(bg)[-2]
    ya = f"{int(P[:4]) - 1}{P[4:]}"
    v, v_prev, v_ya = bg[P], bg[prev_m], bg[ya]
    mm, yy = 100 * (v / v_prev - 1), 100 * (v / v_ya - 1)
    higher = [m for m in bg if m < P and bg[m] > v]
    last_higher = max(higher)
    record = max(bg, key=bg.get)
    first = list(bg)[0]

    want = {0: ["doubles", "third lowest"], 1: [f"€{v:,.0f}", last_higher[:4]], 2: []}[TITLES.index(TITLE)]
    if any(w not in TITLE for w in want):
        raise ValueError(f"analysis_electricity: headline does not match the data ({want})")
    if TITLES.index(TITLE) == 0 and not 95 <= yy <= 115:
        raise ValueError("analysis_electricity: 'doubles' no longer fits the year-on-year change.")

    # December so far (IBEX, unfinished month).
    dec = [d for d in daily if d["date"][:7] > P]
    dec_avg = sum(d["base"] for d in dec) / len(dec)
    dec_hi = max(dec, key=lambda d: d["base"])
    dec_peak = max(dec, key=lambda d: d["high"])
    nov = [d for d in daily if d["date"][:7] == P]
    nov_hi, nov_lo = max(nov, key=lambda d: d["base"]), min(nov, key=lambda d: d["base"])

    hook = (f"Electricity on Bulgaria's day-ahead power exchange, the Independent Bulgarian Energy Exchange "
            f"(IBEX), cost an average of {mwh(v)} in {month_name(P)}. That is {mm:.0f}% more than in "
            f"{month_name(prev_m)} and {yy:.0f}% more than in {month_name(ya)}, when the average was {mwh(v_ya)}.")
    what = (f"A megawatt-hour is 1,000 kilowatt-hours, so the November price works out at {v / 10:.1f} cents per "
            f"kilowatt-hour for the power alone, before grid fees, taxes and the supplier's costs.")
    calm = {m: x for m, x in bg.items() if "2023-01" <= m <= "2026-06"}
    calm_hi = max(calm, key=calm.get)
    record_p = (f"No month had a higher average since {month_name(last_higher)}, during the energy crisis that "
                f"followed Russia's full-scale invasion of Ukraine. The record in data going back to "
                f"{month_name(first)} is {mwh(bg[record])}, in {month_name(record)}. Between January 2023 and "
                f"June 2026, the monthly average never went above {mwh(calm[calm_hi])}, the level of "
                f"{month_name(calm_hi)}.")
    days_p = (f"Within November, the daily average ranged from {mwh(nov_lo['base'])} on {_day(nov_lo['date'])} "
              f"to {mwh(nov_hi['base'])} on {_day(nov_hi['date'])}. December has started higher still. Over the "
              f"first {len(dec)} days of the month the average was {mwh(dec_avg)}, with the dearest day on "
              f"{_day(dec_hi['date'])} at {mwh(dec_hi['base'])}. On {_day(dec_peak['date'])}, one delivery period "
              f"cost {mwh(dec_peak['high'])}. The month is not over, and these December figures are not a "
              f"monthly average.")

    # The region, Ember's monthly averages.
    reg = sorted(((g, ember[g][P]) for g in REGION if P in ember.get(g, {})), key=lambda t: -t[1])
    pos = [g for g, _x in reg].index("BG") + 1
    ups = {g: 100 * (ember[g][P] / ember[g][ya] - 1) for g, _x in reg if ya in ember.get(g, {})}
    up_lo, up_hi = min(ups.values()), max(ups.values())
    region_p = (f"Ember, a energy think tank that publishes monthly averages from the "
                f"European grid operators' data, lists {len(reg)} markets in Bulgaria's wider region. In "
                f"{month_name(P)}, Bulgaria's price was the {_ordinal(pos)} highest of them. {REGION[reg[0][0]]} "
                f"was the dearest at {mwh(reg[0][1])} and {REGION[reg[-1][0]]} the cheapest at {mwh(reg[-1][1])}. "
                f"Against {month_name(ya)}, prices in the markets with data for both months rose by between "
                f"{up_lo:.0f}% and {up_hi:.0f}%.")
    region_p = region_p.replace("a energy", "an energy")
    gas_p = (f'Market reports point to gas. Gas-fired plants usually set the price in the hours when demand is high, '
             f'and gas became much more expensive this autumn. The benchmark Dutch TTF gas price averaged '
             f'€87.49 per megawatt-hour in November, the highest monthly level since January 2023 and 184% '
             f'more than a year earlier, <a href="{GAS_REPORT}">Electricity Trading News reported</a>. It linked '
             f'the rise to low gas reserves in Europe and higher heating demand as temperatures fell.')

    # Business and households, Eurostat.
    hp = meta["household_half"]
    h_bg, h_eu = house["BG"][hp], house["EU27_2020"][hp]
    hrank = ranks.order({g: house[g][hp] for g in house if g in COUNTRY and hp in house[g]})
    h_first = min(house["BG"])
    if not (hp.endswith("-S1") and h_first.endswith("-S1")):
        raise ValueError("analysis_electricity: the text says 'first half' for both periods.")
    h_bg0, h_eu0 = house["BG"][h_first], house["EU27_2020"][h_first]
    b_bg, b_eu = business["BG"][hp], business["EU27_2020"][hp]
    brank = ranks.order({g: business[g][hp] for g in business if g in COUNTRY and hp in business[g]})
    b_pos = [g for g, _x in brank].index("BG") + 1
    hpos = [g for g, _x in hrank].index("BG") + 1
    if TITLES.index(TITLE) == 0 and hpos != 3:
        raise ValueError("analysis_electricity: the 'third lowest' headline no longer holds.")
    biz_p = (f'Businesses buy most of their power at prices tied to the exchange, so they feel a rise there '
             f'first. In early November, members of parliament from GERB proposed that the state '
             f'compensate companies every month for the full cost above €92 per megawatt-hour, and warned that '
             f'firms could otherwise raise their prices, <a href="{NOVINITE}">Novinite reported</a>. Eurostat\'s '
             f'latest figures, for the first half of {hp[:4]}, are from before the autumn rise. A business using 500 to 2,000 '
             f'megawatt-hours a year then paid {kwh_c(b_bg)} per kilowatt-hour before VAT, against {kwh_c(b_eu)} '
             f'on average in the EU. That was number {b_pos} from the cheapest end among the {len(brank)} '
             f'EU countries with data.')
    ro0, ro1 = house["RO"]["2025-S1"], house["RO"]["2025-S2"]
    house_p = (f"Households are much less exposed. In the first half of {hp[:4]}, a Bulgarian household using 2,500 to 5,000 "
               f"kilowatt-hours a year paid {kwh_c(h_bg)} per kilowatt-hour, all taxes included. The EU average "
               f"was {kwh_c(h_eu)}. Bulgaria's price was {ranks.phrase(hrank, 'lowest')}. Household prices are "
               f"approved by the energy regulator, so they follow the exchange only slowly.")
    long_p = (f"They have still gone up. In the first half of {h_first[:4]}, the same household paid {kwh_c(h_bg0)}, so the price "
              f"has risen {100 * (h_bg / h_bg0 - 1):.0f}% since then. The EU average rose "
              f"{100 * (h_eu / h_eu0 - 1):.0f}% over the same time, from {kwh_c(h_eu0)}.")
    ro_p = (f'In neighboring Romania, a cap on household electricity prices '
            f'expired on July 1, 2025, and bills went up sharply, <a href="{ROMANIA_REPORT}">Romania Insider '
            f'reported</a>. In Eurostat\'s figures, the Romanian household price rose from {kwh_c(ro0)} in the '
            f'first half of 2025 to {kwh_c(ro1)} in the second.')

    # Chart 1: Bulgaria's monthly wholesale price.
    pts = [{"period": m, "value": x, "status": ""} for m, x in bg.items()]
    t1 = f"Bulgaria's wholesale electricity price, monthly average, {month_short(first)} to {month_short(P)}"
    o1 = dict(tick_fmt=lambda t: f"€{t:g}", value_fmt=mwh, hover_label=month_short)
    s1 = [{"name": "Bulgaria", "key": "bg", "points": pts}]
    c1 = (line_chart(s1, t1, 720, 340, "wide", peak=True,
                     x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else "", **o1)
          + line_chart(s1, t1, 360, 280, "narrow",
                       x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else "", **o1))
    l1 = '<span class="hint">Day-ahead market, EUR per MWh. IBEX from October 2026, Ember before.</span>'

    # Chart 2: the region in November.
    t2 = f"Wholesale electricity price, monthly average, {month_name(P)}"
    top = max(x for _g, x in reg)
    c2 = '<ol class="ranking">\n' + "\n".join(
        f'<li class="{"me" if g == "BG" else ""}"><span class="c">{REGION[g]}</span>'
        f'<span class="bar"><i style="width:{100 * x / top:.1f}%"></i></span><span class="v">€{x:,.0f}</span></li>'
        for g, x in reg) + "\n</ol>"
    l2 = '<span class="hint">EUR per MWh, from the highest to the lowest.</span>'

    # Chart 3: household prices in the EU.
    t3 = f"Household electricity price including taxes, EU countries, {half_short(hp)}"
    c3 = f'<ol class="ranking">\n{ranks.bars(hrank, lambda x: f"{x * 100:.1f}c")}\n</ol>'
    l3 = (f'<span class="hint">Cents per kWh, 2,500 to 5,000 kWh a year, lowest first. '
          f'EU average: {h_eu * 100:.1f}c.</span>')

    # Table: the last 14 months.
    rows = "\n".join(
        f'<tr><th scope="row">{month_name(m)}</th><td>{mwh(x)}</td><td>{e(src[m])}</td>'
        f'<td>{mwh(ember["RO"][m]) if m in ember["RO"] else "n/a"}</td>'
        f'<td>{mwh(ember["EL"][m]) if m in ember["EL"] else "n/a"}</td></tr>'
        for m, x in reversed(list(bg.items())[-14:]))

    em = src_meta["ember"]
    hm, bm = src_meta["household"], src_meta["business"]
    ib_files = sorted({d["file"] for d in daily})
    ibex_src = f"IBEX day-ahead market, daily data to {_date(meta['ibex_last_day'])}; Ember (ENTSO-E data) before October 2026"
    es_src = f"Eurostat, dataset {hm['dataset']}, retrieved {_date(src_meta['retrieved'])}"

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">€{v:,.0f}</span>
      <span class="num-label">Average day-ahead price per megawatt-hour, {e(month_name(P))}. A year earlier: €{v_ya:,.0f}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(what)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The highest monthly average since {e(month_name(last_higher))}</h2>
    <div class="prose">
      <p>{e(record_p)}</p>
    </div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, ibex_src, IBEX_PAGE)}
    <div class="prose"><p>{e(days_p)}</p></div>
  </section>

  <section class="block">
    <h2>Prices rose across the Balkans and Central Europe</h2>
    <div class="prose">
      <p>{e(region_p)}</p>
      <p>{gas_p}</p>
    </div>
    {embed.block(REGION_SLUG, PATH, t2, l2, c2, f"Ember, {em['dataset']} (ENTSO-E data, CC BY 4.0)", em['page'])}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Companies feel the exchange price first</h2>
      <p>{biz_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Households pay one of the lowest rates in the EU</h2>
    <div class="prose">
      <p>{e(house_p)}</p>
      <p>{e(long_p)}</p>
      <p>{ro_p}</p>
    </div>
    {embed.block(HOUSE_SLUG, PATH, t3, l3, c3, es_src, BROWSER.format(hm['dataset']))}
  </section>

  <section class="block">
    <h2>Month by month on the exchange</h2>
    <div class="table-wrap">
    <table class="text-3">
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria</th><th scope="col">Source</th><th scope="col">Romania</th><th scope="col">Greece</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">Monthly averages of the day-ahead price, EUR per MWh. Romania and Greece: Ember.</p>
    <p class="note">For the latest figures, see our <a href="/electricity-prices/">electricity prices page</a>, which updates every month.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Independent Bulgarian Energy Exchange (<a href="{IBEX_PAGE}">IBEX</a>), day-ahead market,
      prices and volumes, {_date(daily[0]['date'])} to {_date(meta['ibex_last_day'])}
      ({", ".join(f'<a href="/data/ibex/{e(f)}">{e(f)}</a>' for f in ib_files)}).
      Eurostat, <a href="{BROWSER.format(hm['dataset'])}">{e(hm['dataset_label'])}</a> ({hm['dataset']}) and
      <a href="{BROWSER.format(bm['dataset'])}">{e(bm['dataset_label'])}</a> ({bm['dataset']}).</dd>
      <dt>Other data</dt><dd>Ember, <a href="{e(em['page'])}">{e(em['dataset'])}</a>, {e(em['license'])}, based on
      ENTSO-E data. Ember is an independent think tank, not an official statistics body. We use its figures for
      the months before October 2026 and for other countries.</dd>
      <dt>Retrieved</dt><dd>Eurostat and Ember: {_date(src_meta['retrieved'])}. IBEX: file downloaded from ibex.bg.</dd>
      <dt>News reports</dt><dd>Business compensation proposal: Novinite, November 4, 2026. Gas prices in November:
      Electricity Trading News, December 2, 2026. End of Romania's price cap: Romania Insider, August 2025.</dd>
    </dl>
    <p>Monthly averages of IBEX prices and all changes are our calculations. The IBEX monthly figure is the
    simple average of the daily base prices.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union. Ember data is CC BY 4.0.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ol class=\"ranking\">.*?</ol>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "IBEX, Eurostat, Ember and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
