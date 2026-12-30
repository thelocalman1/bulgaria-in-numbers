"""Analysis article: deaths at work from explosions, fires and electrical faults in Bulgaria.

Figures come from Eurostat hsw_ph3_06 (data/accidents/, fetched by fetch_accidents.py) and,
for the list of incidents, from data/analysis/plant-explosions/incidents.csv. That file is kept
by hand: each row is one blast at an industrial site, copied from the news report that is
linked in the row (outlet, title and address are in the file). The article is dated, so it reads Eurostat's figures only up to LAST_YEAR and
its text does not change when Eurostat adds a new year.
"""
from __future__ import annotations

import csv
import html
import json
from datetime import date

from common import ROOT
from chart import line_chart
import embed
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import load_csv

SLUG = "plant-explosions-bulgaria"
CHART_SLUG = "analysis-explosion-fire-rate"
PATH = f"/articles/{SLUG}/"
PUBLISHED = "2026-12-14"
LAST_YEAR = "2024"
DATA_DIR = ROOT / "data" / "accidents"
PHOTO_DIR = ROOT / "data" / "analysis" / "plant-explosions"
INCIDENTS = ROOT / "data" / "analysis" / "plant-explosions" / "incidents.csv"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/hsw_ph3_06/default/table?lang=en"

# News reports cited in the text. Novinite is linked once in the text and at most twice in the
# incident table, so readers see a range of outlets.
BARIC_TOLL = "https://bta.bg/en/news/balkans/1266505-death-toll-from-serbian-explosives-factory-blasts-rises-to-14"
NOVA_EXPERTS = ("https://nova.bg/news/view/2026/12/14/562812/%D1%81%D0%B0%D0%B1%D0%BE%D1%82%D0%B0%D0%B6-%D0%B8%D0%BB%D0%B8-%D0%"
                "BF%D1%80%D0%BE%D0%B8%D0%B7%D0%B2%D0%BE%D0%B4%D1%81%D1%82%D0%B2%D0%B5%D0%BD%D0%B0-%D0%B0%D0%B2%D0%B0%D1%80%D0%B"
                "8%D1%8F-%D0%B7%D0%B0%D1%81%D1%82%D1%80%D0%B0%D1%88%D0%B5%D0%BD%D0%B8-%D0%BB%D0%B8-%D1%81%D0%B0-%D0%B1%D1%8A%D0"
                "%BB%D0%B3%D0%B0%D1%80%D1%81%D0%BA%D0%B8%D1%82%D0%B5-%D0%B2%D0%BE%D0%B5%D0%BD%D0%BD%D0%B8-%D0%B7%D0%B0%D0%B2%D0%BE%D0%B4%D0%B8-%D1%81%D0%BB%D0%B5%D0%B4-%D1%82%D1%80%D0%B0%D0%B3%D0%B5%D0%B4%D0%B8%D1%8F%D1%82%D0%B0-%D0%B2-%D1%81%D1%8A%D1%80%D0%B1%D0%B8%D1%8F/")
N_EMCO_SEP = "https://www.novinite.com/articles/240575/Yet+Another+EMCO+Warehouse+Fire+Raises+Sabotage+Fears+in+Bulgaria"

TITLE = "Explosions at Bulgarian plants: fewer deaths than a decade ago, still far above the EU rate"
DEK = "Serbia's blast at Prva Iskra has put arms plants back in the news."
TOPIC = "Safety at work"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists() and INCIDENTS.exists()


def _series(rows, geo, nace, unit, dev):
    pts = [r for r in rows if r["geo"] == geo and r["nace_r2"] == nace and r["unit"] == unit
           and r["deviation"] == dev and r["period"] <= LAST_YEAR]
    return sorted(pts, key=lambda r: r["period"])


def _n(v: float) -> str:
    return f"{v:,.0f}"


def _times(a: float, b: float) -> str:
    r = a / b
    return f"{r:.0f} times" if r >= 2.95 else f"{r:.1f} times"


WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def _arms_phrase(k: int, n: int) -> str:
    if k == n:
        return "All of them were"
    if k == n - 1:
        return "All but one were"
    return f"{WORDS.get(k, str(k)).capitalize()} of them were"


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def load_incidents() -> list[dict]:
    with INCIDENTS.open(newline="") as f:
        return list(csv.DictReader(f))


def build(page) -> tuple[str, dict]:
    rows = load_csv(DATA_DIR / "fatal_accidents_by_cause.csv")
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    e = html.escape

    bg_all = _series(rows, "BG", "TOTAL", "NR", "TOTAL")
    bg_fire = _series(rows, "BG", "TOTAL", "NR", "DEV_1")
    bg_fire_c = _series(rows, "BG", "C", "NR", "DEV_1")
    eu_all = _series(rows, "EU27_2020", "TOTAL", "NR", "TOTAL")
    eu_fire = _series(rows, "EU27_2020", "TOTAL", "NR", "DEV_1")
    bg_rate = _series(rows, "BG", "TOTAL", "RT_INC", "DEV_1")
    eu_rate = _series(rows, "EU27_2020", "TOTAL", "RT_INC", "DEV_1")
    first, last = bg_fire[0]["period"], bg_fire[-1]["period"]

    total_fire = sum(r["value"] for r in bg_fire)
    total_all = sum(r["value"] for r in bg_all)
    total_fire_c = sum(r["value"] for r in bg_fire_c)
    share_bg = 100 * total_fire / total_all
    share_eu = 100 * sum(r["value"] for r in eu_fire) / sum(r["value"] for r in eu_all)
    peak = max(bg_fire, key=lambda r: r["value"])
    low = min(bg_fire, key=lambda r: r["value"])
    r_bg, r_eu = bg_rate[-1]["value"], eu_rate[-1]["value"]
    ratios = [b["value"] / u["value"] for b, u in zip(bg_rate, eu_rate) if u["value"]]

    incidents = load_incidents()
    inc_dead = sum(int(i["killed"] or 0) for i in incidents)
    arms = [i for i in incidents if any(w in i["site"].lower() for w in ("arms", "ammunition", "explosives", "military"))]

    # Text. Every number below is computed from the data above.
    lead = (f"Between {first} and {last}, {_n(total_fire)} people died at work in Bulgaria in "
            f"accidents that Eurostat puts down to an explosion, a fire or an electrical fault. "
            f"That is {share_bg:.0f}% of all fatal work accidents in the country over those years, "
            f"against {share_eu:.0f}% across the EU.")
    hook = (f'The explosions at the Prva Iskra plant in Barič near Belgrade on December 12, 2026 left '
            f'<a href="{BARIC_TOLL}">at least 14 people dead</a> and '
            f'more than 1,700 injured, according to Serbian officials on '
            f'December 14. Bulgaria has had its own run of plant blasts, most of them at factories that '
            f'make arms, ammunition or explosives.')
    rate_txt = (f"In {last}, the death rate from these causes was {r_bg:.2f} per 100,000 workers in "
                f"Bulgaria and {r_eu:.2f} in the EU, so a Bulgarian worker was about {_times(r_bg, r_eu)} "
                f"as likely to die this way. The gap has been at least {min(ratios):.0f} times "
                f"in every year since {first}.")
    midzhur = ", the year of the Midzhur blast at Gorni Lom" if peak["period"] == "2014" else ""
    trend_txt = (f"The worst year was {peak['period']}, with {_n(peak['value'])} deaths{midzhur}. "
                 f"The lowest was {low['period']}, with {_n(low['value'])}. "
                 f"Numbers this small move a lot from one year to the next, so a single accident can "
                 f"double a year's total.")
    c_txt = (f"Manufacturing, which includes the arms plants, accounts for {_n(total_fire_c)} of the "
             f"{_n(total_fire)} deaths. The other {_n(total_fire - total_fire_c)} happened in other parts "
             f"of the economy.")
    c_head = ("Most of these deaths happen outside manufacturing" if total_fire_c < total_fire / 2
              else "Most of these deaths happen in manufacturing")
    peak_head = "The Midzhur year stands out" if midzhur else f"The worst year was {peak['period']}"
    list_txt = (f"The table lists {len(incidents)} explosions at industrial sites since {incidents[0]['source_published'][:4]} "
                f"reported in the news. Together they killed {inc_dead} people, according to the first "
                f"official figures in those reports. {_arms_phrase(len(arms), len(incidents))} at sites "
                f"that make or store arms, ammunition or explosives.")

    # Chart: death rate from explosions, fires and electrical faults, Bulgaria and EU.
    def pts(s):
        return [{"period": r["period"], "value": r["value"], "status": r["status"]} for r in s]

    series = [{"name": "Bulgaria", "key": "bg", "points": pts(bg_rate)},
              {"name": "EU", "key": "ea", "points": pts(eu_rate)}]
    ctitle = (f"Deaths at work from explosions, fires and electrical faults per 100,000 workers, "
              f"Bulgaria and EU, {first} to {last}")
    opts = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=lambda v: f"{v:.2f}", hover_label=str)
    chart = (line_chart(series, ctitle, 720, 340, "wide", x_label=lambda p: p if int(p) % 2 == 0 else None, **opts)
             + line_chart(series, ctitle, 360, 280, "narrow", x_label=lambda p: p if int(p) % 4 == 0 else None, **opts))

    # Year table.
    by = lambda s: {r["period"]: r for r in s}  # noqa: E731
    A, F, C, RB, RE = by(bg_all), by(bg_fire), by(bg_fire_c), by(bg_rate), by(eu_rate)
    flag = lambda r: (f'<span class="flag" title="Eurostat flag: break in the series">{e(r["status"])}</span>'  # noqa: E731
                      if r and r["status"] else "")
    trows = "\n".join(
        f'<tr><th scope="row">{p}</th><td>{_n(A[p]["value"])}{flag(A[p])}</td><td>{_n(F[p]["value"])}</td>'
        f'<td>{_n(C[p]["value"])}</td><td>{RB[p]["value"]:.2f}</td><td>{RE[p]["value"]:.2f}</td></tr>'
        for p in reversed([r["period"] for r in bg_fire]))

    def report_cell(i):
        return f'<a href="{e(i["source_url"])}" title="{e(i["source_title"])}">{e(i["outlet"])}</a>'

    outlets = sorted({i["outlet"] for i in incidents})

    irows = "\n".join(
        f'<tr><td class="d">{e(_date(i["source_published"]))}</td><td class="t">{e(i["site"])}<span>{e(i["place"])}</span></td>'
        f'<td class="k" data-l="Killed">{e(i["killed"]) if i["killed"] != "" else "n/a"}</td>'
        f'<td class="k" data-l="Injured">{e(i["injured"]) if i["injured"] != "" else "n/a"}</td>'
        f'<td class="s">{report_cell(i)}</td></tr>'
        for i in reversed(incidents))

    retrieved = _date(meta["retrieved"])
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/articles/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(PHOTO_DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{_n(total_fire)}</span>
      <span class="num-label">Deaths at work in Bulgaria from explosions, fires and electrical faults, {first} to {last}</span>
    </div>
    <div class="explain">
      <p>{hook}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>A Bulgarian worker is far more likely to die in a blast or fire</h2>
    <div class="prose"><p>{e(rate_txt)}</p></div>
    {embed.block(CHART_SLUG, PATH, ctitle,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU '
                 '<span class="hint">Deaths per 100,000 workers. Eurostat groups explosions, fires and electrical faults together.</span>',
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {retrieved}", BROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>{e(peak_head)}</h2>
      <p>{e(trend_txt)}</p>
    </div>
    <div>
      <h2>{e(c_head)}</h2>
      <p>{e(c_txt)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The blasts behind the numbers</h2>
    <div class="prose"><p>{e(list_txt)}</p></div>
    <div class="table-wrap">
    <table class="text-5 incidents">
      <thead><tr><th scope="col">Reported</th><th scope="col">Site</th><th scope="col">Killed</th><th scope="col">Injured</th><th scope="col">Report</th></tr></thead>
      <tbody>
{irows}
      </tbody>
    </table>
    </div>
    <p class="note">We have not found an official public list of industrial explosions in Bulgaria, so
    this table is built from news reports and may be incomplete. Casualty figures are those first given
    by officials; n/a means the report gave no figure. If you know of an official register, please
    <a href="/contact/">tell us</a>.</p>
  </section>


  <section class="block">
    <div class="prose">
      <h2>After Barič, the question of sabotage</h2>
      <p>As of December 14, Serbian officials had not established the cause of the Barič explosions
      and had not ruled out sabotage. In Bulgaria the blast reopened a
      debate about how exposed the country's own arms plants are. On <a href="{NOVA_EXPERTS}">Nova TV's "Hello, Bulgaria"</a> on
      December 14, munitions expert Nayden Iliev said he put the chance of sabotage at 80%, which he
      described as his personal assessment. Military security expert Col. Ivan Milanov declined to back
      any hypothesis before investigators had inspected the site, and analyst Ruslan Trad said it was for
      the Serbian authorities to determine the cause. All three urged Bulgarian institutions to review
      security at defense plants.</p>
      <h2 class="sub">Bulgaria's own unexplained blasts</h2>
      <p>In 2024 Bulgarian prosecutors charged six Russian nationals with terrorism over four explosions
      at ammunition depots between 2011 and 2020: at an EMCO warehouse near Lovnidol in 2011, two near
      Iganovo in 2015 and one at an Arsenal site near Maglizh in 2020. No one was hurt in them. The Sofia
      Appellate Court found the evidence against each suspect limited and based on indirect sources, and
      there has been no conviction.</p>
      <p>In 2026 two fires at EMCO depots in the Gabrovo region, near Belitsa on August 10 and near Gorni
      Varpishta on September 11, set off explosions without casualties. Prosecutors opened proceedings
      over the Belitsa fire on suspicion of arson, and EMCO said human error had been ruled out. By
      mid-September there was no official finding on the cause of either fire,
      <a href="{N_EMCO_SEP}">Novinite reported</a>.</p>
      <p>Because none of these blasts killed anyone, they do not appear in the Eurostat figures above,
      which count deaths at work. The statistics also do not record whether an accident was deliberate.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">All fatal accidents at work</th><th scope="col">From explosions, fires, electrical faults</th><th scope="col">Of which in manufacturing</th><th scope="col">Rate per 100,000, Bulgaria</th><th scope="col">Rate per 100,000, EU</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">b = Eurostat marks a break in the series in 2020, so years before and after it are
    not fully comparable.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the figures count</h2>
      <p>Eurostat's figures come from the European Statistics on Accidents at Work. For Bulgaria they
      are based on accidents reported to the National Social Security Institute. A fatal accident is one
      that leads to the victim's death within a year. Eurostat records the event that went wrong just
      before each accident, and one of its groups covers explosions, fires and electrical faults
      together, so blasts cannot be counted on their own.</p>
    </div>
    <div>
      <h2>What they leave out</h2>
      <p>Only workers are counted. People who are hurt outside a plant, such as its neighbors, are not.
      The rates compare deaths with the number of people in work, so they
      allow a fair comparison between a small country and the EU as a whole.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'Accidents at work by deviation')}</a>, Eurostat, code {e(meta['dataset'])}. Fatal accidents, all ages, both sexes; deviation group DEV_1 ({e(meta['deviation_labels'].get('DEV_1', ''))}).</dd>
      <dt>Updated by Eurostat</dt><dd>{_date(meta['eurostat_updated'][:10]) if meta.get('eurostat_updated') else 'n/a'}</dd>
      <dt>Retrieved</dt><dd>{retrieved}, <a href="{e(meta['query_url'])}">API query</a></dd>
      <dt>News reports</dt><dd>Incident table: {e(", ".join(outlets))}, linked in each row. Barič: BTA, December 14, 2026; injured count from SBS News, December 14, 2026. Expert views: Nova TV, "Hello, Bulgaria", December 14, 2026. Prosecutions and the 2026 EMCO fires: Novinite, September 12, 2026.</dd>
    </dl>
    <p>Totals, shares and the ratio between rates are our calculations from Eurostat's figures.</p>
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
    words = len(_re.sub(r"<svg.*?</svg>|<table.*?</table>|<[^>]+>", " ", body, flags=_re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, BTA, BNT, BNR, Novinite and other news reports", "photo": photo_entry(PHOTO_DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": CHART_SLUG,
                          "chart_title": ctitle}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
