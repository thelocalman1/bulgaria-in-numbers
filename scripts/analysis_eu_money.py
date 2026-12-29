"""Analysis article: EU money for Bulgaria after the recovery plan (December 29, 2026).

The figures come from data/analysis/eu-money-2025/, a copy of data/eu-money/ as it stood on
December 29, 2026 (European Commission, EU spending and revenue, 2007 to 2025). The payments made in
2026 and the state of the 2021 to 2027 programs are from the news reports linked below.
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
import nav
import page_eu_money as em
import ranks
import seo
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY

SLUG = "eu-money-2025"
FUNDS_SLUG = "analysis-eu-funds-bulgaria-2007-2025"
NET_SLUG = "analysis-eu-net-receipts-2007-2025"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-29"
DIR = ROOT / "data" / "analysis" / SLUG

SOFIA_GLOBE = "https://sofiaglobe.com/2026/12/23/european-commission-completes-payment-of-nextgenerationeu-funds-to-bulgaria/"
ECONOMIC = "https://www.economic.bg/en/a/view/bulgaria-receives-final-1-8-billion-under-its-recovery-plan"
OBCT = "https://www.balcanicaucaso.org/en/cp_article/eu-delays-in-spending-cohesion-funds/"
NOVINITE = "https://www.novinite.com/view_news.php?id=240285"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "EU recovery money for Bulgaria has ended, and regional funds are slow to take its place",
    "Bulgaria has received €40 billion from the EU since 2007 and paid in €11 billion",
    "Regional funds for Bulgaria hit a 13-year low in 2024 while EU recovery money kept coming",
]
TITLE = TITLES[0]
DEK = "The last recovery payment arrived on December 23."
TOPIC = "Public money"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    with (DIR / "eu-money.csv").open(newline="", encoding="utf-8") as f:
        v = {(r["geo"], r["period"], r["item"]): float(r["value"]) for r in csv.DictReader(f)}
    years = [str(y) for y in range(2007, 2026)]
    bg = lambda k, y: v[("BG", str(y), k)]  # noqa: E731
    t = em.totals(v, years)
    ratio = t["received"] / t["paid"]
    coh = {int(y): bg("cohesion", y) for y in years}
    farm = {int(y): bg("natural", y) for y in years}
    regular = {int(y): bg("budget", y) - bg("paid", y) for y in years}
    eu_coh = {int(y): sum(x for (_g, p, k), x in v.items() if k == "cohesion" and p == y) for y in years}
    rec2, coh2 = (bg("recovery", 2024) + bg("recovery", 2025)), coh[2024] + coh[2025]
    before = sum(coh[y] for y in range(2014, 2024)) / 10
    ranked = ranks.order(em.net_share(v, years), high_first=True)

    # The headlines, subheadings and some phrases are typed, so check what they claim.
    ok = (years[-1] == "2025" and round(t["received"] / 1000) == 40 and round(t["paid"] / 1000) == 11
          and round(ratio, 1) == 3.7
          and all(coh[y] > coh[2024] for y in range(2012, 2026) if y != 2024) and coh[2011] < coh[2024]
          and all(regular[y] > max(regular[2024], regular[2025]) for y in range(2012, 2024))
          and regular[2011] < min(regular[2024], regular[2025])
          and rec2 > coh2 and coh2 / 2 < 0.65 * before
          and min(eu_coh, key=eu_coh.get) == 2024
          and all(1000 < farm[y] < 1250 for y in range(2014, 2026)) and farm[2025] > 1.7 * coh[2025]
          and [g for g, _x in ranked[:4]] == ["LT", "LV", "HU", "BG"] and len(ranked) == 26)
    if not ok:
        raise ValueError("analysis_eu_money: the typed text no longer matches the data.")

    mn = lambda x: f"€{x:,.0f} million"  # noqa: E731
    bn, bn2 = em.bn, (lambda x: em.bn(x, 2))
    hook = (f'On December 23 the European Commission paid Bulgaria €1.76 billion, the last installment of the country\'s '
            f'recovery plan. The plan has brought in <a href="{SOFIA_GLOBE}">€6.11 billion</a> in grants since 2022, and no '
            f'more will follow.')
    lead = (f"Payments from the EU's regional funds, which normally pay for roads, water systems and job training, have "
            f"meanwhile been weak. Bulgaria received {mn(coh[2024])} from them in 2024, the least since 2011, and "
            f"{mn(coh[2025])} in 2025, according to the Commission's yearly accounts.")
    funds_p = (f"Over those two years recovery money brought Bulgaria {bn2(rec2)}, compared with {bn2(coh2)} from the regional "
               f"funds. The regional funds averaged {bn2(coh2 / 2)} a year in that period, down from {bn2(before)} a year "
               f"between 2014 and 2023.")
    farm_p = (f"Farm and rural money, the other large stream, barely moves. It has stayed between €1.0 billion and "
              f"€1.25 billion every year since 2014, and in 2025 it was {farm[2025] / coh[2025]:.1f} times as large as the "
              f"regional payments.")
    regular_p = (f"Without recovery money, Bulgaria would have received {bn2(regular[2025])} more than it paid into the EU "
                 f"budget in 2025. The figure for 2024 was almost the same, and both were the smallest since 2011.")
    slow_p = (f'The drop is not only Bulgarian. Regional payments across the EU came to {bn(eu_coh[2024])} in 2024, the lowest '
              f'in any year since 2007. The programs for 2021 to 2027 started late, and governments gave '
              f'priority to recovery projects because those had to be finished by 2026, according to an analysis by '
              f'<a href="{OBCT}">OBC Transeuropa</a>. It found that 5.4% of the EU\'s regional money for the period had been '
              f'spent by the end of 2024, and 3.7% in Bulgaria.')
    risk_p = (f'Unspent money can be lost. In August <a href="{NOVINITE}">Novinite reported</a> that Bulgaria\'s regional '
              f'development program had requested €126 million from Brussels up to May 2026, while €800 million had to '
              f'be declared by the end of the year to keep the full allocation. The government approved measures '
              f'to speed up the work. We have found no official figure yet for '
              f'how much was declared.')
    total_p = (f"Bulgaria received {bn(t['received'])} from the EU between joining in 2007 and the end of 2025, and paid in "
               f"{bn(t['paid'])}. That is about €{ratio:.2f} back for every euro. Recovery money accounts for {bn(t['recovery'])} "
               f"of what was received in those years.")
    share = dict(ranked)["BG"]
    rank_p = (f"Measured against the size of the economy, the gain was worth {share:.1f}% of national income over the "
              f"19 years. Only Lithuania, Latvia and Hungary gained more. In euros, Poland is far ahead of everyone.")
    net_eur = {g: sum(em.received(v, y, g) - v[(g, y, "administration")] - v[(g, y, "paid")] for y in years) for g, _x in ranked}
    top = sorted(net_eur, key=net_eur.get, reverse=True)
    if top[0] != "PL" or net_eur["PL"] < 1.5 * net_eur[top[1]]:
        raise ValueError("analysis_eu_money: Poland is no longer far ahead.")
    next_p = (f'The totals for 2026 will look strong when the Commission publishes them, because '
              f'<a href="{ECONOMIC}">€2.84 billion</a> of recovery money arrived this year. From 2027 the amount Bulgaria '
              f'receives will depend mostly on farm payments and on how quickly the regional programs start to spend.')

    got = _date(meta["retrieved"])
    src = f"European Commission, EU spending and revenue, file of {_date(meta['file_date'])}, retrieved {got}"
    url = meta["page_url"]
    t1 = "EU regional funds and recovery money received by Bulgaria, 2007 to 2025"
    pts = lambda k, first: [{"period": y, "value": bg(k, y), "status": ""} for y in years if int(y) >= first]  # noqa: E731
    s1 = [{"name": "Regional", "key": "bg", "points": pts("cohesion", 2007)},
          {"name": "Recovery", "key": "ea", "points": pts("recovery", 2020)}]
    o1 = dict(tick_fmt=lambda x: f"€{x / 1000:g}bn" if x else "0", value_fmt=em.short, hover_label=str)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=lambda p: p if int(p) % 3 == 1 else "", **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=lambda p: p if int(p) % 6 == 1 else "", **o1))
    l1 = ('<span class="key s-bg"></span>Regional funds <span class="key s-ea"></span>Recovery money '
          '<span class="hint">Euros per year, in the prices of each year.</span>')
    t2 = "Money received from the EU minus money paid in, 2007 to 2025"
    c2 = viz.diverging([(COUNTRY[g], x) for g, x in ranked], em.signed, bold="Bulgaria")
    l2 = ('<span class="hint">Share of gross national income over the whole period. Croatia joined in 2013 and is not '
          'included.</span>')

    spans = [(2007, 2013), (2014, 2020), (2021, 2025)]
    def avg(f, a, b):  # noqa: E306
        return sum(f(y) for y in range(a, b + 1)) / (b - a + 1)
    rec = lambda y: bg("budget", y) + bg("recovery", y)  # noqa: E731
    items = [("Regional funds", lambda y: coh[y]), ("Farming, rural areas and the environment", lambda y: farm[y]),
             ("Recovery money", lambda y: bg("recovery", y)),
             ("Everything else", lambda y: bg("budget", y) - coh[y] - farm[y]),
             ("Total received", rec), ("Paid in", lambda y: bg("paid", y)), ("Difference", lambda y: rec(y) - bg("paid", y))]

    def cell(x):
        return f"€{x:,.0f}m" if x else "None"
    rows = "\n".join(f'<tr><th scope="row">{e(n)}</th>' + "".join(f"<td>{cell(avg(f, a, b))}</td>" for a, b in spans) + "</tr>"
                     for n, f in items)
    heads = "".join(f'<th scope="col">{a} to {b}</th>' for a, b in spans)

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{nav.icon("newspaper", "ico", 18)}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">€{coh[2024]:,.0f} million</span>
      <span class="num-label">Paid to Bulgaria from the EU's regional funds in 2024, the least since 2011</span>
    </div>
    <div class="explain">
      <p>{hook}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Two years when recovery money outweighed regional funds</h2>
    <div class="prose"><p>{e(funds_p)}</p><p>{e(regular_p)}</p><p>{e(farm_p)}</p></div>
    {embed.block(FUNDS_SLUG, PATH, t1, l1, c1, src, url)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Why the regional programs fell behind</h2>
      <p>{slow_p}</p>
      <p>{risk_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Bulgaria's gain since 2007 is the fourth largest for its size</h2>
    <div class="prose"><p>{e(total_p)}</p><p>{e(rank_p)}</p></div>
    {embed.block(NET_SLUG, PATH, t2, l2, c2, src, url)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>What 2026 and 2027 will look like</h2>
      <p>{next_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>An average year under each EU budget</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Per year</th>{heads}</tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">The third column covers the first five years of the 2021 to 2027 budget. Every single year is on our
    <a href="/eu-money/">EU money</a> page.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What counts as regional funds here</h2>
      <p>The Commission calls this heading cohesion policy. Some of the EU's extra pandemic money also went through
      regional and rural programs, and the accounts list it as recovery money.</p>
    </div>
    <div>
      <h2>Why €6.11 billion is not in the chart</h2>
      <p>That sum covers the recovery plan up to December 2026. The accounts stop at 2025, and their recovery line
      also includes smaller EU pandemic programs, so the two numbers should not be added or subtracted.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>European Commission, <a href="{e(url)}">EU spending and revenue</a>, file of {_date(meta['file_date'])}</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>News and analysis</dt><dd>Final recovery payment and plan total: The Sofia Globe, December 23, 2026. Recovery
      payments in 2026: Economic.bg, December 2026. Regional spending by the end of 2024: OBC Transeuropa, May 13, 2025. Regional
      development program: Novinite, August 25, 2026. EU funding of the bridge in the photo: The Sofia Globe, June 14, 2013.</dd>
    </dl>
    <p>Sums, averages, shares and rankings are our calculations. The country comparison leaves out spending on the EU's own
    institutions, most of which goes to Belgium and Luxembourg. The Commission notes that dividing EU spending among
    countries is never exact.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ul class=\"diverging\">.*?</ul>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "the European Commission, The Sofia Globe, Economic.bg, OBC Transeuropa and Novinite",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": FUNDS_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry
