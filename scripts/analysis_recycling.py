"""Analysis article: municipal waste recycling in Bulgaria, 2020 to 2024 (December 23, 2026).

Every figure about waste comes from data/analysis/recycling-2024/ (freeze_recycling_article.py):
Eurostat cei_wm011 and env_wasmun, and table 6.2 of the NSI yearbook "Environment 2024".
Bulgaria's 2019 figures are Eurostat imputations that repeat 2017, and its landfill figure for
2020 is imputed too, so the article does not draw conclusions from either.
"""
from __future__ import annotations

import csv
import html
import json
import re
from datetime import date

from common import ROOT
from chart import line_chart
import embed
import ranks
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "recycling-2024"
RATE_SLUG = "analysis-recycling-rate-2010-2024"
DEST_SLUG = "analysis-waste-destinations-eu-2024"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-23"
DIR = ROOT / "data" / "analysis" / "recycling-2024"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
EU = "EU27_2020"

# Reports cited in the text.
EEA = ("https://www.eea.europa.eu/en/topics/in-depth/waste-and-recycling/municipal-and-packaging-waste-management-"
       "country-profiles-2025/bg-municipal-waste-factsheet.pdf/@@download/file")
NOVINITE = "https://www.novinite.com/view_news.php?id=239494"
MOEW = ("https://www.moew.government.bg/en/targets-under-the-eu-directive-on-municipal-waste-that-have-gone-unmet-for-"
        "years-have-brought-bulgaria-to-the-final-stage-of-the-pre-litigation-phase/")
RULES = "https://eur-lex.europa.eu/eli/dec_impl/2019/1004/oj/eng"
METADATA = "https://ec.europa.eu/eurostat/cache/metadata/en/env_wasmun_esms.htm"

# Pesho picks one of three; the code checks the claims of all of them against the data.
TITLES = [
    "Bulgaria recycled 35% of its trash in 2020 and 22% in 2024, while the EU average barely moved",
    "Bulgaria recycles 21.8% of its trash, and nearly a third has no recorded destination",
    "The EU's 50% recycling target was due in 2020, and Bulgaria has moved further away from it",
]
TITLE = TITLES[0]
DEK = "No other EU country with data has seen its recycling rate fall as much since 2020."
TOPIC = "Waste and recycling"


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
    Y, P = meta["year"], meta["peak"]
    rate = {(r["geo"], r["period"]): r for r in _read("waste.csv") if r["series"] == "municipal_recycling" and r["value"]}

    def rt(g, y):
        return float(rate[(g, y)]["value"])

    t = {(r["time"], r["wst_oper"]): int(r["thousand_tonnes"]) for r in _read("bulgaria_treatment.csv")}
    c = {(r["geo"], r["wst_oper"]): int(r["thousand_tonnes"]) for r in _read("destinations_2024.csv")}
    nsi = {r["year"]: {k: int(v) for k, v in r.items() if k != "year"} for r in _read("nsi_municipal_waste.csv")}

    def m(kt: float) -> str:
        """Thousand tonnes as text."""
        return f"{kt / 1000:.2f} million" if kt >= 1000 else f"{kt * 1000:,.0f}"

    years = [str(y) for y in range(2010, int(Y) + 1)]
    bg, bgp, eu, eup = rt("BG", Y), rt("BG", P), rt(EU, Y), rt(EU, P)
    b23 = rt("BG", "2023")
    change = sorted((rt(g, Y) - rt(g, P), g) for g in EU_MEMBERS if (g, Y) in rate and (g, P) in rate)
    rk, rkp = (ranks.order({g: rt(g, y) for g in EU_MEMBERS if (g, y) in rate}) for y in (Y, P))
    gen, genp, rcy, rcyp = t[(Y, "GEN")], t[(P, "GEN")], t[(Y, "RCY")], t[(P, "RCY")]
    mat, matp, comp, compp = t[(Y, "RCY_M")], t[(P, "RCY_M")], t[(Y, "RCY_C_D")], t[(P, "RCY_C_D")]
    same = 100 * rcy / genp          # the rate if only the recycled amount had changed

    OPS = ("RCY", "DSP_L_OTH", "DSP_I_RCV_E")
    dest = {g: 100 * sum(c[(g, o)] for o in OPS) / c[(g, "GEN")] for g in [*EU_MEMBERS, EU] if (g, "GEN") in c}
    drank = ranks.order({g: v for g, v in dest.items() if g != EU})
    known = sum(t[(Y, o)] for o in OPS)
    lost = gen - known - t.get((Y, "PRP_REU"), 0)
    lost_pct = 100 * lost / gen
    n0, n1 = nsi[P], nsi[Y]
    via0, via1 = rcyp - n0["recycling_direct"], rcy - n1["recycling_direct"]

    # The headlines, dek, subheadings and some phrases are typed, so check what they claim.
    ok = (round(bgp) == 35 and round(bg) == 22 and f"{bg:.1f}" == "21.8" and abs(eu - eup) < 1.5
          and 30 <= lost_pct < 33.3 and bg < bgp < 50
          and change[0][1] == "BG" and change[0][0] < change[1][0] - 3
          and drank[0][0] == "BG" and drank[1][1] - drank[0][1] > 10
          and bgp == max(rt("BG", y) for y in map(str, range(2004, int(Y) + 1)))
          and min(rt("BG", y) for y in years) == b23
          and abs(comp - compp) < 5 and rcy < rcyp and gen > genp
          and n1["recycling_direct"] > n0["recycling_direct"] and 0.45 < via1 / via0 < 0.55
          and 0.66 < n1["preliminary_treatment"] / n1["generated"] < 0.71
          and "b" not in "".join(rate[("BG", str(y))]["status"] for y in range(int(P), int(Y) + 1)))
    if not ok:
        raise ValueError("analysis_recycling: the typed headlines no longer match the data.")

    hook = (f"In {Y}, {bg:.1f}% of Bulgaria's municipal waste was recycled or composted, according to Eurostat. Four "
            f"years earlier the share was {bgp:.1f}%, the highest in a series that starts in 2004. The EU average went "
            f"from {eup:.1f}% to {eu:.1f}% over the same period.")
    lead = (f"The rate was {ranks.phrase(rk, 'lowest')}. The low point came in 2023, at {b23:.1f}%, so {Y} brought a "
            f"partial recovery. These are the latest annual figures, updated by Eurostat in October 2026.")

    second = change[1]
    tons_p = (f"Bulgaria's rate dropped by {-change[0][0]:.1f} percentage points between {P} and {Y}. The next largest "
              f"fall was in {COUNTRY[second[1]]}, at {-second[0]:.1f} points, and part of that may come from a change in "
              f"how the country counts. In most of the EU the rate went up.")
    amt_p = (f"Measured by weight, recycling fell from {m(rcyp)} metric tons to {m(rcy)}, or by "
             f"{100 * (1 - rcy / rcyp):.0f}%. The amount of trash grew by {100 * (gen / genp - 1):.0f}% at the same time, to "
             f"{m(gen)} tons, which pushed the rate down further. Had the amount stayed as it was in {P}, the rate would "
             f"still have dropped to {same:.1f}%.")
    mat_p = (f"All of the decline is in materials such as paper, plastic, glass and metal. Their recycled weight went from "
             f"{m(matp)} tons to {m(mat)}. Composting was very low in both years, at {m(compp)} and {m(comp)} tons.")

    dest_p = (f"Eurostat also publishes where the waste ends up. In {Y}, recycling, landfill and incineration together "
              f"accounted for {m(known)} tons of the {m(gen)} generated in Bulgaria. The remaining {m(lost)} tons, or "
              f"{lost_pct:.0f}%, do not appear under any final treatment. The reported destinations cover "
              f"{dest['BG']:.0f}% of the waste in Bulgaria, compared with {dest[EU]:.0f}% in the EU as a whole.")
    why_p = (f'A gap of this kind does not show that the waste was dumped illegally. Eurostat <a href="{METADATA}">lists '
             f'several ordinary reasons</a> why the totals can differ, including moisture lost during treatment, temporary '
             f'storage, and trade in waste. It is still unusually large in Bulgaria. If some of the missing waste was in '
             f'fact recycled, the true rate would be higher than the published one, and the data give no way to check.')

    nsi_p = (f"Bulgaria's National Statistical Institute tracks the first stop of the waste, and its figures look "
             f"different. The amount sent straight to recycling rose from {m(n0['recycling_direct'])} tons in {P} to "
             f"{m(n1['recycling_direct'])} in {Y}, while the amount taken directly to landfill fell. Most trash, "
             f"{100 * n1['preliminary_treatment'] / n1['generated']:.0f}% of it in {Y}, goes first to preliminary treatment, "
             f"for example at plants that sort mixed waste.")
    via_p = (f"If the two sets of figures are comparable, the drop comes from that second route. Subtracting the waste sent "
             f"straight to recycling from Eurostat's total leaves about {m(round(via0, -1))} tons in {P} and "
             f"{m(round(via1, -1))} in {Y}. The treatment plants may be recovering about half as much for recycling as before. "
             f"It is also possible that less of what they recover is being counted.")
    rules_p = (f'The second explanation is possible because the EU changed the rules. For the years from 2020 on, '
               f'<a href="{RULES}">recycled waste is as a rule measured</a> at the point where it enters the recycling '
               f'process, so material that is sorted out and then thrown away should not count. The European Environment '
               f'Agency <a href="{EEA}">wrote in March 2025</a> that it was unclear whether Bulgaria had started to apply '
               f'them. It also called the figures for 2021 inconsistent.')
    flag_p = ("Eurostat marks a change of method with a special flag, and there is none on Bulgaria's figures for 2020 to "
              "2024. We found no official explanation of how much of the fall is real and how much comes from "
              "counting.")

    law_p = (f'EU countries had to prepare at least 50% of household paper, metal, plastic and glass for reuse or recycling by '
             f'2020. In July 2026 the European Commission sent Bulgaria a reasoned opinion for missing that target, '
             f'<a href="{NOVINITE}">Novinite reported</a>. This is the last step before a case can go to the '
             f'EU Court of Justice.')
    moew_p = (f'The Ministry of Environment and Water <a href="{MOEW}">accepted the criticism</a> and said that reported '
              f'recycling rates had declined since 2020. It pointed to treatment and recycling plants that were not built on '
              f'the needed scale and to weak separate collection. It also said that charging people for the amount they '
              f'throw away had been postponed repeatedly. According to the ministry, €172.5 million in EU program funding has '
              f'been allocated to municipalities for separate collection and composting of biodegradable waste.')

    # Chart 1: the rate, Bulgaria and the EU.
    t1 = f"Share of municipal waste recycled, Bulgaria and the EU, {years[0]} to {Y}"
    s = [{"name": n, "key": k, "points": [{"period": y, "value": rt(g, y), "status": ""} for y in years]}
         for n, k, g in (("Bulgaria", "bg", "BG"), ("EU", "ea", EU))]
    o = dict(tick_fmt=lambda v: f"{v:g}%", value_fmt=lambda v: f"{v:.1f}%", hover_label=lambda p: p)
    c1 = (line_chart(s, t1, 720, 340, "wide", x_label=lambda p: p if int(p) % 2 == 0 else "", **o)
          + line_chart(s, t1, 360, 280, "narrow", x_label=lambda p: p if int(p) % 5 == 0 else "", **o))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU '
          '<span class="hint">Recycled or composted, % of municipal waste. Bulgaria\'s 2019 figure is filled in by '
          'Eurostat.</span>')

    # Chart 2: how much of the waste has a reported destination.
    t2 = f"Share of municipal waste reported as recycled, landfilled or incinerated, EU countries, {Y}"
    c2 = f'<ol class="ranking">\n{ranks.bars(drank, lambda x: f"{x:.0f}%")}\n</ol>'
    l2 = f'<span class="hint">EU: {dest[EU]:.0f}%.{e(ranks.missing(drank, Y))}</span>'

    def cell(y, op):
        return f"{t[(y, op)]:,}" if (y, op) in t else "n/a"
    show = [y for y in years if y >= P]
    rows = "\n".join(
        f'<tr><th scope="row">{y}</th><td>{cell(y, "GEN")}</td><td>{cell(y, "RCY")}</td>'
        f'<td>{cell(y, "DSP_L_OTH")}{"*" if y == P else ""}</td><td>{cell(y, "DSP_I_RCV_E")}</td><td>{rt("BG", y):.1f}%</td></tr>'
        for y in show)

    w = meta["waste"]["series"]["municipal_recycling"]
    tr = meta["treatment"]
    got = _date(meta["retrieved"])
    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{bg:.1f}%</span>
      <span class="num-label">Share of Bulgaria's municipal waste recycled or composted in {Y}. In {P}: {bgp:.1f}%</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The largest fall in the EU since {P}</h2>
    <div class="prose"><p>{e(tons_p)}</p><p>{e(amt_p)}</p><p>{e(mat_p)}</p></div>
    {embed.block(RATE_SLUG, PATH, t1, l1, c1, f"Eurostat, dataset {w['dataset']}, retrieved {got}", BROWSER.format(w['dataset']))}
  </section>

  <section class="block">
    <h2>About a million tons with no final destination on record</h2>
    <div class="prose"><p>{e(dest_p)}</p><p>{why_p}</p></div>
    {embed.block(DEST_SLUG, PATH, t2, l2, c2, f"Eurostat, dataset {tr['dataset']}, our calculation, retrieved {got}", BROWSER.format(tr['dataset']))}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Less recycling, or stricter counting?</h2>
      <p>{e(nsi_p)}</p>
      <p>{e(via_p)}</p>
      <p>{rules_p}</p>
      <p>{e(flag_p)}</p>
      <h2 class="sub">A warning from Brussels</h2>
      <p>{law_p}</p>
      <p>{moew_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Bulgaria's municipal waste since {P}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Generated</th><th scope="col">Recycled or composted</th><th scope="col">Landfilled</th><th scope="col">Incinerated</th><th scope="col">Recycling rate</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">Thousand metric tons. * Filled in by Eurostat, not reported by Bulgaria. For the latest figures, see our <a href="/waste-and-recycling/">waste and recycling page</a>.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the EU target measures</h2>
      <p>The 50% target covers selected household materials, and countries could choose between several ways to
      calculate it. The recycling rate in this article covers all municipal waste, including food and garden waste, so
      the two percentages are not directly comparable.</p>
    </div>
    <div>
      <h2>Years to read with care</h2>
      <p>Bulgaria's figures for 2019 were filled in by Eurostat and repeat those for 2017. In {P} the
      landfill figure is filled in as well, and the parts add up to more than the total. For these reasons we
      show the unrecorded share for {Y} only.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, <a href="{BROWSER.format(w['dataset'])}">{e(w['dataset_label'])}</a> ({e(w['dataset'])}) and
      <a href="{BROWSER.format(tr['dataset'])}">{e(tr['label'])}</a> ({e(tr['dataset'])}), both updated {_date(tr['eurostat_updated'])}.
      National Statistical Institute, <a href="{e(meta['nsi']['url'])}">{e(meta['nsi']['label'])}</a> (PDF). Its figures for treated
      waste leave out the municipality of Kyustendil.</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
      <dt>Reports and news</dt><dd>European Environment Agency, municipal waste profile of Bulgaria, March 2025. Commission
      Implementing Decision (EU) 2019/1004. Ministry of Environment and Water, July 10, 2026. Novinite, July 8, 2026.</dd>
    </dl>
    <p>Changes, the unrecorded share and the comparison between Eurostat and NSI are our calculations.</p>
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
             "sources": "Eurostat, NSI, the European Environment Agency, the Ministry of Environment and Water and Novinite",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": RATE_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
