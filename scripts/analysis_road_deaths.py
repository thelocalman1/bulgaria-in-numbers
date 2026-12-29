"""Analysis article: road deaths in Bulgaria, January to November 2026 (December 22, 2026).

Every figure comes from data/analysis/road-deaths-2026/, frozen copies of data/road/
(freeze_dec21_22_articles.py): the Ministry of Interior's monthly reports and Eurostat sdg_11_40
and tran_sf_roadus. The ministry revises the current year, so for 2025 the article uses the
newer count printed in the 2026 reports. News reports cited are linked below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from common import ROOT, MONTHS
from chart import line_chart
import embed
import ranks
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import EU_MEMBERS

SLUG = "road-deaths-2026"
RUN_SLUG = "analysis-road-deaths-2025-2026"
RANK_SLUG = "analysis-road-deaths-eu-2024"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-22"
DIR = ROOT / "data" / "analysis" / "road-deaths-2026"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"

# News reports cited in the text (Novinite once).
CRASH = "https://www.novinite.com/view_news.php?id=241612"
CRASH_DEATHS = 13   # Novinite, November 14, 2026; it was 11 here until the correction of December 29, 2026
SPEED_RULES = "https://www.bta.bg/en/news/bulgaria/962274-new-traffic-rules-come-into-force-on-september-7"
NOVINITE = "https://m.novinite.com/view_news.php?id=237666"
CAUSES = ("https://bnrnews.bg/en/post/513123/over-3000-serious-road-accidents-claim-219-lives-in-bulgaria-"
          "in-first-half-2026")

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "457 killed by the end of November: Bulgaria's roads have already matched the whole of 2025",
    "Bulgaria's road deaths were falling for years, and in 2026 they are up 12%",
    "Average speed cameras came to Bulgaria's roads in 2025, but deaths rose in 2026",
]
TITLE = TITLES[1]
DEK = "Nearly all of the increase is among passengers and pedestrians."
TOPIC = "Road safety"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d:%B} {d.day}, {d.year}"


def _read(file: str) -> list[dict]:
    with (DIR / file).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    e = html.escape
    P, Y = meta["period"], meta["eu_year"]
    n = int(P[5:])
    ytd = {r["period"]: r for r in _read("mvr_road_year_to_date.csv")}
    monthly = {r["period"]: int(r["killed"]) for r in _read("mvr_road_monthly.csv") if r["period"] <= P}
    now, last = ytd[P], ytd["2025-12"]
    k, kp, k25 = int(now["killed"]), int(now["prev_killed"]), int(last["killed"])
    pct = 100 * (k / kp - 1)

    def run25(m):
        """Killed from January to month m of 2025, as counted in the 2026 reports."""
        return int(ytd[f"2026-{m:02d}"]["prev_killed"])

    m26 = [monthly[f"2026-{m:02d}"] for m in range(1, n + 1)]
    cum26 = [sum(m26[:i + 1]) for i in range(n)]
    m25 = [run25(1)] + [run25(m) - run25(m - 1) for m in range(2, n + 1)]
    dec25, dec24 = k25 - int(ytd["2025-11"]["killed"]), int(ytd["2024-12"]["killed"]) - int(ytd["2025-11"]["prev_killed"])

    # Who was killed: this year's report against the one for the same months a year ago.
    old = ytd["2025-11"]
    who = {c: (int(now[f"killed_{c}"]), int(old[f"killed_{c}"])) for c in ("drivers", "passengers", "pedestrians")}
    other = k - sum(a for a, _b in who.values())

    # Twelve months from September 2025, when average speed control began, against the twelve before.
    after = (k25 - run25(8)) + sum(m26[:8])
    before = (int(ytd["2024-12"]["killed"]) - int(ytd["2025-08"]["prev_killed"])) + run25(8)
    s25, s26 = sum(m25[8:11]), sum(m26[8:11])

    D = {(r["geo"], r["unit"], r["period"]): float(r["value"]) for r in _read("road_deaths.csv") if r["value"]}
    ranked = ranks.order({g: D[(g, "RT", Y)] for g in EU_MEMBERS if (g, "RT", Y) in D}, high_first=True)
    bg, eu = D[("BG", "RT", Y)], D[("EU27_2020", "RT", Y)]
    b05, b24 = D[("BG", "NR", "2005")], D[("BG", "NR", Y)]
    ped = {r["age"]: float(r["value"]) for r in _read("road_deaths_bulgaria_by_person.csv")
           if r["period"] == Y and r["pers_cat"] == "PED" and r["value"]}

    # The headlines, dek and subheadings are typed, so check what they claim.
    ok = (k == 457 and k25 <= k <= k25 + 5 and round(pct) == 12 and sum(m26) == k and after > before
          and abs(who["drivers"][0] - who["drivers"][1]) <= 3
          and who["passengers"][0] > who["passengers"][1] and who["pedestrians"][0] > who["pedestrians"][1]
          and [g for g, _x in ranked[:2]] == ["RO", "BG"]
          and int(ytd["2022-12"]["killed"]) > int(ytd["2024-12"]["prev_killed"]) > int(ytd["2024-12"]["killed"]) > k25)
    if not ok:
        raise ValueError("analysis_road_deaths: the typed headlines no longer match the data.")

    hook = (f"From January to the end of November, {k} people were killed on Bulgaria's roads, according to the "
            f"Ministry of Interior. In the same months of 2025 there were {kp}, so the toll is up by {k - kp}, or "
            f"{pct:.0f}%. The whole of last year ended with {k25}.")
    inj_up = 100 * (int(now["injured"]) / int(now["prev_injured"]) - 1)
    acc_up = 100 * (int(now["accidents"]) / int(now["prev_accidents"]) - 1)
    if round(inj_up, 1) != round(acc_up, 1):
        raise ValueError("analysis_road_deaths: injuries and accidents no longer rose equally.")
    lead = (f"That works out at roughly four deaths every three days. Another {int(now['injured']):,} people were injured in "
            f"{int(now['accidents']):,} accidents. Both of those totals are only about {inj_up:.1f}% above last year's, "
            f"which means that the accidents "
            f"have been deadlier.")
    days = (date(2026, 12, 1) - date(2026, 1, 1)).days
    if not 1.3 < k / days < 1.4:
        raise ValueError("analysis_road_deaths: 'four deaths every three days' no longer fits.")

    trend_p = (f"Before this year the number had been going down. The ministry counted "
               f"{ytd['2022-12']['killed']} deaths in 2022, {ytd['2024-12']['prev_killed']} in 2023, "
               f"{ytd['2024-12']['killed']} in 2024 and {k25} in 2025. December is still missing from the 2026 "
               f"figure. It brought {dec25} deaths last year and {dec24} the year before, and a similar month would "
               f"take the total to about {round((k + (dec24 + dec25) / 2) / 10) * 10}.")
    worst = [m for m in range(1, n + 1) if m26[m - 1] == max(m26)]
    month_p = (f"The deadliest months so far were {' and '.join(MONTHS[m - 1] for m in worst)}, with {max(m26)} deaths "
               f"each. The {m26[10]} deaths in November include the pileups in thick fog on the Trakia motorway near Yambol on "
               f"November 10, in which {CRASH_DEATHS} people died and 86 vehicles were involved, ")
    month_p = e(month_p) + (f'<a href="{CRASH}">Novinite reported</a>. Without those crashes the 11-month toll '
                            f'would still be {k - CRASH_DEATHS - kp} higher than a year earlier.')
    who_p = (f"Drivers are the largest group among the dead, with {who['drivers'][0]}, and their number has hardly "
             f"changed from the {who['drivers'][1]} in the ministry's report a year ago. Deaths of passengers rose "
             f"from {who['passengers'][1]} to {who['passengers'][0]}, and deaths of pedestrians from "
             f"{who['pedestrians'][1]} to {who['pedestrians'][0]}.")
    ped_p = (f"Older people are the most exposed on foot. Eurostat's breakdown by age for {Y} shows that "
             f"{ped['Y_GE65']:.0f} of the {ped['TOTAL']:.0f} pedestrians killed that year were 65 or over.")
    cause_p = (f'Drivers of motor vehicles were responsible for 92% of the serious accidents in the first half of 2026, <a '
               f'href="{CAUSES}">BNR reported</a>, citing the State Agency for Road Safety. The most '
               f'common causes were failure to give way, inappropriate speed and wrong maneuvers.')
    speed_p = (f'Since September 7, 2025, drivers in Bulgaria can be fined for their average speed between two cameras, '
               f'<a href="{SPEED_RULES}">BTA reported</a>. In March 2026 the head of the National Toll '
               f'Administration said that the share of speeding drivers had fallen from about one in three to one in '
               f'ten, and that deaths had declined too, <a href="{NOVINITE}">according to Novinite</a>.')
    test_p = (f"The ministry's figures for a longer period do not show fewer deaths. In the 12 months from September 2025 to "
              f"August 2026, {after} people were killed, compared with {before} in the 12 months before. From "
              f"September to November this year the count was {s26}, against {s25} a year earlier. These are totals for "
              f"all roads in the country, and the cameras cover only some sections, so the numbers "
              f"cannot tell whether the cameras work where they are installed.")
    eu_p = (f"Eurostat's latest comparison is for {Y}, when Bulgaria had {bg:.1f} road deaths per 100,000 people. The "
            f"rate was {ranks.phrase(ranked, 'highest')}, and well above the EU average of {eu:.1f}, which is a "
            f"Eurostat estimate. Bulgaria's own record has improved a great deal over the longer term, from {b05:,.0f} "
            f"deaths in 2005 to {b24:,.0f} in {Y}. The EU total also fell by about half in that time.")
    e05, e24 = D[("EU27_2020", "NR", "2005")], D[("EU27_2020", "NR", Y)]
    if not 0.45 < e24 / e05 < 0.55:
        raise ValueError("analysis_road_deaths: 'about half' no longer fits.")

    # Chart 1: running total, 2026 against 2025.
    t1 = "People killed on Bulgaria's roads from January to November, 2025 and 2026"
    key = [f"{m:02d}" for m in range(1, n + 1)]
    s = [{"name": "2026", "key": "bg",
          "points": [{"period": key[i], "value": c, "status": ""} for i, c in enumerate(cum26)]},
         {"name": "2025", "key": "ea",
          "points": [{"period": key[i], "value": run25(i + 1), "status": ""} for i in range(n)]}]
    o = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=lambda x: f"{x:.0f}", hover_label=lambda p: f"End of {MONTHS[int(p) - 1]}")
    c1 = (line_chart(s, t1, 720, 340, "wide", x_label=lambda p: MONTHS[int(p) - 1][:3], **o)
          + line_chart(s, t1, 360, 280, "narrow", x_label=lambda p: MONTHS[int(p) - 1][:3] if int(p) % 3 == 0 else "", **o))
    l1 = ('<span class="key s-bg"></span>2026 <span class="key s-ea"></span>2025 '
          '<span class="hint">Running total at the end of each month.</span>')

    # Chart 2: EU ranking.
    t2 = f"Road deaths per 100,000 people, EU countries, {Y}"
    c2 = f'<ol class="ranking">\n{ranks.bars(ranked, lambda x: f"{x:.1f}")}\n</ol>'
    l2 = f'<span class="hint">EU average: {eu:.1f} (estimate).{e(ranks.missing(ranked, Y))}</span>'

    rows = "\n".join(
        f'<tr><th scope="row">{MONTHS[i]}</th><td>{m25[i]}</td><td>{m26[i]}</td>'
        f'<td>{run25(i + 1)}</td><td>{cum26[i]}</td></tr>' for i in range(n))

    rm = meta["sources"]["road"]
    dm, pm, mv = rm["deaths"], rm["people"], rm["mvr"]
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{k}</span>
      <span class="num-label">People killed on Bulgaria's roads, January to November 2026. Same months of 2025: {kp}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Three years of decline came to an end</h2>
    <div class="prose"><p>{e(trend_p)}</p><p>{month_p}</p></div>
    {embed.block(RUN_SLUG, PATH, t1, l1, c1, "Ministry of Interior, Road Police, monthly reports", mv['page'])}
  </section>

  <section class="block">
    <div class="prose">
      <h2>More passengers and pedestrians among the dead</h2>
      <p>{e(who_p)}</p>
      <p>{e(ped_p)}</p>
      <p>{cause_p}</p>
      <h2 class="sub">A year of average speed control</h2>
      <p>{speed_p}</p>
      <p>{e(test_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Only Romania had a higher rate in {Y}</h2>
    <div class="prose"><p>{e(eu_p)}</p></div>
    {embed.block(RANK_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset {dm['dataset']}, retrieved {_date(rm['retrieved'])}", BROWSER.format(dm['dataset']))}
  </section>

  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Killed, 2025</th><th scope="col">Killed, 2026</th><th scope="col">Running total, 2025</th><th scope="col">Running total, 2026</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">For the latest figures, see our <a href="/road-safety/">road safety page</a>, which updates when the ministry publishes a new report.</p>
  </section>

  <section class="block two">
    <div>
      <h2>Why the count can still change</h2>
      <p>The ministry says its figures for the current year are not final until the year is closed,
      because cases are added or removed as investigations go on. A year ago it counted {old['killed']} deaths for
      January to November 2025, and its newer reports put the same period at {kp}.</p>
    </div>
    <div>
      <h2>Which 2025 figures we used</h2>
      <p>Months and running totals for 2025 come from the 2026 reports, which carry the newer count. The split
      into drivers, passengers and pedestrians is only in the original 2025 report. For 2026, {other} of the
      people killed are not in any of the three groups.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>{e(mv['institution'])}, <a href="{e(mv['page'])}">road accident statistics</a>:
      <a href="{e(now['url'])}">January to November 2026</a> and
      <a href="{e(list(_read('mvr_road_monthly.csv'))[-1]['url'])}">by month</a>.
      Eurostat, <a href="{BROWSER.format(dm['dataset'])}">{e(dm['dataset_label'])}</a> ({e(dm['dataset'])}) and
      <a href="{BROWSER.format(pm['dataset'])}">{e(pm['dataset_label'])}</a> ({e(pm['dataset'])}).</dd>
      <dt>Retrieved</dt><dd>{_date(rm['retrieved'])}</dd>
      <dt>News reports</dt><dd>Trakia motorway crashes: Novinite, November 14, 2026. Average speed rules: BTA, September
      2025. Toll administration: Novinite, March 25, 2026. Causes of accidents: BNR, August 7, 2026.</dd>
    </dl>
    <p>Monthly figures for 2025, the 12-month totals and all changes are our calculations.</p>
  </section>

  <section class="block">
    <h2>Correction, December 29, 2026</h2>
    <p>This article first said that 11 people died in the crashes on the Trakia motorway on November 10. Two more of the
    injured died later, and the toll is 13. Without those crashes the 11-month toll would be 36 higher than a year earlier,
    where we had written 38. The ministry's totals and the charts were not affected.</p>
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
             "sources": "Ministry of Interior, Eurostat, BTA, BNR and Novinite",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": RUN_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
