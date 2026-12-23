"""Analysis article: renewable electricity in Bulgaria, Q3 2026 (December 25, 2026).

Every official figure comes from data/analysis/renewables-q3-2026/ (freeze_renewables_article.py):
Eurostat nrg_cb_pem (generation), nrg_cb_em (imports and exports) and nrg_inf_epcrw (capacity).
Shares divide by total net generation, see power_mix.py. News reports cited are linked below.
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
import power_mix as pm
import ranks
import seo
import topic_page as tp
from analysis_photo import photo_html, photo_entry
from page_house_prices import q_long, q_short

SLUG = "renewables-q3-2026"
TREND_SLUG = "analysis-solar-wind-2017-2026"
WIND_SLUG = "analysis-wind-share-eu-q3-2026"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-25"
DIR = ROOT / "data" / "analysis" / "renewables-q3-2026"
EU = pm.EU

# News reports cited in the text (Novinite once).
CAPITAL = "https://www.capital.bg/en/energy/2026/07/28/4939993_first_new_large_wind_projects_coming_in_2027/"
PBS = "https://www.pbs.org/newshour/world/romania-begins-shutdown-of-nuclear-plants-2nd-reactor-amid-low-water-levels-on-danube-river"
NOVINITE = "https://www.novinite.com/view_news.php?id=240754"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria's solar output has more than quadrupled in four years, while wind power stands still",
    "Bulgaria makes more of its electricity from the sun than the EU does, but trails on renewables overall",
    "Renewables reach 40% of Bulgaria's electricity in a summer when coal output also grew",
]
TITLE = TITLES[0]
DEK = "Renewables made 40.4% of the country's electricity in the third quarter, against 50.7% in the EU."
TOPIC = "Energy"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def gwh(v: float) -> str:
    return f"{v:,.0f} GWh"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    P = meta["quarter"]
    Y1, Y4 = pm.year_before(P), f"{int(P[:4]) - 4}{P[4:]}"
    q = {k: v for k, v in pm.load(DIR).items() if k[2] <= P}   # frozen at this quarter
    with (DIR / "extra.csv").open(newline="", encoding="utf-8") as f:
        extra = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]

    def ex(query: str, item: str, geo: str, p: str) -> float:
        """The sum of a quarter's three months."""
        months = [f"{p[:4]}-{m:02d}" for m in range(3 * int(p[-1]) - 2, 3 * int(p[-1]) + 1)]
        vals = [r["value"] for r in extra if (r["query"], r["item"], r["geo"]) == (query, item, geo) and r["period"] in months]
        if len(vals) != 3:
            raise ValueError(f"analysis_renewables: {query} {item} {geo} {p} is not complete.")
        return sum(vals)

    cap = {(r["item"], r["period"]): r["value"] for r in extra if r["query"] == "capacity"}
    CY = max(y for _i, y in cap)
    sh = lambda k, g=("BG"), p=P: pm.share(q, k, g, p)  # noqa: E731
    gen = lambda k, p=P: q[(k, "BG", p)]  # noqa: E731
    up = lambda a, b: 100 * (a / b - 1)  # noqa: E731
    bg, eu = pm.mix(q, "BG", P), pm.mix(q, EU, P)
    v, v_eu, v1, v1_eu = sh("renewables"), sh("renewables", EU), sh("renewables", p=Y1), sh("renewables", EU, Y1)
    solar_up, times = up(gen("solar"), gen("solar", Y1)), gen("solar") / gen("solar", Y4)
    coal, coal1, coal4 = (ex("generation", "C0000", "BG", p) for p in (P, Y1, Y4))
    ro, ro1 = (ex("generation", "N9000", "RO", p) for p in (P, Y1))
    exp, exp1 = (ex("trade", "EXP", "BG", p) for p in (P, Y1))
    net, net1 = (ex("trade", "EXP", "BG", p) - ex("trade", "IMP", "BG", p) for p in (P, Y1))
    wind = {g: 100 * ex("wind", "RA300", g, P) / q[("total", g, P)] for g in ranks.EU_MEMBERS}
    wrank = ranks.order(wind, high_first=True)
    wpos = [g for g, _x in wrank].index("BG") + 1
    by = pm.shares(q)
    yearly = lambda k, g, end: (100 * sum(q[(k, g, p)] for p in end) / sum(q[("total", g, p)] for p in end))  # noqa: E731
    last4 = sorted({p for (_s, g, p) in q if g == "BG"})[-4:]
    prev4 = [pm.year_before(p) for p in last4]
    w_gap, gap = eu["wind"] - bg["wind"], v_eu - v

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (P == "2026-Q3" and round(v, 1) == 40.4 and round(v_eu, 1) == 50.7
          and 4.5 < times < 4.7 and gen("wind") < gen("wind", Y4) and gen("wind") < gen("wind", "2017-Q3")
          and all(690 < cap[("RA300", str(y))] < 710 for y in range(2014, int(CY) + 1))
          and bg["solar"] > eu["solar"] + 5 and coal > coal1 and coal < coal4 / 2
          and w_gap > gap and 2.8 < net / net1 < 3.1 and ro < ro1 / 2
          and gen("nuclear") > gen("nuclear", Y1)
          and max(p for p in (r["period"] for r in by[("renewables", "BG")]) if sh("renewables", p=p) > 47) == "2026-Q2"
          and pm.latest(q) == P and last4[0] == "2025-Q4")
    if not ok:
        raise ValueError("analysis_renewables: the typed text no longer matches the data.")

    hook = (f"Solar panels in Bulgaria generated {gwh(gen('solar'))} of electricity in {q_long(P)}, according to Eurostat. "
            f"That was {solar_up:.0f}% more than a year earlier and {times:.1f} times as much as in the same months of "
            f"{Y4[:4]}. Wind turbines generated {gwh(gen('wind'))}, less than in {Y4[:4]}.")
    lead = (f"All renewable sources together made {v:.1f}% of the electricity generated in the country, up from {v1:.1f}% "
            f"a year earlier. In the EU the share was {v_eu:.1f}%, up from {v1_eu:.1f}%. Bulgaria's was "
            f"{tp.place(by, 'renewables', P)}.")

    solar_p = (f"Solar alone accounted for {bg['solar']:.1f}% of Bulgaria's electricity between July and September, compared "
               f"with {eu['solar']:.1f}% in the EU. Four years earlier it was {sh('solar', p=Y4):.1f}%. The growth follows a "
               f"wave of construction: solar capacity went from {cap[('RA400', '2021')]:,.0f} megawatts at the end of 2021 to "
               f"{cap[('RA400', CY)]:,.0f} at the end of {CY}, the latest year in Eurostat's yearly figures.")
    season_p = (f"Summer flatters these numbers, because solar output drops in winter. Over the 12 months to September {P[:4]}, "
                f"solar made {yearly('solar', 'BG', last4):.1f}% of Bulgaria's electricity and all renewables made "
                f"{yearly('renewables', 'BG', last4):.1f}%, up from {yearly('renewables', 'BG', prev4):.1f}% in the 12 months "
                f"before. The EU's share over the same 12 months was {yearly('renewables', EU, last4):.1f}%.")

    wind_p = (f"Wind explains why Bulgaria is still behind. It made {bg['wind']:.1f}% of the country's electricity in the "
              f"quarter, against {eu['wind']:.1f}% in the EU. That difference of {w_gap:.1f} percentage points is larger than "
              f"the whole gap in renewables, which is {gap:.1f} points. Bulgaria is well ahead of the EU in solar and "
              f"behind it in hydro and biomass. Among the 27 EU countries it ranks number {wpos} by wind's share.")
    cap_p = (f"Bulgaria had {cap[('RA300', '2012')]:,.0f} megawatts of wind capacity in 2012 and {cap[('RA300', CY)]:,.0f} in "
             f"{CY}.")
    capital_p = (f'No large wind farm has been built in more than a decade, <a href="{CAPITAL}">Capital reported in July</a>. '
                 f"The newspaper listed slow environmental procedures, local opposition, lawsuits and a shortage of grid "
                 f"capacity among the reasons. It also described four projects with more than 260 megawatts between them "
                 f"that aim to be running around the end of 2027.")

    total_p = (f"The renewable share rose by only {v - v1:.1f} points in a year because Bulgaria generated more electricity of "
               f"almost every kind. Total output grew by {up(gen('total'), gen('total', Y1)):.0f}%. Nuclear output was "
               f"{up(gen('nuclear'), gen('nuclear', Y1)):.0f}% higher and coal-fired output {up(coal, coal1):.0f}% higher, although "
               f"coal still produced less than half of what it did in the third quarter of {Y4[:4]}.")
    trade_p = (f"Much of the extra electricity left the country. Exports reached {gwh(exp)} in the quarter, compared with "
               f"{gwh(exp1)} a year earlier. After subtracting imports, Bulgaria sold {gwh(net)} abroad, about three times as "
               f"much as in the third quarter of {Y1[:4]}.")
    ro_p = (f'Neighboring Romania lost most of its nuclear output over the summer. Its Cernavoda nuclear plant '
            f'shut one reactor in late July and began shutting the other on August 13 because the Danube, which cools them, was at record '
            f'lows, <a href="{PBS}">PBS News reported</a>. Romania\'s nuclear output in the quarter was {gwh(ro)}, down from '
            f'{gwh(ro1)} a year earlier.')
    batt_p = (f'Batteries let Bulgaria move some of its midday solar power to the evening, when demand and prices are higher. '
              f'The Energy Ministry put the country\'s battery capacity at about 5.7 gigawatts in September, '
              f'<a href="{NOVINITE}">Novinite reported</a>, citing AFP. Eurostat\'s monthly figures do not show how '
              f'much of the exported electricity came from batteries, solar parks or coal plants.')

    got = _date(meta["retrieved"])
    src = f"Eurostat, dataset {pm.DATASET}, retrieved {got}"

    # Chart 1: solar and wind output by quarter.
    line = lambda k: [{"period": p, "value": x, "status": ""} for (s, g, p), x in sorted(q.items()) if (s, g) == (k, "BG")]  # noqa: E731
    pts = {k: line(k) for k in ("solar", "wind")}
    first = pts["solar"][0]["period"]
    t1 = f"Electricity from solar and wind in Bulgaria, {q_short(first)} to {q_short(P)}"
    s1 = [{"name": "Solar", "key": "bg", "points": pts["solar"]}, {"name": "Wind", "key": "ea", "points": pts["wind"]}]
    years = lambda n: (lambda p: p[:4] if p.endswith("-Q1") and int(p[:4]) % n == 0 else "")  # noqa: E731
    o1 = dict(tick_fmt=lambda n: f"{n:,.0f}", value_fmt=gwh, hover_label=q_short, floor_zero=True)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=years(2), **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=years(4), **o1))
    l1 = ('<span class="key s-bg"></span>Solar <span class="key s-ea"></span>Wind '
          '<span class="hint">Net generation by quarter, gigawatt-hours (GWh).</span>')

    # Chart 2: wind's share in every EU country.
    t2 = f"Wind power as a share of electricity generation, EU countries, {q_short(P)}"
    c2 = f'<ol class="ranking">\n{ranks.bars(wrank, pm.pct)}\n</ol>'
    l2 = f'<span class="hint">Share of net electricity generation. EU: {pm.pct(eu["wind"])}.</span>'

    before = pm.mix(q, "BG", Y1)
    rows = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{pm.pct(bg[k])}</td><td>{pm.pct(before[k])}</td>'
                     f'<td>{pm.pct(eu[k])}</td></tr>' for k, n in pm.PARTS)
    x = meta["extra"]
    ds = lambda m: (f'<a href="{tp.BROWSER.format(m["dataset"])}">{e(m["label"])}</a> ({m["dataset"]}), updated '  # noqa: E731
                    f'{_date(m["eurostat_updated"])}')

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{pm.pct(v)}</span>
      <span class="num-label">Renewable share of electricity generated in Bulgaria, {q_short(P)}. EU: {pm.pct(v_eu)}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Solar's share is above the EU average</h2>
    <div class="prose"><p>{e(solar_p)}</p><p>{e(season_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, src, pm.BROWSER)}
  </section>

  <section class="block">
    <h2>Wind accounts for the gap with the EU</h2>
    <div class="prose"><p>{e(wind_p)}</p><p>{e(cap_p)} {capital_p}</p></div>
    {embed.block(WIND_SLUG, PATH, t2, l2, c2, src, pm.BROWSER)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Coal output and exports grew too</h2>
      <p>{e(total_p)}</p>
      <p>{e(trade_p)}</p>
      <p>{ro_p}</p>
      <p>{batt_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Electricity by source</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Share of generation</th><th scope="col">Bulgaria, {q_short(P)}</th><th scope="col">Bulgaria, {q_short(Y1)}</th><th scope="col">EU, {q_short(P)}</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">For the latest quarter and every EU country, see our <a href="/electricity-prices/#renewables">electricity page</a>.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the share measures</h2>
      <p>These figures divide renewable electricity by all electricity generated in the country, including what is
      exported. The EU's renewable energy target uses consumption and evens out wet, dry and windy years, so its
      percentages are different.</p>
    </div>
    <div>
      <h2>Why storage is left out</h2>
      <p>Pumped storage plants use electricity to push water uphill and get part of it back later. The hydro figures here
      leave them out, so that the same electricity is not counted twice as renewable.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, {ds(x['generation'])}; {ds(x['trade'])}; {ds(x['capacity'])}.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>News reports</dt><dd>Wind projects: Capital, July 28, 2026. Cernavoda: PBS News, August 13, 2026. Batteries:
      Novinite with AFP, September 25, 2026.</dd>
    </dl>
    <p>Quarterly totals, shares, rankings and 12-month figures are our calculations from Eurostat's monthly data.</p>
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
             "sources": "Eurostat, Capital, PBS News and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
