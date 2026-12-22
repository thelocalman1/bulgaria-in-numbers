"""Analysis article: home prices in Bulgaria against wages since 2020 (December 21, 2026).

Every figure comes from data/analysis/home-prices-2026/, frozen copies of the files behind
/house-prices/, /wages/ and /interest-rates-and-loans/ (freeze_dec21_22_articles.py): Eurostat
prc_hpi_q, NSI quarterly wages and BNB loan statistics. News reports cited are linked below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from common import ROOT, month_name
from chart import line_chart
import embed
import ranks
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import EU_MEMBERS
from page_house_prices import q_long, q_short

SLUG = "home-prices-wages-2026"
TREND_SLUG = "analysis-home-prices-wages-2020-2026"
RANK_SLUG = "analysis-home-prices-eu-q2-2026"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-21"
DIR = ROOT / "data" / "analysis" / "home-prices-2026"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"

# News reports cited in the text (Novinite once).
EURONEWS = ("https://euronews.com/2026/10/03/house-prices-keep-rising-across-europe-which-countries-"
            "saw-the-biggest-increases-and-why")
BNR_LIMITS = "https://old-news.bnr.bg/en/post/102044631/bnb-tightens-criteria-for-granting-mortgage-loans"
BNR_SALES = "https://bnrnews.bg/en/post/498576/the-housing-market-in-bulgaria-has-entered-a-balancing-phase"
NOVINITE = ("https://www.novinite.com/articles/237978/Bulgaria%E2%80%99s+Central+Bank+Tightens+Rules+"
            "on+Housing+Credit")

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Home prices in Bulgaria have more than doubled since 2020, and so have wages",
    "Up 15.5% in a year: Bulgaria's home prices climb faster than anywhere in the EU except Portugal",
    "Bulgarian homes against Bulgarian pay: five years of keeping pace, then a year of falling behind",
]
TITLE = TITLES[0]
DEK = "Over the past year, though, prices rose much faster than pay."
TOPIC = "Housing"

# The worked example: a home that cost this much in the base quarter.
HOME = 100_000
LOAN_SHARE = 0.80
YEARS = 25


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def _read(file: str) -> list[dict]:
    with (DIR / file).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def monthly_payment(loan: float, rate_pct: float, years: int = YEARS) -> float:
    """Equal monthly payment on a loan at a fixed yearly rate."""
    r, n = rate_pct / 1200, years * 12
    return loan * r / (1 - (1 + r) ** -n)


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    P, B, LP = meta["period"], meta["base"], meta["loans_period"]
    H = {(r["geo"], r["purchase"], r["unit"], r["period"]): float(r["value"])
         for r in _read("house_price_index.csv") if r["value"]}
    W = {r["period"]: float(r["value"]) for r in _read("average_wage_quarterly.csv")}
    rates = {r["period"]: r for r in _read("interest_rates.csv")}
    loans = {r["period"]: float(r["housing"]) for r in _read("loans_outstanding.csv")}
    ya = f"{int(P[:4]) - 1}{P[4:]}"

    def idx(q, geo="BG"):
        return H[(geo, "TOTAL", "I15_Q", q)]

    v, eu = H[("BG", "TOTAL", "RCH_A", P)], H[("EU27_2020", "TOTAL", "RCH_A", P)]
    new, old = H[("BG", "DW_NEW", "RCH_A", P)], H[("BG", "DW_EXST", "RCH_A", P)]
    ranked = ranks.order({g: H[(g, "TOTAL", "RCH_A", P)] for g in EU_MEMBERS
                          if (g, "TOTAL", "RCH_A", P) in H}, high_first=True)
    up = 100 * (idx(P) / idx(B) - 1)
    up_eu = 100 * (idx(P, "EU27_2020") / idx(B, "EU27_2020") - 1)
    w0, w1, w_ya = W[B], W[P], W[ya]
    w_up, w_yy = 100 * (w1 / w0 - 1), 100 * (w1 / w_ya - 1)
    up_ya, w_up_ya = 100 * (idx(ya) / idx(B) - 1), 100 * (w_ya / w0 - 1)

    # The headlines and subheadings are typed, so check what they claim.
    ok = (up > 100 and w_up > 100 and abs(up - w_up) < 5 and v == 15.5 and w_yy < v - 3
          and [g for g, _x in ranked[:2]] == ["PT", "BG"] and up_ya < w_up_ya)
    if not ok:
        raise ValueError("analysis_home_prices: the typed headlines no longer match the data.")

    hook = (f"Homes in Bulgaria cost {v:.1f}% more in {q_long(P)} than a year earlier, according to Eurostat's "
            f"house price index. Across the EU the rise was {eu:.1f}%. Bulgaria's was "
            f"{ranks.phrase(ranked, 'highest')}.")
    long_p = (f"Since {q_long(B)}, the index has gone up by {up:.0f}%. A home that cost €{HOME:,} then "
              f"would cost about €{round(HOME * idx(P) / idx(B), -3):,.0f} now if its price followed the national average.")

    wage_p = (f"The average gross wage has risen almost as much. It was €{w0:,.0f} a month in {q_long(B)} and "
              f"€{w1:,.0f} in {q_long(P)}, an increase of {w_up:.0f}%, according to the National Statistical "
              f"Institute (NSI). So the same average home takes about as many average monthly wages to buy "
              f"as it did six years ago. In the EU as a whole, home prices rose {up_eu:.0f}% over that period.")
    gap_p = (f"The last year looks different. While home prices rose {v:.1f}%, the average wage rose "
             f"{w_yy:.1f}%. In {q_long(ya)}, wages were still ahead, up {w_up_ya:.0f}% from "
             f"2020 against {up_ya:.0f}% for homes. By {q_long(P)}, prices had caught up and passed them.")
    kinds_p = (f"Older homes are driving the rise. Prices of existing homes went up {old:.1f}% in the year to "
               f"{q_long(P)}, and prices of newly built ones {new:.1f}%.")

    # Worked example at the average new home loan rate in the last month of each quarter.
    m0, m1 = f"{B[:4]}-{int(B[-1]) * 3:02d}", f"{P[:4]}-{int(P[-1]) * 3:02d}"
    r0, r1 = float(rates[m0]["housing"]), float(rates[m1]["housing"])
    price0, price1 = HOME, HOME * idx(P) / idx(B)
    pay0, pay1 = monthly_payment(price0 * LOAN_SHARE, r0), monthly_payment(price1 * LOAN_SHARE, r1)
    s0, s1 = 100 * pay0 / w0, 100 * pay1 / w1
    dep0, dep1 = price0 * (1 - LOAN_SHARE), price1 * (1 - LOAN_SHARE)
    ex_p = (f"Borrowing has also become cheaper. The average rate on new home loans was {r0:.2f}% in "
            f"{month_name(m0)} and {r1:.2f}% in {month_name(m1)}, Bulgarian National Bank (BNB) figures show. Take the "
            f"€{HOME:,} home again, bought with an {100 * LOAN_SHARE:.0f}% loan over {YEARS} years. In 2020 the monthly "
            f"payment would have been about €{pay0:,.0f}, or {s0:.0f}% of one average gross wage. For the "
            f"same home at today's price it would be about €{pay1:,.0f}, or {s1:.0f}%.")
    dep_p = (f"The down payment is where the higher price is felt at once. The {100 * (1 - LOAN_SHARE):.0f}% a buyer has to "
             f"bring would have grown from €{dep0:,.0f} to about €{round(dep1, -2):,.0f}. Each is worth "
             f"about {dep1 / w1:.0f} average gross monthly wages, but anyone whose pay rose more slowly than the "
             f"average has fallen behind.")
    if round(dep0 / w0) != round(dep1 / w1):
        raise ValueError("analysis_home_prices: the down payment sentence no longer fits.")

    lya = f"{int(LP[:4]) - 1}{LP[4:]}"
    l20 = f"2020{LP[4:]}"
    vol, vol20 = float(rates[LP]["housing_volume"]), float(rates[l20]["housing_volume"])
    loans_p = (f"Banks held €{loans[LP] / 1000:.1f} billion in home loans at the end of {month_name(LP)}, "
               f"{100 * (loans[LP] / loans[lya] - 1):.0f}% more than a year earlier and "
               f"{loans[LP] / loans[l20]:.1f} times the amount of {month_name(l20)}. New home loans agreed in that "
               f"month alone came to €{vol:,.0f} million, compared with €{vol20:,.0f} million in "
               f"{month_name(l20)}.")
    rules_p = (f'The BNB has tried to slow the lending. Since October 2024, a home loan may not exceed 85% of the '
               f'value of the property, payments on debt may not take more than half of the borrower\'s income, and the '
               f'longest term is 30 years, <a href="{BNR_LIMITS}">BNR reported</a>. In April 2026 the central bank '
               f'also announced a higher capital buffer that banks must hold, <a href="{NOVINITE}">Novinite '
               f'reported</a>.')
    why_p = (f'A property analyst at Global Property Guide <a href="{EURONEWS}">told Euronews</a> that rising '
             f'incomes, relatively affordable mortgages and demand for property as an investment are behind '
             f'the price growth in Bulgaria. Sales have cooled from their record in 2025, the last year before '
             f'the euro. In July, the agency Address described the market as entering a balancing phase, '
             f'<a href="{BNR_SALES}">according to BNR</a>. Eurostat\'s figures up to June do not show '
             f'prices slowing.')

    # Chart 1: homes and wages, base quarter = 100.
    qs = sorted(q for q in W if B <= q <= P)
    t1 = f"Home prices and average gross wage in Bulgaria, {q_short(B)} = 100"
    s = [{"name": "Homes", "key": "bg",
          "points": [{"period": q, "value": 100 * idx(q) / idx(B), "status": ""} for q in qs]},
         {"name": "Wages", "key": "ea",
          "points": [{"period": q, "value": 100 * W[q] / w0, "status": ""} for q in qs]}]
    o1 = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=lambda x: f"{x:.0f}", hover_label=q_short,
              x_label=lambda q: q[:4] if q.endswith("Q1") else "")
    c1 = line_chart(s, t1, 720, 340, "wide", **o1) + line_chart(
        s, t1, 360, 280, "narrow", **{**o1, "x_label": lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 2 else ""})
    l1 = ('<span class="key s-bg"></span>Home prices <span class="key s-ea"></span>Average gross wage '
          '<span class="hint">Neither series is adjusted for inflation.</span>')

    # Chart 2: EU ranking.
    t2 = f"Home prices, change from a year earlier, EU countries, {q_short(P)}"
    c2 = _bars(ranked)
    l2 = f'<span class="hint">EU average: {eu:.1f}%.{e(ranks.missing(ranked, q_short(P)))}</span>'

    rows = "\n".join(
        f'<tr><th scope="row">{q_short(q)}</th><td>{100 * idx(q) / idx(B):.0f}</td>'
        f'<td>{H[("BG", "TOTAL", "RCH_A", q)]:.1f}%</td><td>€{W[q]:,.0f}</td>'
        f'<td>{_yy(W, q)}</td></tr>' for q in reversed(qs[-13:]))

    hm, wm, bm = meta["sources"]["hpi"], meta["sources"]["wages"]["nsi"], meta["sources"]["bnb"]
    src1 = f"Eurostat, dataset {hm['dataset']}; NSI, average monthly wages"
    src2 = f"Eurostat, dataset {hm['dataset']}, retrieved {_date(hm['retrieved'])}"
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">+{v:.1f}%</span>
      <span class="num-label">Home prices in Bulgaria, {e(q_short(P))} against {e(q_short(ya))}. EU: +{eu:.1f}%</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(long_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Pay kept up for five years, then fell behind</h2>
    <div class="prose"><p>{e(wage_p)}</p><p>{e(gap_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, src1, BROWSER.format(hm['dataset']))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>What a mortgage on the same home costs now</h2>
      <p>{e(ex_p)}</p>
      <p>{e(dep_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Only Portugal had a faster rise</h2>
    <div class="prose"><p>{e(kinds_p)}</p><p>{why_p}</p></div>
    {embed.block(RANK_SLUG, PATH, t2, l2, c2, src2, BROWSER.format(hm['dataset']))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Home loans have reached €{loans[LP] / 1000:.0f} billion</h2>
      <p>{e(loans_p)}</p>
      <p>{rules_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Quarter by quarter</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Quarter</th><th scope="col">Home prices, {e(q_short(B))} = 100</th><th scope="col">Change in a year</th><th scope="col">Average gross wage</th><th scope="col">Change in a year</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">The {e(q_short(P))} house price figure and the wages since 2024 are marked provisional by Eurostat and NSI.</p>
    <p class="note">For the latest figures, see our pages on <a href="/house-prices/">house prices</a>,
    <a href="/wages/">wages</a> and <a href="/interest-rates-and-loans/">interest rates and loans</a>.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the index measures</h2>
      <p>The house price index follows the prices households pay for flats and houses, new and existing,
      including the land. It is a national average, so it says nothing about how prices
      in Sofia or Varna differ from those in a small town.</p>
    </div>
    <div>
      <h2>How the mortgage example works</h2>
      <p>It assumes equal monthly payments at a rate that stays fixed for {YEARS} years, using the
      average rate on new loans in June 2020 and June 2026. Fees, insurance and taxes are left out. Most
      buyers have different incomes, deposits and terms.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Home prices</dt><dd>Eurostat, <a href="{BROWSER.format(hm['dataset'])}">{e(hm['dataset_label'])}</a>
      ({e(hm['dataset'])}), updated {_date(hm['eurostat_updated'])}, retrieved {_date(hm['retrieved'])},
      <a href="{e(hm['query_url'])}">API query</a>.</dd>
      <dt>Wages</dt><dd>NSI, <a href="{e(wm['page_url'])}">average monthly wages and salaries by quarter</a>
      (<a href="{e(wm['file_url'])}">{e(wm['file'])}</a>), retrieved {_date(wm['retrieved'])}.</dd>
      <dt>Loans</dt><dd>BNB, <a href="{e(bm['pages']['rates'])}">interest rate statistics</a> and
      <a href="{e(bm['pages']['loans'])}">monetary statistics</a>, data for {month_name(LP)}, retrieved {_date(bm['retrieved'])}.</dd>
      <dt>News reports</dt><dd>Reasons for the price growth: Euronews, October 3, 2026. Lending limits: BNR, September 11, 2024.
      Capital buffer: Novinite, April 14, 2026. Sales: BNR, July 3, 2026.</dd>
    </dl>
    <p>The indices with {e(q_short(B))} = 100, the wage changes and the mortgage example are our calculations.</p>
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
             "sources": "Eurostat, NSI, BNB, Euronews, BNR and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _yy(w: dict, q: str) -> str:
    return f"{100 * (w[q] / w[f'{int(q[:4]) - 1}{q[4:]}'] - 1):.1f}%"


def _bars(ranked) -> str:
    return f'<ol class="ranking">\n{ranks.bars(ranked, lambda x: f"{x:.1f}%".replace("-", chr(0x2212)))}\n</ol>'


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
