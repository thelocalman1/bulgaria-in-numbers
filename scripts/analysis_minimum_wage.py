"""Article: Bulgaria's minimum wage rises to €660 (January 2, 2027).

Figures come from data/analysis/minimum-wage-2027/ (freeze_jan_2027_articles.py): the decrees, Eurostat and
NSI. leva.csv holds the amounts set in leva before the euro, kept by hand from the WSI minimum wage
database, and build() checks each of them against Eurostat's euro figure. The employee contribution rate
and the income tax rate are the legal ones. The text goes from the raise itself to prices, then the years
before it, then other EU countries.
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

SLUG = "minimum-wage-2027"
TREND_SLUG = "analysis-minimum-wage-bulgaria-2017-2027"
EU_SLUG = "analysis-minimum-wage-eu-2026"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-02"
DIR = ROOT / "data" / "analysis" / SLUG

BGN = 1.95583             # fixed leva to euro rate
CONTRIB, TAX = 0.1378, 0.10   # employee contributions (born after 1959) and income tax, 2026 and 2027
NOVINITE = "https://www.novinite.com/articles/241430/Bulgarian+Government+Sets+2027+Minimum+Wage+at+%E2%82%AC660,+Hourly+Rate+at+%E2%82%AC3.98"
RATES = "https://suma.bg/osigurovki-2027/"
WSI = "https://www.boeckler.de/pdf/ta_bulgaria_mwdb.pdf"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria's minimum wage is now €660, but higher prices have already taken most of the raise",
    "Bulgaria's lowest-paid workers get €40 more a month and still have the lowest minimum wage in the EU",
    "At 6.4%, Bulgaria's minimum wage gets its smallest raise since 2015 while prices climb almost as fast",
]
TITLE = TITLES[0]
DEK = "After tax and contributions, the raise is worth about €31 a month."
TOPIC = "Wages"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    data: dict = {}
    with (DIR / "wages.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault((r["series"], r["geo"]), {})[r["period"]] = float(r["value"])
    with (DIR / "leva.csv").open(newline="", encoding="utf-8") as f:
        leva = [(r["effective_from"], float(r["monthly_bgn"])) for r in csv.DictReader(f)]
    s = lambda k, g="BG": data[(k, g)]  # noqa: E731
    chg = lambda new, old: 100 * (new / old - 1)  # noqa: E731
    old, new = s("decree_month")["2026"], s("decree_month")["2027"]
    hour0, hour1 = s("decree_hour")["2026"], s("decree_hour")["2027"]
    net = lambda gross: gross * (1 - CONTRIB) * (1 - TAX)  # noqa: E731
    prices, eur = s("prices"), s("minimum_eur")
    last = max(prices)                                   # latest month of the price index
    p27 = chg(prices[last], prices["2025-12"])
    needed = old * prices[last] / prices["2025-12"]      # what the old wage's shopping costs now
    raise_ = chg(new, old)

    amounts = [(d, b / BGN) for d, b in leva[:-1]] + [("2026-01-01", old), ("2027-01-01", new)]
    raises = {d: chg(v, amounts[i][1]) for i, (d, v) in enumerate(amounts[1:])}
    table = [(y, raises[f"{y}-01-01"], dict(amounts)[f"{y}-01-01"],
              chg(prices[f"{y - 1}-12"], prices[f"{y - 2}-12"]) if y < 2027 else p27) for y in range(2024, 2028)]
    avg_q = max(s("average_wage"))
    avg = s("average_wage")[avg_q]
    half = "2026-S2"
    rank = lambda k: ranks.order({g: d[half] for (n, g), d in data.items() if n == k and half in d})  # noqa: E731
    r_eur, r_pps = rank("minimum_eur"), rank("minimum_pps")

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    in_half = lambda d: d[:4] + ("-S1" if d[5:7] < "07" else "-S2")  # noqa: E731
    ok = (last == "2026-11" and avg_q == "2026-Q3" and new == 660 and round(new - old) == 40 and f"{raise_:.1f}" == "6.4"
          and 0.85 < (needed - old) / (new - old) < 1 and round(net(new) - net(old)) == 31 and round(net(new)) == 512
          and all(abs(b / BGN - eur[in_half(d)]) <= 0.51 for d, b in leva if d[5:7] in ("01", "07"))
          and abs(leva[-1][1] / BGN - old) < 0.01
          and [d for d, x in raises.items() if x < raise_] == ["2015-01-01", "2015-07-01"]
          and all(x[1] - x[3] > 8 for x in table[:3]) and 0 < table[3][1] - table[3][3] < 1
          and [g for g, _x in r_eur[:2]] == ["BG", "LV"] and r_eur[1][1] > new and len(r_eur) == 22
          and [g for g, _x in r_pps[:3]] == ["EE", "LV", "BG"] and 0.45 < new / avg < 0.465)
    if not ok:
        raise ValueError("analysis_minimum_wage: the typed text no longer matches the data.")

    m0 = lambda x: f"\u20ac{x:,.0f}"  # noqa: E731
    m2 = lambda x: f"\u20ac{x:,.2f}"  # noqa: E731
    pc = lambda x: f"{x:.1f}%"  # noqa: E731
    hook = (f"Since January 1, a full-time employee in Bulgaria must be paid at least {m0(new)} a month before tax. Last year the "
            f"minimum was {m2(old)}, so the raise is {m2(new - old)}, or {pc(raise_)}. The hourly minimum goes from {m2(hour0)} to {m2(hour1)}.")
    lead = (f"Prices went up by {pc(p27)} between December 2025 and November 2026, so most of the raise only makes up for "
            f"more expensive shopping.")
    net_p = (f"The {m0(new)} is what the contract says. An employee's social security and health contributions take 13.78% of it, and "
             f"the 10% income tax is charged on the rest. That leaves about {m0(net(new))} a month, compared with "
             f"{m0(net(old))} last year.")
    who_p = (f'About 462,000 workers are affected, <a href="{NOVINITE}">Novinite reported</a> when the government set the amount. The '
             "trade union confederation CITUB had asked for €690. Employers' organizations backed €660 and said it "
             "would fully compensate for inflation.")
    price_p = (f"What a minimum-wage worker could buy with {m0(old)} in December 2025 cost about {m0(needed)} in November 2026, if "
               f"their shopping got more expensive at the average pace. From the new {m0(new)}, that leaves less than \u20ac4 a month for buying "
               f"anything extra.")
    price2_p = ("This uses the price index for all households. People on low pay usually spend more of their money on food and "
                "heating, so their own costs may have risen faster or slower than the average. The figure for December comes out in January.")
    past_p = (f"The three raises before this one were much bigger than the rise in prices. In January 2024 the minimum wage went up by "
              f"{table[0][1]:.0f}%, in 2025 by {table[1][1]:.0f}% and in 2026 by {table[2][1]:.0f}%. This year's raise is the smallest since July 2015.")
    avg_p = (f"The average wage in Bulgaria was {m0(avg)} a month before tax in the third quarter of 2026, according to preliminary data "
             f"from the National Statistical Institute. The new minimum is {100 * new / avg:.0f}% of that.")
    eu_p = (f"Twenty-two of the 27 EU countries have a national minimum wage. In the second half of 2026 Bulgaria's was the "
            f"lowest, and the next one up was Latvia's, at {m0(r_eur[1][1])}. With {m0(new)} Bulgaria is still below that.")
    pps_p = ("Life in Bulgaria is also cheaper than in most of the EU. When Eurostat takes prices into account, last year's Bulgarian "
             "minimum wage bought slightly more than the ones in Estonia and Latvia.")

    mm, pm, wm, dm = meta["minimum"], meta["prices"], meta["wages"], meta["decree"]
    mw_url = tp.BROWSER.format("earn_mw_cur")
    src = f"Eurostat, dataset earn_mw_cur, retrieved {_date(mm['retrieved'])}"

    t1 = "Monthly minimum wage in Bulgaria each January, 2017 to 2027"
    pts = [{"period": str(y), "value": eur[f"{y}-S1"], "status": ""} for y in range(2017, 2027)] + [{"period": "2027", "value": new, "status": ""}]
    s1 = [{"name": "Minimum wage", "key": "bg", "points": pts}]
    years = lambda n: (lambda p: p if (int(p) - 2017) % n == 0 else "")  # noqa: E731
    o1 = dict(tick_fmt=m0, value_fmt=m0, hover_label=str, floor_zero=True)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=years(1), **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=years(5), **o1))
    l1 = ('<span class="key s-bg"></span>Minimum wage <span class="hint">Euros a month before tax. Amounts before 2026 were set in '
          'leva and are converted.</span>')
    t2 = "Minimum wages in the EU, July to December 2026"
    c2 = f'<ol class="ranking">\n{ranks.bars(r_eur[::-1], m0)}\n    </ol>'

    rows = "\n".join(f'<tr><th scope="row">January {y}</th><td>{m0(v)}</td><td>{pc(x)}</td><td>{pc(p)}</td></tr>' for y, x, v, p in table)
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{m0(new)}</span>
      <span class="num-label">Minimum monthly wage before tax from January 1, 2027. In 2026 it was {m2(old)}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>About {m0(net(new))} reaches the worker</h2>
      <p>{e(net_p)}</p>
      <p>{who_p}</p>
      <h2>How much more it buys</h2>
      <p>{e(price_p)}</p>
      <p>{e(price2_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Earlier raises went well ahead of prices</h2>
    <div class="prose"><p>{e(past_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, f"{src}; 2027: {dm['act']}", mw_url)}
    <div class="table-wrap" style="margin-top:1.25rem">
    <table>
      <thead><tr><th scope="col">Raise in</th><th scope="col">New minimum wage</th><th scope="col">Raise</th><th scope="col">Rise in prices in the year before</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">Prices are compared from December to December. For January 2027 the comparison ends in November 2026, the latest month
    available. Raises before 2026 are worked out from the amounts in leva.</p>
    <div class="prose" style="margin-top:1.25rem"><p>{e(avg_p)}</p></div>
  </section>

  <section class="block">
    <h2>Still the lowest in the EU in euros</h2>
    <div class="prose"><p>{e(eu_p)}</p>
    <p>{e(pps_p)}</p></div>
    {embed.visual(EU_SLUG, PATH, t2, c2, legend="Euros a month before tax. Bulgaria's figure is the one before the raise.", source=src, source_url=mw_url)}
    <p class="note">Bulgaria is shown with the amount before the raise, because Eurostat has not published figures for 2027. Some other
    countries also raised their minimum wages on January 1. Austria, Denmark, Finland, Italy and Sweden have no national minimum wage.
    Current figures are on our <a href="/wages/">wages</a> and <a href="/inflation/">inflation</a> pages.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>The new amount</dt><dd>{e(dm['act'])}, <a href="{e(dm['gazette_url'])}" hreflang="bg">{e(dm['gazette'])}</a> (in Bulgarian).</dd>
      <dt>Minimum wages</dt><dd>Eurostat, <a href="{mw_url}">{e(mm['dataset_label'])}</a> (earn_mw_cur), updated {_date(mm['eurostat_updated'])}.
      Figures adjusted for prices are Eurostat's estimates.</dd>
      <dt>Prices</dt><dd>Eurostat, <a href="{tp.BROWSER.format('prc_hicp_minr')}">harmonized index of consumer prices</a> (prc_hicp_minr), updated
      {_date(pm['eurostat_updated'])}.</dd>
      <dt>Average wage</dt><dd>National Statistical Institute, <a href="{e(wm['page_url'])}">average monthly wages</a>, file {e(wm['file'])}.</dd>
      <dt>Amounts in leva</dt><dd>WSI, Hans B\u00f6ckler Foundation, <a href="{WSI}">minimum wage database, Bulgaria</a>.</dd>
      <dt>Contributions</dt><dd>State Social Security Budget Act for 2027, State Gazette No. 115 of December 22, 2026,
      <a href="{RATES}" hreflang="bg">as summarized by Suma.bg</a> (in Bulgarian).</dd>
      <dt>Retrieved</dt><dd>{_date(meta['frozen'])}</dd>
    </dl>
    <p>Take-home pay, the changes in percent and the comparison with prices are our calculations. Take-home pay is for an employee born
    after 1959 in an ordinary job, with no tax relief and no supplement for years of service.</p>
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
             "sources": "the State Gazette, Eurostat and the National Statistical Institute", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
