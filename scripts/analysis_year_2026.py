"""Analysis article: 2026 in numbers, Bulgaria's first year with the euro (December 30, 2026).

Every official figure comes from data/analysis/year-2026/ (freeze_year_2026_article.py), a copy of the
data behind the topic pages on December 29, 2026. No series covers the whole of 2026 yet, so the text
states the period of each figure. News reports and studies cited are linked below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from chart import line_chart
from common import MONTHS, ROOT, month_name
import embed
import ranks
import seo
import text_euro as te
import topic_page as tp
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import EU_MEMBERS

SLUG = "year-2026"
PRICES_SLUG = "analysis-prices-first-euro-year-2026"
CATS_SLUG = "analysis-price-categories-2026"
FUEL_SLUG = "analysis-fuel-prices-2026"
POWER_SLUG = "analysis-power-exchange-2025-2026"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2026-12-30"
DIR = ROOT / "data" / "analysis" / SLUG
EU = tp.EU

EURONEWS = "https://www.euronews.com/2026/04/24/ranked-which-countries-have-had-the-worst-fuel-price-spikes-since-the-iran-war"
BGEN = "https://balkangreenenergynews.com/european-power-prices-hit-four-year-highs-amid-gas-price-surge-weak-wind/"
ALJAZEERA = "https://www.aljazeera.com/news/2026/4/19/exit-poll-shows-former-president-radevs-party-set-to-win-bulgaria-election"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria's 2026 in numbers: wages outran prices, and home prices outran wages",
    "Diesel up by a third, food up 2%: what happened to prices in Bulgaria's first euro year",
    "Bulgaria's first year with the euro brought higher pay and a wider gap in the budget",
]
TITLE = TITLES[0]
DEK = "The first year with the euro in official figures, each with the period it covers."
TOPIC = "Economy"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "figures.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[r["period"]] = float(r["value"])
    # The bulletin of November 30 repeats both prices of September 7 to the last digit, so that week is left out.
    for k in ("petrol", "diesel"):
        if data[(k, "BG")].get("2026-11-30") != data[(k, "BG")]["2026-09-07"]:
            raise ValueError("analysis_year_2026: the November 30 fuel prices are no longer a repeat.")
        del data[(k, "BG")]["2026-11-30"]
    v = lambda k, p, g="BG": data[(k, g)][p]  # noqa: E731
    pct = lambda new, old: 100 * (new / old - 1)  # noqa: E731
    total = lambda k, y, months: sum(v(k, f"{y}-{m:02d}") for m in months)  # noqa: E731
    ranked = lambda k, p, **o: ranks.order({g: data[(k, g)][p] for g in EU_MEMBERS if p in data.get((k, g), {})}, **o)  # noqa: E731

    # Prices since December 2025, the last month of the lev.
    B, P = "2025-12", "2026-11"
    since = lambda c, p=P, g="BG", b=B: pct(v("hicp_" + c, p, g), v("hicp_" + c, b, g))  # noqa: E731
    up, up_ea = since("TOTAL"), since("TOTAL", g="EA")
    hr = since("TOTAL", "2023-11", "HR", "2022-12")
    names = {c: te.label(c, label) for c, label in meta["categories"].items() if c != "TOTAL"}
    cats = sorted(((c, since(c)) for c in names), key=lambda t: -t[1])
    cat = dict(cats)
    # Fuel.
    W0, W1 = min(data[("petrol", "BG")]), max(data[("petrol", "BG")])
    fuel = {k: (v(k, W0), v(k, W1), pct(v(k, W1), v(k, W0))) for k in ("petrol", "diesel")}
    peak = {k: max(data[(k, "BG")], key=data[(k, "BG")].get) for k in fuel}
    # Pay and jobs.
    wage, wage0 = v("wage", "2026-Q3"), v("wage", "2025-Q3")
    wage_up, wage_up_q2 = pct(wage, wage0), pct(v("wage", "2026-Q2"), v("wage", "2025-Q2"))
    q3 = lambda y: total("hicp_TOTAL", y, (7, 8, 9))  # noqa: E731
    price_q3 = pct(q3(2026), q3(2025))
    real = pct(1 + wage_up / 100, 1 + price_q3 / 100)
    mw0, mw1 = v("minimum_wage", "2026-01-01"), v("minimum_wage", "2027-01-01")
    pen, pen0 = v("pension", "2026-09"), v("pension", "2025-09")
    job, job_eu, jobs = v("unemployment", "2026-10"), v("unemployment", "2026-10", EU), ranked("unemployment", "2026-10")
    emp, emp0 = v("employment_ths", "2026-Q3"), v("employment_ths", "2025-Q3")
    # Homes.
    homes, homes_eu, homes_r = v("homes", "2026-Q2"), v("homes", "2026-Q2", EU), ranked("homes", "2026-Q2", high_first=True)
    loans, loans0 = v("home_loans", "2026-10"), v("home_loans", "2025-10")
    rate, rate0 = v("home_loan_rate", "2026-10"), v("home_loan_rate", "2025-10")
    # Electricity.
    px, px0 = v("power_exchange", P), v("power_exchange", "2025-11")
    day0, day1 = 100 * v("power_home_day", "2025-07-01"), 100 * v("power_home_day", "2026-07-01")
    # Economy, money, tourism, roads, votes.
    gdp = {q: (v("gdp_yoy", f"2026-Q{q}"), v("gdp_yoy", f"2026-Q{q}", EU)) for q in (1, 2, 3)}
    ca, ca0 = -total("current_account", 2026, range(1, 11)) / 1000, -total("current_account", 2025, range(1, 11)) / 1000
    bal, bal0 = -v("budget_balance", "2026-10") / 1000, -v("budget_balance", "2025-10") / 1000
    debt, debt0 = v("debt", "2026-10") / 1000, v("debt", "2025-12") / 1000
    summer = {k: tuple(total(k, y, (6, 7, 8)) / 1e6 for y in (2025, 2026)) for k in ("nights_TOTAL", "nights_FOR", "nights_DOM")}
    dead, dead0, dead_y = v("road_killed", "2026-11"), v("road_killed", "2025-11"), v("road_killed", "2025-12")
    parl = data[("turnout_parliament_1", "BG")]
    t_parl, t_r1, t_r2 = parl["2026-04-19"], v("turnout_president_1", "2026-10-25"), v("turnout_president_2", "2026-11-01")

    # The headlines, subheadings and some phrases are typed, so check what they claim.
    ok = (price_q3 < wage_up and since("TOTAL", "2026-09") < wage_up and wage_up_q2 < homes and wage_up < homes
          and 33 <= fuel["diesel"][2] <= 36 and round(cat["CP01"]) == 2 and bal > bal0
          and 1.9 <= wage_up / price_q3 <= 2.2
          and [c for c, x in cats if x > 10] == ["CP07", "CP11"] and [c for c, x in cats if x < 0] == ["CP05"]
          and peak["petrol"] == peak["diesel"] == "2026-09-28"
          and [g for g, _x in jobs[:2]] == ["CZ", "BG"] and jobs[2][1] > job
          and [g for g, _x in homes_r[:2]] == ["PT", "BG"]
          and px == max(data[("power_exchange", "BG")].values()) and px > 2 * px0
          and all(a > b for a, b in gdp.values()) and gdp[1][0] > gdp[2][0] > gdp[3][0]
          and summer["nights_FOR"][1] < summer["nights_FOR"][0] and summer["nights_DOM"][1] > summer["nights_DOM"][0]
          and max(d for d, x in parl.items() if x > t_parl) == "2021-04-04"
          and t_r2 < v("turnout_president_2", "2021-11-21") and dead == dead_y + 1)
    if not ok:
        raise ValueError("analysis_year_2026: the typed text no longer matches the data.")

    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    s = meta["study"]
    hook = (f"Bulgaria switched to the euro on January 1, 2026. By November, consumer prices were {up:.1f}% higher than in "
            f"December 2025, the last month of the lev, according to Eurostat. In the euro area they rose {up_ea:.1f}% over the "
            f"same months.")
    lead = (f"Pay grew faster than prices. The average gross wage was €{n0(wage)} a month in the third quarter, "
            f"{wage_up:.1f}% more than a year earlier. Homes got more expensive faster still, with prices up {homes:.1f}% in the "
            f"year to the second quarter. Full-year figures for 2026 come out in the first half of 2027, so each number here "
            f"is the newest one available.")
    path_p = (f"The first two months with the euro were calm, and in February prices were only {since('TOTAL', '2026-02'):.1f}% above "
              f"December. Then came a jump. By April the increase since December had reached {since('TOTAL', '2026-04'):.1f}%, and after "
              f"a dip in June prices climbed again through the summer and fall.")
    study_p = (f'A study published on the <a href="{e(s["url"])}">European Central Bank\'s blog</a> in {month_name(s["published"][:7])} gave '
               f'a preliminary estimate that the switch to the euro itself added between {s["low_pp"]} and {s["high_pp"]} percentage '
               f'points to inflation in January. Croatia, which adopted the euro in 2023, had a price rise of {hr:.1f}% in its first '
               f'eleven months, close to Bulgaria\'s.')
    cat_p = (f"Transport, which includes car fuel, went up {cat['CP07']:.1f}% between December and November, and restaurants and "
             f"accommodation {cat['CP11']:.1f}%. Food and non-alcoholic drinks rose {cat['CP01']:.1f}%, against "
             f"{since('CP01', g='EA'):.1f}% in the euro area. Furniture and household goods were the only group that became slightly "
             f"cheaper.")
    fuel_p = (f'Fuel started to climb in March. The war with Iran, which began on February 28, blocked most oil exports through the '
              f'Strait of Hormuz, <a href="{EURONEWS}">Euronews reported</a>. A liter of diesel cost €{fuel["diesel"][0]:.2f} on average '
              f'in Bulgaria in the last week of 2025 and €{v("diesel", peak["diesel"]):.2f} at its highest, in the week of '
              f'{_day(peak["diesel"])}. Petrol peaked the same week at €{v("petrol", peak["petrol"]):.2f}.')
    fuel2_p = (f"Prices have come down since then. In the week of {_day(W1)}, diesel was €{fuel['diesel'][1]:.2f}, still "
               f"{fuel['diesel'][2]:.0f}% more than at the end of 2025, and petrol €{fuel['petrol'][1]:.2f}, {fuel['petrol'][2]:.0f}% more.")
    pay_p = (f"In the third quarter, the average gross wage was {wage_up:.1f}% higher than a year earlier, while prices were "
             f"{price_q3:.1f}% higher. After inflation, the average wage buys about {real:.0f}% more than it did in the third quarter "
             f"of 2025. That is an average, and people whose pay rose by less than {price_q3:.0f}% lost ground.")
    low_p = (f"The minimum wage was €{mw0:.2f} a month all year and goes up to €{mw1:.0f} on January 1, 2027, an increase of "
             f"{pct(mw1, mw0):.1f}%. The average pension was €{pen:.0f} in September, {pct(pen, pen0):.1f}% more than a year earlier.")
    job_p = (f"Unemployment stood at {job:.1f}% in October, the second lowest rate in the EU after Czechia. The EU average was "
             f"{job_eu:.1f}%. The number of people in work has started to fall, though. In the third quarter it was "
             f"{emp / 1000:.2f} million, about {round(emp0 - emp):.0f},000 fewer than a year earlier.")
    home_p = (f"Home prices were {homes:.1f}% higher in the second quarter than a year earlier. Only Portugal had a bigger increase, "
              f"and the EU average was {homes_eu:.1f}%. The average wage grew {wage_up_q2:.1f}% over the same period.")
    loan_p = (f"Borrowing stayed cheap. The average interest rate on new home loans was {rate:.2f}% in October, almost the same as "
              f"a year before ({rate0:.2f}%). Bulgarians owed banks €{loans / 1000:.1f} billion in home loans at the end of that "
              f"month, {pct(loans, loans0):.0f}% more than in October 2025.")
    pow_p = (f'Electricity on the Bulgarian power exchange cost an average of €{px:.0f} per megawatt-hour in November, more than '
             f'twice the €{px0:.0f} of a year earlier. Prices were high in much of Europe that month because of expensive natural gas, '
             f'weak wind, cold weather and low rivers, <a href="{BGEN}">Balkan Green Energy News reported</a>.')
    pow2_p = (f"Households do not pay the exchange price, because the state regulator sets their rates once a year. In Sofia and western Bulgaria, "
              f"a kilowatt-hour used by day went from {day0:.1f} to {day1:.1f} cents on July 1, a rise of {pct(day1, day0):.0f}%.")
    gdp_p = (f"The economy grew {gdp[1][0]:.1f}% in the first quarter compared with a year earlier, {gdp[2][0]:.1f}% in the second and "
             f"{gdp[3][0]:.1f}% in the third. The EU's growth went the other way, from {gdp[1][1]:.1f}% to {gdp[3][1]:.1f}%, but "
             f"remained lower than Bulgaria's.")
    ca_p = (f"Bulgaria also spent more abroad than it earned there. From January to October the gap, called the current account "
            f"deficit, was €{ca:.1f} billion, compared with €{ca0:.1f} billion in the same months of 2025.")
    tour_p = (f"In June, July and August, hotels and other places to stay recorded {summer['nights_TOTAL'][1]:.1f} million nights, down from "
              f"{summer['nights_TOTAL'][0]:.1f} million in the summer of 2025. Foreign guests accounted for the drop, with "
              f"{-pct(summer['nights_FOR'][1], summer['nights_FOR'][0]):.1f}% fewer nights. Bulgarians spent slightly more nights than "
              f"the year before.")
    bud_p = (f"The state budget, including municipalities and social security, was €{bal:.1f} billion in the red from January to "
             f"October. The deficit in the same months of 2025 was €{bal0:.1f} billion. The central government's debt went from "
             f"€{debt0:.1f} billion at the end of 2025 to €{debt:.1f} billion at the end of October, or {v('debt_gdp', '2026-10'):.1f}% of "
             f"the year's expected GDP.")
    vote_p = (f'Voters were called to the polls three times. In the parliamentary election on April 19, '
              f'<a href="{ALJAZEERA}">won by former president Rumen Radev\'s Progressive Bulgaria</a>, {t_parl:.1f}% of those on the '
              f'electoral lists voted, the highest share in a parliamentary election since April 2021. The presidential election drew '
              f'far fewer people, {t_r1:.1f}% in the first round on October 25 and {t_r2:.1f}% in the runoff on November 1.')
    road_p = (f"From January to November, {dead:.0f} people were killed on Bulgaria's roads, {dead - dead0:.0f} more than in the same "
              f"months of 2025. The toll had passed that of the whole of 2025, when {dead_y:.0f} people died, with a month still to go.")

    got = _date(meta["retrieved"])
    hicp = tp.BROWSER.format("prc_hicp_minr")
    src = f"Eurostat, dataset prc_hicp_minr, retrieved {got}"

    months = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]
    t1 = "Change in consumer prices since December 2025, Bulgaria and the euro area"
    run = lambda g: [{"period": p, "value": round(since("TOTAL", p, g), 2), "status": ""} for p in months]  # noqa: E731
    s1 = [{"name": "Bulgaria", "key": "bg", "points": run("BG")}, {"name": "Euro area", "key": "ea", "points": run("EA")}]
    short = lambda n: (lambda p: MONTHS[int(p[5:7]) - 1][:3] if p[:4] == "2026" and int(p[5:7]) % n == 1 else None)  # noqa: E731
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=short(2), gap=("bg", "ea"))
          + line_chart(s1, t1, 360, 280, "narrow", x_label=short(3), gap=("bg", "ea")))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area '
          + viz.GAP_KEYS + '<span class="hint">Harmonized index (HICP), December 2025 to November 2026.</span>')

    t2 = "Change in consumer prices in Bulgaria by category, December 2025 to November 2026"
    c2 = viz.diverging([(names[c], x) for c, x in cats], total=("All items", up))
    l2 = '<span class="hint">Percent, harmonized index (HICP).</span>'

    t3 = f"Average petrol and diesel prices in Bulgaria, week by week, {_date(W0)} to {_date(W1)}"
    line = lambda k: [{"period": p, "value": x, "status": ""} for p, x in sorted(data[(k, "BG")].items())]  # noqa: E731
    s3 = [{"name": "Diesel", "key": "bg", "points": line("diesel")}, {"name": "Petrol", "key": "ea", "points": line("petrol")}]
    firsts = {}
    for p in sorted(data[("petrol", "BG")]):
        firsts.setdefault(p[:7], p)
    week = lambda n: (lambda p: MONTHS[int(p[5:7]) - 1][:3] if p[:4] == "2026" and firsts[p[:7]] == p and int(p[5:7]) % n == 1 else None)  # noqa: E731
    o3 = dict(tick_fmt=lambda t: f"€{t:.1f}", value_fmt=lambda x: f"€{x:.2f}", floor_zero=False,
              hover_label=lambda p: f"Week of {_date(p)}")
    c3 = (line_chart(s3, t3, 720, 340, "wide", x_label=week(2), **o3) + line_chart(s3, t3, 360, 280, "narrow", x_label=week(3), **o3))
    l3 = ('<span class="key s-bg"></span>Diesel <span class="key s-ea"></span>Petrol (Euro-super 95) '
          '<span class="hint">Euros per liter including taxes. The scale does not start at zero. The week of November 30 is left out.</span>')

    t4 = "Electricity price on the Bulgarian power exchange, January 2025 to November 2026"
    s4 = [{"name": "Bulgaria", "key": "bg", "points": line("power_exchange")}]
    half = lambda p: {"01": p[:4], "07": "Jul"}.get(p[5:7])  # noqa: E731
    o4 = dict(tick_fmt=lambda t: f"€{t:g}", value_fmt=lambda x: f"€{x:.0f}", x_label=half)
    c4 = line_chart(s4, t4, 720, 340, "wide", **o4) + line_chart(s4, t4, 360, 280, "narrow", **o4)
    l4 = '<span class="key s-bg"></span>Bulgaria <span class="hint">Euros per megawatt-hour, monthly average of the day-ahead market.</span>'

    def row(name, period, now, before, href):
        return (f'<tr><th scope="row"><a href="{href}">{e(name)}</a></th><td>{e(period)}</td><td>{now}</td><td>{before}</td></tr>')
    eur = lambda x, d=0: f"€{x:,.{d}f}"  # noqa: E731
    yoy = lambda p: v("hicp_yoy", p)  # noqa: E731
    rows = "\n".join([
        row("Yearly inflation", "November", f"{yoy(P):.1f}%", f"{yoy('2025-11'):.1f}%", "/inflation/"),
        row("Petrol, a liter", f"Week of {_day(W1)}", eur(fuel["petrol"][1], 2), eur(fuel["petrol"][0], 2), "/fuel-prices/"),
        row("Diesel, a liter", f"Week of {_day(W1)}", eur(fuel["diesel"][1], 2), eur(fuel["diesel"][0], 2), "/fuel-prices/"),
        row("Average gross wage, a month", "July to September", eur(wage), eur(wage0), "/wages/"),
        row("Average pension, a month", "September", eur(pen), eur(pen0), "/pensions/"),
        row("Unemployment rate", "October", f"{job:.1f}%", f"{v('unemployment', '2025-10'):.1f}%", "/unemployment/"),
        row("Yearly rise in home prices", "April to June", f"{homes:.1f}%", f"{v('homes', '2025-Q2'):.1f}%", "/house-prices/"),
        row("Home loans owed to banks", "End of October", f"€{loans / 1000:.1f}bn", f"€{loans0 / 1000:.1f}bn", "/interest-rates-and-loans/"),
        row("Power exchange price, a megawatt-hour", "November", eur(px), eur(px0), "/electricity-prices/"),
        row("Yearly growth of the economy", "July to September", f"{gdp[3][0]:.1f}%", f"{v('gdp_yoy', '2025-Q3'):.1f}%", "/economic-growth/"),
        row("Current account deficit", "January to October", f"€{ca:.1f}bn", f"€{ca0:.1f}bn", "/trade-and-investment/"),
        row("Budget deficit", "January to October", f"€{bal:.1f}bn", f"€{bal0:.1f}bn", "/government-debt-and-budget/"),
        row("Nights in hotels and other lodging", "June to August", f"{summer['nights_TOTAL'][1]:.1f}m", f"{summer['nights_TOTAL'][0]:.1f}m", "/tourism/"),
        row("People killed on the roads", "January to November", n0(dead), n0(dead0), "/road-safety/")])

    up_ = meta["updated"]
    ds = lambda code, label, key: f'<a href="{tp.BROWSER.format(code)}">{label}</a> ({code}), updated {_date(up_[key])}'  # noqa: E731
    pages = meta["bnb_pages"]
    dec = meta["minimum_wage"]
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{up:.1f}%</span>
      <span class="num-label">Rise in consumer prices in Bulgaria from December 2025, the last month before the euro, to November 2026</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Prices were calm until March</h2>
    <div class="prose"><p>{e(path_p)}</p>
    <p>{study_p}</p></div>
    {embed.block(PRICES_SLUG, PATH, t1, l1, c1, src, hicp)}
  </section>

  <section class="block">
    <h2>Transport and restaurants rose most, food by 2%</h2>
    <div class="prose"><p>{e(cat_p)}</p></div>
    {embed.block(CATS_SLUG, PATH, t2, l2, c2, src, hicp)}
  </section>

  <section class="block">
    <h2>Diesel costs a third more than at the start of the year</h2>
    <div class="prose"><p>{fuel_p}</p>
    <p>{e(fuel2_p)}</p></div>
    {embed.block(FUEL_SLUG, PATH, t3, l3, c3, f"European Commission, Weekly Oil Bulletin, retrieved {got}", meta["fuel_url"])}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Wages grew about twice as fast as prices</h2>
      <p>{e(pay_p)}</p>
      <p>{e(low_p)}</p>
      <p>{e(job_p)}</p>
      <h2>Home prices and home loans kept climbing</h2>
      <p>{e(home_p)}</p>
      <p>{e(loan_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Power doubled in price on the exchange, while home rates rose 3%</h2>
    <div class="prose"><p>{pow_p}</p>
    <p>{e(pow2_p)}</p></div>
    {embed.block(POWER_SLUG, PATH, t4, l4, c4, f"Ember, European wholesale electricity prices, retrieved {got}", "https://ember-energy.org/data/european-wholesale-electricity-price-data/")}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Growth slowed and fewer foreign tourists stayed the night</h2>
      <p>{e(gdp_p)}</p>
      <p>{e(ca_p)}</p>
      <p>{e(tour_p)}</p>
      <h2>A bigger deficit and more debt</h2>
      <p>{e(bud_p)}</p>
      <h2>Three votes with very different turnout</h2>
      <p>{vote_p}</p>
      <h2>More deaths on the roads than in all of 2025</h2>
      <p>{e(road_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The year in one table</h2>
    <div class="table-wrap">
    <table class="text-2">
      <thead><tr><th scope="col"></th><th scope="col">Period in 2026</th><th scope="col">2026</th><th scope="col">A year earlier</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">Each name links to the page where we keep the figure up to date. Fuel prices are compared with the week of
    {_date(W0)}.</p>
  </section>

  <section class="block two">
    <div>
      <h2>When the full-year figures arrive</h2>
      <p>Eurostat publishes December inflation for all EU countries on January 19. The National Statistical Institute (NSI) has
      its first average wage for the whole of 2026 on February 26, and population, births and deaths on April 29.</p>
    </div>
    <div>
      <h2>Why the inflation rate you hear is slightly different</h2>
      <p>The usual rate compares November with November of the year before, and it was {yoy(P):.1f}%. Here we count from December 2025,
      to show what happened after the euro arrived. NSI's own index, which weighs goods differently, had {v("cpi_yoy", P):.1f}% for the year to
      November.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Eurostat</dt><dd>{ds("prc_hicp_minr", "Consumer prices", "prices")}; {ds("prc_hpi_q", "House prices", "homes")};
      {ds("une_rt_m", "Unemployment", "unemployment")}; {ds("namq_10_gdp", "GDP", "growth")}; employment
      (<a href="{tp.BROWSER.format('namq_10_pe')}">namq_10_pe</a>); {ds("tour_occ_nim", "Tourism nights", "tourism")}.</dd>
      <dt>Bulgarian institutions</dt><dd>National Statistical Institute, <a href="{e(meta['wages_url'])}">average wages</a>. National Social
      Security Institute, <a href="{e(meta['pensions_url'])}">pensions</a>. Bulgarian National Bank, <a href="{e(pages['rates'])}">interest
      rates</a>, <a href="{e(pages['loans'])}">loans</a> and <a href="{e(meta['bop_page'])}">balance of payments</a>. Ministry of Finance, monthly
      budget and debt bulletins for October 2026. Energy and Water Regulatory Commission, <a href="{e(meta['kevr_url'])}">electricity
      price decision of July 1, 2026</a>. Central Election Commission, <a href="https://results.cik.bg/">election results</a>. Ministry of
      Interior, <a href="{e(meta['road_page'])}">road accident statistics</a>. Minimum wage:
      <a href="{e(dec['2026-01-01']['gazette_url'])}">{e(dec['2026-01-01']['gazette'])}</a> and
      <a href="{e(dec['2027-01-01']['gazette_url'])}">{e(dec['2027-01-01']['gazette'])}</a>.</dd>
      <dt>Other data</dt><dd>European Commission, <a href="{e(meta['fuel_url'])}">Weekly Oil Bulletin</a>. Ember,
      <a href="https://ember-energy.org/data/european-wholesale-electricity-price-data/">wholesale electricity prices</a> (CC BY 4.0).</dd>
      <dt>Retrieved</dt><dd>{got}. The budget and debt figures were retrieved on December 20, 2026.</dd>
      <dt>Status</dt><dd>Wages, GDP, employment, the 2026 home price figure and the budget figures are provisional and may be revised.</dd>
      <dt>News and studies</dt><dd>Oil and the war with Iran: Euronews, April 24, 2026. Power prices in Europe: Balkan Green Energy
      News, November 10, 2026. Parliamentary election: Al Jazeera, April 19, 2026. Effect of the changeover: {e(s['publisher'])},
      {_date(s['published'])}.</dd>
    </dl>
    <p>Changes, sums over several months, rankings and the wage after inflation are our calculations. Turnout is the number of
    voters divided by everyone on the electoral lists, including people added on election day. The household electricity rate
    includes grid fees and 20% VAT. The Weekly Oil Bulletin gives exactly the same Bulgarian prices for November 30 as for
    September 7, which looks like an error, so we left that week out of the fuel chart.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat and Commission data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ul class=\"diverging\">.*?</ul>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, the National Statistical Institute, the Bulgarian National Bank, the Ministry of Finance and others",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": PRICES_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
