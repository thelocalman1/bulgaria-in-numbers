"""Analysis article: Bulgaria's inflation in November 2026 against the euro area.

Every figure comes from data/analysis/inflation-november-2026/ (Eurostat prc_hicp_minr, fetched
once by fetch_inflation_article.py) and, for the national CPI, data/inflation/. The article is
dated: it reads the data for PERIOD only, so its text does not change when Eurostat adds a month.
The news reports cited are linked in the constants below, one outlet per claim.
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
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "inflation-november-2026-euro-area"
RANK_SLUG = "analysis-inflation-nov-2026-euro-area-ranking"
TREND_SLUG = "analysis-inflation-nov-2026-bg-vs-ea"
SERV_SLUG = "analysis-inflation-nov-2026-services"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-17"
DIR = ROOT / "data" / "analysis" / "inflation-november-2026"
CPI_CSV = ROOT / "data" / "inflation" / "nsi_cpi_annual_rate.csv"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"
NSI_PAGE = "https://www.nsi.bg/en/statistical-data/117"
# Euro area members in 2026 (Bulgaria joined on January 1, 2026).
EA_MEMBERS = [g for g in EU_MEMBERS if g not in ("CZ", "DK", "HU", "PL", "RO", "SE")]

# News reports cited in the text, one outlet per claim (Novinite once).
EURONEWS_DIESEL = ("https://www.euronews.com/business/2026/10/01/"
                   "no-relief-at-the-pump-eu-diesel-hits-new-record-of-224-a-litre")
NOVINITE_NSI = "https://www.novinite.com/articles/242085"
SOFIA_GLOBE_NSI = "https://sofiaglobe.com/2026/12/15/bulgaria-annual-inflation-drops-to-5-9-in-november/"

# Pesho picks one of three; the code checks the chosen one against the data.
TITLES = [
    "Bulgaria's inflation in November: 6.0%, the joint highest in the euro area",
    "Bulgaria's 6.0% inflation: the euro area's fuel shock plus a services bill of its own",
    "Services at 8.9%: what keeps Bulgaria's inflation above the euro area's 3.7%",
]
TITLE = TITLES[2]
DEK = "Eurostat's final figures for November show where Bulgaria's prices part ways with the euro area."
TOPIC = "Prices"

# Groups shown in the category table, in the order of the ECOICOP 2 classification.
GROUPS = [f"CP{n:02d}" for n in range(1, 14)]
SHORT = {"CP01": "Food and soft drinks", "CP02": "Alcohol and tobacco", "CP03": "Clothing and footwear",
         "CP04": "Housing, water, electricity, gas and other fuels", "CP05": "Furnishings and household goods",
         "CP06": "Health", "CP07": "Transport", "CP08": "Information and communication",
         "CP09": "Recreation, sport and culture", "CP10": "Education", "CP11": "Restaurants and hotels",
         "CP12": "Insurance and financial services", "CP13": "Personal care and other"}


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _read(name: str) -> dict:
    """{(geo, coicop): {period: value}}"""
    out: dict = defaultdict(dict)
    with (DIR / name).open(newline="") as f:
        for r in csv.DictReader(f):
            out[(r["geo"], r["coicop"])][r["period"]] = float(r["value"])
    return out


def _pct(v: float) -> str:
    return f"{v:.1f}%"


def _eur(v: float) -> str:
    return f"{v:.0f}" if abs(v - round(v)) < 0.005 else f"{v:.2f}"


def _names(geos: list[str]) -> str:
    n = [COUNTRY[g] for g in geos]
    return ", ".join(n[:-1]) + " and " + n[-1] if len(n) > 1 else n[0]


def _national_cpi(period: str) -> float | None:
    if not CPI_CSV.exists():
        return None
    with CPI_CSV.open(newline="") as f:
        return next((float(r["value"]) for r in csv.DictReader(f) if r["period"] == period), None)


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    P = meta["period"]
    e = html.escape
    by_c, by_g = _read("hicp_by_country.csv"), _read("hicp_by_group.csv")

    def g(geo: str, code: str, p: str = P) -> float | None:
        return by_g.get((geo, code), {}).get(p)

    bg, ea = by_c[("BG", "TOTAL")][P], by_c[("EA", "TOTAL")][P]
    eu = by_c.get(("EU27_2020", "TOTAL"), {}).get(P)
    month = month_name(P)

    # The headline is typed, so check its figures against the data.
    want = {0: [_pct(bg)], 1: [_pct(bg)], 2: [_pct(g("BG", "SERV")), _pct(ea)]}[TITLES.index(TITLE)]
    if any(w not in TITLE for w in want):
        raise ValueError(f"analysis_inflation_nov: headline does not match the data ({want})")

    # Euro area ranking for the month, highest first.
    now = {geo: v[P] for (geo, _c), v in by_c.items() if P in v}
    ea_rank = [(c, v) for c, v in ranks.order(now, high_first=True) if c in EA_MEMBERS]
    eu_rank = ranks.order(now, high_first=True)
    tied = [c for c, v in ea_rank if v == bg and c != "BG"]
    above = [c for c, v in ea_rank if v > bg]
    n_ea = len(ea_rank)
    lowest = ea_rank[-1]
    if not above:
        rank_txt = (f"the highest of the {n_ea} euro area countries"
                    + (f", shared with {_names(tied)}" if tied else ""))
    else:
        rank_txt = (f"number {len(above) + 1} of the {n_ea} euro area countries, after {_names(above)}"
                    + (f" and level with {_names(tied)}" if tied else ""))
    eu_top = [c for c, v in eu_rank if v > bg and c not in EA_MEMBERS]
    eu_txt = ""
    if eu_top:
        eu_txt = (f"Across the whole EU, only {_names(eu_top)}, outside the euro area, had a higher rate, "
                  f"at {_pct(now[eu_top[0]])}" + (f"." if len(eu_top) == 1 else " and above."))

    # How long Bulgaria has been above the euro area, and the widest gap of the year.
    months = sorted(p for p in by_c[("BG", "TOTAL")] if p in by_c[("EA", "TOTAL")])
    streak = []
    for p in reversed(months):
        if by_c[("BG", "TOTAL")][p] > by_c[("EA", "TOTAL")][p]:
            streak.append(p)
        else:
            break
    since = streak[-1] if streak else P
    gaps = {p: by_c[("BG", "TOTAL")][p] - by_c[("EA", "TOTAL")][p] for p in months if p[:4] == P[:4]}
    widest = max(gaps, key=lambda p: (gaps[p], p))
    jan = f"{P[:4]}-01"

    hook = (f"Eurostat published its final inflation figures for {month} on {_date(PUBLISHED)}. Prices "
            f"in Bulgaria were {_pct(bg)} higher than a year earlier, measured by the harmonized index "
            f"of consumer prices (HICP) that all EU countries use. In the euro area as a whole the rate "
            f"was {_pct(ea)}" + (f", and in the EU {_pct(eu)}." if eu is not None else "."))
    lead = (f"In everyday terms, a shopping trip that cost €100 in {month_name(f'{int(P[:4]) - 1}{P[4:]}')} "
            f"cost about €{_eur(100 + bg)} in {month}. The same trip in the average euro area "
            f"country went up to about €{_eur(100 + ea)}.")
    rank_p = (f"Bulgaria's rate was {rank_txt}. {lowest and COUNTRY[lowest[0]]} had the lowest, at "
              f"{_pct(lowest[1])}. {eu_txt}")
    since_txt = (f"in every month since {month_name(since)}, where the comparison here begins" if since == months[0]
                 else f"every month since {month_name(since)}")
    gap_p = (f"Bulgaria has been above the euro area average {since_txt}. "
             f"In {month_name(jan)}, its first month with the euro, the rate was "
             f"{_pct(by_c[('BG', 'TOTAL')][jan])} against {_pct(by_c[('EA', 'TOTAL')][jan])}. "
             f"The gap was widest in {month_name(widest)}, at {gaps[widest]:.1f} percentage points, "
             f"and stood at {bg - ea:.1f} points in {month}.")

    # Fuel: a shock shared with the euro area.
    nrg_bg, nrg_ea = g("BG", "NRG"), g("EA", "NRG")
    dsl_bg, dsl_ea = g("BG", "CP07221"), g("EA", "CP07221")
    pet_bg, pet_ea = g("BG", "CP07222"), g("EA", "CP07222")
    el_bg, el_ea = g("BG", "CP0451"), g("EA", "CP0451")
    fuel_p = (f"Fuel prices rose steeply across Europe this year. Diesel "
              f"cost {_pct(dsl_bg)} more in Bulgaria than a year earlier and petrol {_pct(pet_bg)} more. "
              f"In the euro area the increases were {_pct(dsl_ea)} and {_pct(pet_ea)}. Energy as a whole, "
              f"which also covers electricity, gas and heating, was up {_pct(nrg_bg)} in Bulgaria and "
              f"{_pct(nrg_ea)} in the euro area.")
    fuel_news = (f'The average price of diesel in the EU reached a record €2.24 a liter at the start of '
                 f'October, up from €1.59 in February, before the war with Iran, '
                 f'<a href="{EURONEWS_DIESEL}">Euronews reported</a>, citing European Commission data.')
    elec_p = (f"Household electricity, whose price is regulated in Bulgaria, rose {_pct(el_bg)}, against "
              f"{_pct(el_ea)} in the euro area." if el_bg is not None and el_ea is not None else "")

    # Services: where Bulgaria differs.
    sv_bg, sv_ea, gd_bg, gd_ea = g("BG", "SERV"), g("EA", "SERV"), g("BG", "GD"), g("EA", "GD")
    rs_bg, rs_ea = g("BG", "CP111"), g("EA", "CP111")
    ac_bg, ac_ea = g("BG", "CP112"), g("EA", "CP112")
    rc_bg, rc_ea = g("BG", "CP094"), g("EA", "CP094")
    op_bg, op_ea = g("BG", "CP062"), g("EA", "CP062")
    serv_p = (f"The split between goods and services shows where the gap comes from. Goods, from food "
              f"to fuel to clothes, cost {_pct(gd_bg)} more than a year earlier in Bulgaria and "
              f"{_pct(gd_ea)} more in the euro area. Services, which cover everything people pay "
              f"others to do for them, were up {_pct(sv_bg)} in Bulgaria and {_pct(sv_ea)} in the "
              f"euro area.")
    serv2_p = (f"Eating out cost {_pct(rs_bg)} more in Bulgaria, compared with {_pct(rs_ea)} in the euro "
               f"area, and hotels and other places to stay {_pct(ac_bg)} more, against {_pct(ac_ea)}. "
               f"Prices of recreational and sports services, such as gyms and amusement parks, were up "
               f"{_pct(rc_bg)}, against {_pct(rc_ea)}, and visits to doctors and dentists outside "
               f"hospital {_pct(op_bg)}, against {_pct(op_ea)}.")
    serv3_p = (f"Energy prices in Bulgaria rose {nrg_bg - nrg_ea:.1f} percentage points faster than in the "
               f"euro area, and services {sv_bg - sv_ea:.1f} points faster. Service prices depend largely "
               f"on local wages and rents, and Bulgaria's average wage has been growing quickly, as our "
               f'<a href="/wages/">wages page</a> shows.')
    sv_months = [p for p in months if g("BG", "SERV", p) is not None and g("EA", "SERV", p) is not None]
    sv_first = sv_months[0]
    # How the services gap moved: the biggest one-month jump in Bulgaria's services rate, and
    # how close Bulgaria was to the euro area in the months before it.
    sb = [g("BG", "SERV", p) for p in sv_months]
    jumps = {sv_months[i]: sb[i] - sb[i - 1] for i in range(1, len(sv_months))}
    jm = max(jumps, key=jumps.get)
    before = sv_months[sv_months.index(jm) - 1]
    after = sv_months[sv_months.index(jm):]
    min_gap_after = min(g("BG", "SERV", p) - g("EA", "SERV", p) for p in after)
    serv4_p = (f"Bulgaria's service inflation has swung much more than the euro area's. It was "
               f"{_pct(g('BG', 'SERV', sv_first))} in {month_name(sv_first)}, then ran close to the euro "
               f"area rate for most of the following year, at {_pct(sb[sv_months.index(before)])} in "
               f"{month_name(before)} against {_pct(g('EA', 'SERV', before))}. In {month_name(jm)} it jumped to "
               f"{_pct(g('BG', 'SERV', jm))}"
               + (f", and it has stayed at least {min_gap_after:.1f} points above the euro area since."
                  if min_gap_after >= 1 else "."))
    # National CPI next to HICP.
    cpi = _national_cpi(P)
    cpi_p = ""
    if cpi is not None:
        cpi_p = (f"Bulgaria's National Statistical Institute (NSI) also publishes its own consumer price "
                 f"index (CPI). On December 15 it put annual inflation for {month} at {_pct(cpi)}, "
                 f'<a href="{NOVINITE_NSI}">Novinite reported</a>, with services up 7.5% and food 2.2%, '
                 f'<a href="{SOFIA_GLOBE_NSI}">according to The Sofia Globe</a>. The two measures '
                 f"weigh spending differently. HICP also counts what foreign visitors spend in Bulgaria, "
                 f"so restaurants and hotels count for more in it, while the CPI follows the spending of "
                 f"Bulgarian households only. HICP is used here because it is the measure that can be "
                 f"compared across the EU.")

    # Chart 1: euro area ranking.
    rtitle = f"Annual inflation (HICP), euro area countries, {month}"
    rbars = f'<ol class="ranking">\n{ranks.bars(ea_rank, _pct)}\n</ol>'
    rlegend = (f'<span class="hint">Highest rate first. Euro area: {_pct(ea)}. Annual rate of change, %.</span>')

    def pts(geo, code):
        return [{"period": p, "value": v, "status": ""} for p, v in sorted(by_g[(geo, code)].items())]

    def xl(p):
        return month_short(p) if p[5:] in ("01", "07") else None

    def xl_n(p):
        return p[:4] if p.endswith("-01") else None

    # Chart 2: all items, Bulgaria and euro area.
    ttitle = f"Annual inflation (HICP), Bulgaria and euro area, {month_name(months[0])} to {month}"
    ts = [{"name": "Bulgaria", "key": "bg", "points": pts("BG", "TOTAL")},
          {"name": "Euro area", "key": "ea", "points": pts("EA", "TOTAL")}]
    trend = (line_chart(ts, ttitle, 720, 340, "wide", x_label=xl, gap=("bg", "ea"))
             + line_chart(ts, ttitle, 360, 280, "narrow", x_label=xl_n, gap=("bg", "ea")))
    keys = '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area ' + viz.GAP_KEYS
    tlegend = keys + '<span class="hint">All items, annual rate of change, %.</span>'

    # Chart 3: services, Bulgaria and euro area.
    stitle = f"Annual inflation in services (HICP), Bulgaria and euro area, {month_name(months[0])} to {month}"
    ss = [{"name": "Bulgaria", "key": "bg", "points": pts("BG", "SERV")},
          {"name": "Euro area", "key": "ea", "points": pts("EA", "SERV")}]
    schart = (line_chart(ss, stitle, 720, 340, "wide", x_label=xl, gap=("bg", "ea"))
              + line_chart(ss, stitle, 360, 280, "narrow", x_label=xl_n, gap=("bg", "ea")))
    slegend = keys + '<span class="hint">Services, annual rate of change, %.</span>'

    rows = "\n".join(
        f'<tr><th scope="row">{e(SHORT[c])}</th><td>{_pct(g("BG", c))}</td><td>{_pct(g("EA", c))}</td>'
        f'<td>{g("BG", c) - g("EA", c):+.1f}</td></tr>'
        for c in GROUPS if g("BG", c) is not None and g("EA", c) is not None)

    retrieved = _date(meta["retrieved"])
    updated = _date(meta["countries"]["updated"][:10]) if meta["countries"].get("updated") else retrieved
    src = f"Eurostat, dataset {meta['dataset']}, retrieved {retrieved}"
    head1 = ("Joint first in the euro area" if not above and tied else
             "First in the euro area" if not above else "Where Bulgaria stands in the euro area")

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{_pct(bg)}</span>
      <span class="num-label">Annual inflation (HICP) in Bulgaria, {month}. Euro area: {_pct(ea)}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>{e(head1)}</h2>
    <div class="prose"><p>{e(rank_p)}</p></div>
    {embed.block(RANK_SLUG, PATH, rtitle, rlegend, rbars, src, BROWSER)}
    <div class="prose"><p>{e(gap_p)}</p></div>
    {embed.block(TREND_SLUG, PATH, ttitle, tlegend, trend, src, BROWSER)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Fuel pushed prices up across Europe</h2>
      <p>{e(fuel_p)}</p>
      <p>{fuel_news}</p>
      {f'<p>{e(elec_p)}</p>' if elec_p else ''}
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Restaurants, hotels and doctors set Bulgaria apart</h2>
      <p>{e(serv_p)}</p>
      <p>{e(serv2_p)}</p>
      <p>{serv3_p}</p>
      <p>{e(serv4_p)}</p>
    </div>
    {embed.block(SERV_SLUG, PATH, stitle, slegend, schart, src, BROWSER)}
  </section>

  <section class="block">
    <h2>Every spending group, {e(month)}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Group</th><th scope="col">Bulgaria</th><th scope="col">Euro area</th><th scope="col">Difference, points</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    {f'<p class="note">{cpi_p}</p>' if cpi_p else ''}
    <p class="note">For the latest figures, see our <a href="/inflation/">inflation page</a>, which updates when Eurostat and NSI publish.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the annual rate measures</h2>
      <p>The annual rate compares prices in a month with prices in the same month a year earlier.
      A rate of 6% does not mean every price went up by 6%. It is an average over thousands of goods
      and services, weighted by how much households spend on each.</p>
    </div>
    <div>
      <h2>Goods, services and energy</h2>
      <p>Eurostat splits the index into goods and services, and publishes energy (fuel, electricity,
      gas and heating) as a separate group. The groups in the table follow the European
      classification of consumer spending (ECOICOP 2), used since January 2026.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Eurostat, <a href="{BROWSER}">{e(meta['dataset_label'])}</a> ({e(meta['dataset'])}), annual rate of change.
      National CPI: National Statistical Institute (NSI), <a href="{NSI_PAGE}">inflation and consumer price indices</a>.</dd>
      <dt>Updated by Eurostat</dt><dd>{updated}</dd>
      <dt>Retrieved</dt><dd>{retrieved}, API queries: <a href="{e(meta['countries']['query_url'])}">countries</a>, <a href="{e(meta['groups']['query_url'])}">spending groups</a></dd>
      <dt>News reports</dt><dd>EU diesel price: Euronews, October 1, 2026. NSI November CPI: Novinite and The Sofia Globe, December 15, 2026.</dd>
    </dl>
    <p>Ranks and differences between rates are our calculations from Eurostat's figures.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ol.*?</ol>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, NSI, Euronews, Novinite and The Sofia Globe", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": RANK_SLUG, "chart_title": rtitle}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
