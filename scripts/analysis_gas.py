"""Article: the price of natural gas for homes, January 2023 to the winter of 2026-27 (January 5, 2027).

Every price comes from data/analysis/gas-prices-2027/ (freeze_gas_article.py), which is the energy
regulator KEVR's monthly decisions. Prices are in euros for 1,000 kilowatt-hours before VAT, the same
number as KEVR's euros per MWh. The text goes in order of time, up to January 2027.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from chart import line_chart
from common import ROOT, month_name, month_short
import embed
import seo
import viz
from analysis_photo import photo_html, photo_entry

SLUG = "gas-prices-2027"
TIME_SLUG = "analysis-gas-prices-homes-sofia"
TOWN_SLUG = "analysis-gas-prices-homes-towns"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2027-01-05"
DIR = ROOT / "data" / "analysis" / SLUG
TOPIC = "Energy"
VAT = 0.20
DEC, JAN = "2026-12", "2027-01"
EURONEWS = "https://www.euronews.com/2026/10/27/european-natural-gas-prices-soar-what-it-means-for-your-winter-bills"
NOVINITE = "https://www.novinite.com/articles/242284"
FAKTI = ("https://fakti.bg/en/bulgaria/1096582-kevr-blamira-rumen-radev-gazat-poskapva-s-rekordnite-3252-prez-noemvri-"
         "do-5843-evro")
SOFIA_GLOBE = "https://sofiaglobe.com/2026/11/02/bulgaria-utilities-regulator-raises-gas-prices-by-32-5-for-november-2026/"
BNR = "https://bnrnews.bg/sofia/post/573746/bitovite-potrebiteli-na-gaz-shte-poluchat-kompensatsii-direktno-vav-fakturite-si"
E_NEWS = ("https://3e-news.net/bg/a/view/75724/kevr-shte-obsydi-predlojenieto-na-bulgargaz-za-cena-na-gaza-ot-"
          "70-77-evro-m-vtch-za-januari-2027-g")
CHASA = "https://www.24chasa.bg/biznes/article/24179751"
PICK = 2   # the headline Pesho picked, January 1


def available() -> bool:
    return (DIR / "meta.json").exists()


def _read() -> tuple[dict, dict, list, dict]:
    with (DIR / "prices.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with (DIR / "towns.csv").open(newline="", encoding="utf-8") as f:
        towns = [(r["place"], float(r["home"])) for r in csv.DictReader(f)]
    return ({r["period"]: float(r["home"]) for r in rows}, {r["period"]: float(r["bulgargaz"]) for r in rows}, towns,
            json.loads((DIR / "meta.json").read_text()))


def eur(v: float) -> str:
    return f"€{v:.0f}"


def titles() -> list[str]:
    home, _gas, _towns, _meta = _read()
    last = max(home)
    was = f"{int(last[:4]) - 1}{last[4:]}"
    up = round(viz.pct_change(home[last], home[was]))
    return [
        f"Natural gas for homes in Sofia costs {up}% more than a year ago, and the state is refunding part of the rise",
        f"The price of gas for homes in Sofia went from {eur(home[was])} to {eur(home[last])} in a year, before a state refund",
        f"Few homes in Bulgaria use natural gas, but those in Sofia that do face prices {up}% higher than a year ago",
    ]


TITLES = titles() if available() else [""] * 3
TITLE = TITLES[PICK - 1]


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def build(page) -> tuple[str, dict]:
    home, gas, towns, meta = _read()
    e = html.escape
    last = max(home)
    was = f"{int(last[:4]) - 1}{last[4:]}"
    ref, share = meta["refund"], meta["share"]
    refund = lambda p: round(ref["share"] * max(0.0, gas[p] - ref["reference"]), 2)  # noqa: E731
    net = lambda p: round(home[p] - refund(p), 2)  # noqa: E731
    up = lambda new, old: round(viz.pct_change(new, old))  # noqa: E731
    low = min(home, key=home.get)
    m = month_name
    dear, cheap = towns[-1], towns[0]

    # Some words are typed, so check what they claim.
    y26 = [f"2026-{i:02d}" for i in range(1, 13)]
    ok = (min(home) == "2023-01" and home["2023-01"] == max(home.values()) and low == "2024-05" and last == JAN
          and all(home[p] < home[DEC] for p in home if "2023-01" < p < DEC) and home[DEC] < home[JAN] and abs((home[JAN] - gas[JAN]) - (home[DEC] - gas[DEC])) < 0.1
          and all(gas[b] > gas[a] for a, b in zip(y26[5:], y26[6:])) and gas["2026-06"] < gas["2026-05"]
          and home["2026-11"] / home["2026-10"] == max(home[b] / home[a] for a, b in zip(y26, y26[1:]))
          and [t for t, _v in towns[-3:]] == ["Karlovo", "Gotse Delchev", "Svilengrad"] and dict(towns)["Sofia"] == home[last]
          and dear[0] == "Svilengrad" and cheap[0] == "Svishtov" and ref["share"] == 0.5)
    if not ok:
        raise ValueError("analysis_gas: the typed text no longer matches the data.")

    dek = (f"After the refund, the {m(last)} price comes to {eur(net(last))} for 1,000 kilowatt-hours, "
           f"{up(net(last), home[was])}% more than a year earlier.")
    hook = (f"In {m(last)}, homes in Sofia that use natural gas can be charged up to {eur(home[last])} for every 1,000 kilowatt-hours. "
            f"In {m(was)} the limit was {eur(home[was])}.")
    lead = (f"The energy regulator KEVR sets this limit every month. The prices here are for customers of Overgas, the supplier in Sofia, and do "
            f"not include VAT of {VAT:.0%}. With VAT, {eur(home[last])} becomes {eur(home[last] * (1 + VAT))}.")
    then_p = (f"In {m('2023-01')}, after Russia's invasion of Ukraine had pushed up gas prices across Europe, the limit in Sofia was "
              f"{eur(home['2023-01'])}. It then fell, and by {m(low)} it was down to {eur(home[low])}.")
    then2_p = (f"It was higher again in 2025, and ended that year at {eur(home['2025-12'])}. In the first half of 2026 it changed little, and in June "
               f"it stood at {eur(home['2026-06'])}.")
    rise_p = (f"From July 2026 the price went up every month. It reached {eur(home['2026-10'])} in October. The largest increase came in November, "
              f"when it rose to {eur(home['2026-11'])}, and in December it was {eur(home[DEC])}, the highest since {m('2023-01')}.")
    war_p = ("The cause was outside Bulgaria. The war with Iran and the closure of the Strait of Hormuz stopped deliveries of liquefied gas from "
             "Qatar, and Europe was heading into the winter with little gas in storage,")
    parts_p = (f"Overgas buys its gas from the state company Bulgargaz, which charged {eur(gas['2025-12'])} for 1,000 kilowatt-hours in December 2025 "
               f"and {eur(gas[DEC])} in December 2026. The rest of what homes pay covers delivery through the city network and the "
               f"supplier's costs. That part hardly changed.")
    ref_p = (f"On December 16 the government decided to refund part of the increase. Homes get back half of the amount by which the "
             f"Bulgargaz price exceeds €{ref['reference']:.2f} for 1,000 kilowatt-hours. The refund covers November 2026 to March 2027.")
    ref2_p = (f"For December it comes to {eur(refund(DEC))}, which lowers the price from {eur(home[DEC])} to {eur(net(DEC))}. That is still "
              f"{up(net(DEC), home['2025-12'])}% more than in December 2025. About {ref['households']:,} households qualify. They do not have to "
              f"apply, because suppliers take the refund off the bill.")
    asked = (f'Bulgargaz first asked for an increase of 8.9% for January, as <a href="{E_NEWS}" hreflang="bg">3e-news</a> reported. By the end of '
             f'December gas prices in Europe had fallen, and its chief executive said that about 4.5% would be enough, according to '
             f'<a href="{CHASA}" hreflang="bg">24 Chasa</a>.')
    jan_p = (f'KEVR asked the company for a lower price and on January 1 approved an increase of {viz.pct_change(gas[JAN], gas[DEC]):.1f}%, '
             f'<a href="{NOVINITE}">Novinite</a> reported.')
    jan2_p = (f"The limit for homes in Sofia went up by less, "
             f"{viz.pct_change(home[JAN], home[DEC]):.1f}%, because the cost of delivery stayed almost the same. It is now {eur(home[JAN])}. The refund "
             f"for January is {eur(refund(JAN))}, which brings the price to {eur(net(JAN))}.")
    town_p = (f"Every local supplier has its own limit. In {m(last)} it ranged from {eur(cheap[1])} in {cheap[0]} to {eur(dear[1])} in {dear[0]}. The "
              f"limits in Svilengrad, Gotse Delchev and Karlovo include the extra cost of supplying the gas in compressed form.")
    few_p = (f"Natural gas is a small part of how homes in Bulgaria are heated. In {share['period']} it covered {share['bg']}% of the energy "
             f"households used. The EU average was {share['eu']}%.")
    few2_p = ("Electricity and district heating for homes have separate prices, which KEVR left unchanged on January 1. The government says they "
              "will not go up before July 2027,")

    got = _date(meta["retrieved"])
    src = f"KEVR, Decision {meta['decision']} of {_date(meta['decision_date'])}"
    pts = [{"period": p, "value": v, "status": ""} for p, v in sorted(home.items())]
    t1 = f"Highest price of natural gas for homes in Sofia, {month_short('2023-01')} to {month_short(last)}"
    opt = dict(tick_fmt=lambda v: f"€{v:g}", value_fmt=eur, hover_label=month_short, floor_zero=True,
               x_label=lambda p: p[:4] if p.endswith("-01") else "")
    one = [{"name": "Homes, Sofia", "key": "bg", "points": pts}]
    c1 = line_chart(one, t1, 720, 340, "wide", **opt) + line_chart(one, t1, 360, 280, "narrow", **opt)
    l1 = '<span class="key s-bg"></span>Overgas customers in Sofia <span class="hint">Euros for 1,000 kWh, before VAT and before the refund.</span>'
    t2 = f"Highest price of natural gas for homes by town, {m(last)}"
    c2 = '<ol class="ranking">\n' + "\n".join(
        f'<li class="{"me" if n == "Sofia" else ""}"><span class="c">{e(n)}</span><span class="bar"><i style="width:{100 * v / dear[1]:.1f}%"></i></span>'
        f'<span class="v">{eur(v)}</span></li>' for n, v in towns[::-1]) + "\n</ol>"
    trs = "\n".join(f'<tr><th scope="row">{m(p)}</th><td>€{home[p]:.2f}</td><td>€{refund(p):.2f}</td><td>€{net(p):.2f}</td></tr>'
                    for p in sorted(home) if p >= ref["first"])

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(dek)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{eur(home[last])}</span>
      <span class="num-label">The most that homes in Sofia can be charged for 1,000 kWh of natural gas in {m(last)}, before VAT</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>From 2023 to the summer of 2026</h2>
    <div class="prose"><p>{e(then_p)}</p>
    <p>{e(then2_p)}</p></div>
    {embed.block(TIME_SLUG, PATH, t1, l1, c1, src + f" and earlier decisions, retrieved {got}", meta["url"])}
  </section>

  <section class="block">
    <h2>Six increases in the second half of 2026</h2>
    <div class="prose"><p>{e(rise_p)}</p>
    <p>{e(war_p)} <a href="{EURONEWS}">Euronews</a> reported in October.</p>
    <p>{e(parts_p)}</p></div>
  </section>

  <section class="block">
    <h2>What the refund changes</h2>
    <div class="prose"><p>{e(ref_p)}</p>
    <p>{e(ref2_p)}</p></div>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">1,000 kWh in Sofia, before VAT</th><th scope="col">Price</th><th scope="col">Refund</th><th scope="col">After the refund</th></tr></thead>
      <tbody>
{trs}
      </tbody>
    </table></div>
  </section>

  <section class="block">
    <h2>The price for January</h2>
    <div class="prose"><p>{asked}</p>
    <p>{jan_p}</p>
    <p>{e(jan2_p)}</p></div>
  </section>

  <section class="block">
    <h2>Prices in other towns</h2>
    <div class="prose"><p>{e(town_p)}</p></div>
    {embed.visual(TOWN_SLUG, PATH, t2, c2, legend="Euros for 1,000 kWh, before VAT and before the refund. Ten of the places with a gas network.", source=f"{src}, retrieved {got}", source_url=meta["url"])}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Who is affected</h2>
      <p>{e(few_p)}</p>
      <p>{e(few2_p)} <a href="{FAKTI}">Fakti.bg</a> reported.</p>
    </div>
    <p class="note">New prices appear every month on our <a href="/natural-gas-prices/">natural gas prices</a> page.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Gas prices</dt><dd><a href="{e(meta['url'])}" hreflang="bg">{e(src)}</a> (in Bulgarian), and the regulator's earlier monthly decisions since January 2023.</dd>
      <dt>The refund</dt><dd><a href="{e(ref['url'])}" hreflang="bg">Overgas</a> and <a href="{BNR}" hreflang="bg">Bulgarian National Radio</a> (both in Bulgarian).</dd>
      <dt>Gas in household energy</dt><dd>Eurostat, dataset <a href="https://ec.europa.eu/eurostat/databrowser/view/nrg_d_hhq/default/table?lang=en">nrg_d_hhq</a>, updated {_date(share['updated'])}.</dd>
      <dt>The November increase</dt><dd><a href="{SOFIA_GLOBE}">The Sofia Globe</a>, November 2, 2026.</dd>
      <dt>The January decision</dt><dd><a href="{NOVINITE}">Novinite</a>, January 2, 2027, also for electricity and heating prices.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>KEVR publishes prices in euros per megawatt-hour, which equals 1,000 kilowatt-hours. They include delivery through the city network
    but not the charge for the national pipelines, excise duty or VAT. Prices before 2026 were set in leva and are converted at the fixed rate of
    1.95583 leva to the euro. Percentages, the refund for each month and the price after it are our calculations. We take the
    refund off the price before VAT, because the announcement does not say how VAT is treated.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": dek, "topic": TOPIC, "published": PUBLISHED,
             "sources": "KEVR, Eurostat", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TIME_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", dek, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
