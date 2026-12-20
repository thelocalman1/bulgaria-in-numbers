"""Analysis article: Bulgaria's budget deficit and government debt, January to October 2026.

Every figure comes from data/analysis/budget-debt-2026/, frozen by freeze_budget_article.py:
the Ministry of Finance budget and debt bulletins for October 2026 (read by code from the
archived PDFs and the consolidated fiscal programme table), Eurostat gov_10dd_edpt1 and
gov_10q_ggdebt, and the IMF World Economic Outlook of October 2026. The only figure taken from
a news report is the planned deficit of the draft budget, cited to Novinite below.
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
import seo
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS

SLUG = "budget-deficit-debt-2026"
DEBT_SLUG = "analysis-government-debt-2000-2025"
DEF_SLUG = "analysis-budget-deficit-eu-2025"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-19"
DIR = ROOT / "data" / "analysis" / "budget-debt-2026"
EUROSTAT_EDP = "https://ec.europa.eu/eurostat/databrowser/view/gov_10dd_edpt1/default/table?lang=en"
EUROSTAT_Q = "https://ec.europa.eu/eurostat/databrowser/view/gov_10q_ggdebt/default/table?lang=en"
MINUS = "\u2212"
QUARTERS = {"Q1": "first", "Q2": "second", "Q3": "third", "Q4": "fourth"}
NUMBERS = {n: w for n, w in enumerate("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve".split())}

# News report cited in the text (Novinite once): the draft 2026 budget passed at first reading
# on July 15, 2026 with a planned deficit of 5.7% of GDP, days after the EU opened an excessive
# deficit procedure against Bulgaria.
NOVINITE_BUDGET = "https://www.novinite.com/articles/239635"
NOVINITE_DATE = "July 15, 2026"
PLANNED_DEFICIT_PCT = 5.7  # as reported by Novinite

# Pesho picks one of three; the code checks the chosen one against the data.
TITLES = [
    "Bulgaria's budget gap reaches €5.2 billion by October, while its debt stays among the EU's lowest",
    "Spending runs ahead of revenue: Bulgaria's budget deficit hits €5.2 billion in ten months",
    "Bulgaria's debt grows by €5.5 billion this year, yet stays among the lowest in the EU",
]
TITLE = TITLES[0]
DEK = "Ministry of Finance figures for January to October show spending up 13.7% on a year earlier and revenue up 9.8%."
TOPIC = "Public money"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _rows(file: str) -> list[dict]:
    with (DIR / file).open(newline="") as f:
        return list(csv.DictReader(f))


def _bn(v: float) -> str:  # EUR million -> '€5.2 billion'
    return f"€{abs(v) / 1000:,.1f} billion"


def _mn(v: float) -> str:
    return f"€{abs(v):,.0f} million"


def _pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", MINUS)


def _growth(new: float, old: float) -> float:
    return round(100 * (new - old) / old, 1)


def _ordinal(n: int) -> str:
    words = {1: "", 2: "second ", 3: "third ", 4: "fourth ", 5: "fifth ", 6: "sixth ", 7: "seventh ",
             8: "eighth ", 9: "ninth ", 10: "tenth "}
    return words.get(n, f"number {n} ")


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    x = json.loads((DIR / "extra.json").read_text())
    pfm = json.loads((DIR / "public_finances_meta.json").read_text())
    P = meta["period"]
    e = html.escape
    month = month_name(P)
    b = {k: (float(v) if v and k not in ("period", "file", "sha256", "published", "read", "fiscal_reserve_date") else v)
         for k, v in next(r for r in _rows("budget_monthly.csv") if r["period"] == P).items()}
    k = {kk: (float(v) if v and kk not in ("period", "file", "sha256", "read") else v)
         for kk, v in next(r for r in _rows("kfp_monthly.csv") if r["period"] == P).items()}
    debt = [{**r, **{c: float(r[c]) for c in ("total", "domestic", "external", "pct_gdp")}} for r in _rows("debt_monthly.csv")]
    d_now = next(r for r in debt if r["period"] == P)
    d_start = debt[0]
    yearly = _rows("deficit_debt_yearly.csv")
    quarterly = _rows("debt_quarterly.csv")
    imf = _rows("imf_forecasts.csv")

    rev, exp, bal = b["revenue"], b["expenditure"], b["balance"]
    rev0, exp0 = x["revenue_prev_year"], x["expenditure_prev_year"]
    bal0 = rev0 - exp0
    rev_g, exp_g = _growth(rev, rev0), _growth(exp, exp0)
    if bal >= 0 or bal0 >= 0:
        raise ValueError("analysis_budget_debt: the text assumes a deficit in both years.")
    if abs(rev_g - b["revenue_growth_pct"]) > 0.11:
        raise ValueError("analysis_budget_debt: revenue growth does not match the bulletin.")
    if f"{exp_g:.1f}%" not in DEK or f"{rev_g:.1f}%" not in DEK:
        raise ValueError("analysis_budget_debt: the dek does not match the data.")
    want = {0: [_bn(bal)], 1: [_bn(bal)], 2: [_bn(d_now["total"] - d_start["total"])]}[TITLES.index(TITLE)]
    if any(w not in TITLE for w in want):
        raise ValueError(f"analysis_budget_debt: headline does not match the data ({want})")

    # Eurostat yearly: Bulgaria's debt and deficit against the EU.
    def series(geo, item):
        return {r["period"]: float(r["value"]) for r in yearly if r["geo"] == geo and r["item"] == item and r["value"]}
    bg_gd, eu_gd, bg_b9 = series("BG", "GD"), series("EU27_2020", "GD"), series("BG", "B9")
    Y = max(bg_gd)
    eu_def = {g: series(g, "B9").get(Y) for g in EU_MEMBERS}
    eu_def = {g: v for g, v in eu_def.items() if v is not None}
    eu_debt = {g: series(g, "GD").get(Y) for g in EU_MEMBERS}
    eu_debt = {g: v for g, v in eu_debt.items() if v is not None}
    def_sorted = sorted(eu_def.items(), key=lambda gv: gv[1])
    def_pos = [g for g, _ in def_sorted].index("BG") + 1
    debt_sorted = sorted(eu_debt.items(), key=lambda gv: gv[1])
    debt_pos = [g for g, _ in debt_sorted].index("BG") + 1
    lower_debt = [COUNTRY[g] for g, v in debt_sorted if v < eu_debt["BG"]]
    over3 = sum(1 for v in eu_def.values() if v < -3)
    since = max((y for y, v in bg_gd.items() if y < Y and v >= bg_gd[Y]), default=None)
    low_y = min(bg_gd, key=bg_gd.get)
    q_bg = {r["period"]: float(r["value"]) for r in quarterly if r["geo"] == "BG" and r["value"]}
    Q = max(q_bg)
    q_all = {r["geo"]: float(r["value"]) for r in quarterly if r["period"] == Q and r["geo"] in EU_MEMBERS and r["value"]}
    q_pos = sorted(q_all, key=q_all.get).index("BG") + 1
    imf_def = {r["period"]: float(r["value"]) for r in imf if r["indicator"] == "balance"}
    imf_debt = {r["period"]: float(r["value"]) for r in imf if r["indicator"] == "debt"}
    last_imf = max(imf_debt)
    cy = P[:4]

    hook = (f"The Ministry of Finance published its budget bulletin for {month} on {_date(b['published'])}. "
            f"From January to October, the government collected {_bn(rev)} and spent {_bn(exp)}, a "
            f"deficit of {_bn(bal)}. The ministry puts it at {_pct(-b['balance_pct_gdp'])} of the year's "
            f"expected gross domestic product (GDP). In the same months of {int(cy) - 1}, the gap was {_bn(bal0)}.")
    what = ("These figures cover the consolidated fiscal program: the state budget together with the "
            "budgets of the municipalities, the pension and health insurance funds, state universities, "
            "public broadcasters and the accounts for EU money. They count cash as it comes in and goes "
            "out, month by month.")

    staff, social, capital = k["staff"], k["social"], k["capital"]
    spend_p = (f"Spending grew {exp_g:.1f}% on a year earlier, while revenue grew {rev_g:.1f}%. The largest "
               f"item was social spending, mainly pensions and benefits, at {_bn(social)}, or "
               f"{100 * social / exp:.0f}% of the total. Salaries and other staff costs came to {_bn(staff)} "
               f"and investment in roads, buildings and equipment to {_bn(capital)}.")
    why_p = ("The ministry explains the rise mainly by pensions, which were raised in July 2025 and again in "
             "July 2026 under the so-called Swiss rule, by the higher minimum wage from January 2026, by "
             "public sector pay rising in line with last year's inflation, and by investment under the EU "
             "recovery plan and a program for municipal projects.")
    int_p = (f"Interest on the debt cost {_mn(b['interest'])}, against {_mn(x['interest_prev_year'])} a year "
             f"earlier, a rise of {_growth(b['interest'], x['interest_prev_year']):.0f}%. Bulgaria also paid "
             f"{_mn(k['eu_contribution'])} into the EU budget.")
    rev_p = (f"On the revenue side, taxes and social contributions brought in {_bn(b['tax_revenue'])}, "
             f"{x['tax_revenue_growth_pct']:.1f}% more than a year earlier. Grants, almost all of them EU "
             f"funds, rose from {_bn(x['grants_prev_year'])} to {_bn(b['grants'])}. Other revenue fell by "
             f"{_mn(x['nontax_fall'])}, which the ministry puts down mainly to smaller dividends from "
             f"state-owned companies.")
    plan_p = (f"After ten months, the government had spent {b['expenditure_plan_pct']:.1f}% of what it plans to "
              f"spend this year and collected {b['revenue_plan_pct']:.1f}% of the revenue it expects. The draft "
              f"budget that parliament passed at first reading in July planned a deficit of "
              f"{PLANNED_DEFICIT_PCT:.1f}% of GDP for {cy}, and the EU had opened an excessive deficit procedure "
              f'against Bulgaria days earlier, <a href="{NOVINITE_BUDGET}">Novinite reported</a>. At the end of '
              f"October the fiscal reserve, the government's cash buffer, stood at {_bn(b['fiscal_reserve'])}.")

    if (x["intl_bonds_end"] - x["intl_bonds_start"]) * 2 <= d_now["total"] - d_start["total"]:
        raise ValueError("analysis_budget_debt: international bonds are no longer most of the debt increase.")
    if debt_pos > 5 or q_pos > 5:
        raise ValueError("analysis_budget_debt: 'among the EU's lowest' no longer holds.")
    debt_p = (f"A deficit has to be financed, and debt has grown. The ministry's monthly debt bulletin puts the "
              f"debt of the central government at {_bn(d_now['total'])} at the end of {month}, or "
              f"{_pct(d_now['pct_gdp'])} of GDP. At the end of {month_name(d_start['period'])} it was "
              f"{_bn(d_start['total'])} ({_pct(d_start['pct_gdp'])}). Most of the increase came from bonds sold "
              f"on international markets, which rose from {_bn(x['intl_bonds_start'])} to "
              f"{_bn(x['intl_bonds_end'])}. The October figures are preliminary.")
    long_p = (f"Measured by Eurostat for the whole public sector, Bulgaria's debt was {_pct(bg_gd[Y])} of GDP in {Y}, "
              f"up from {_pct(bg_gd[str(int(Y) - 1)])} in {int(Y) - 1}"
              + (f" and the highest since {since}." if since else ".")
              + f" The low point was {_pct(bg_gd[low_y])} in {low_y}. The EU average in {Y} was {_pct(eu_gd[Y])}.")
    imf_p = (f"The International Monetary Fund expects the rise to continue. In its October {cy} World Economic "
             f"Outlook it projects a deficit of {_pct(-imf_def[cy])} of GDP this year and debt of "
             f"{_pct(imf_debt[cy])}, rising to {_pct(imf_debt[last_imf])} by {last_imf}.")
    eu_p = (f"In {Y}, Bulgaria's deficit was {_pct(-bg_b9[Y])} of GDP, the {_ordinal(def_pos)}largest of the "
            f"{len(eu_def)} EU countries. {NUMBERS.get(over3, str(over3))} of them were above the 3% limit in the EU's rules. Its debt, at "
            f"{_pct(bg_gd[Y])}, was the {_ordinal(debt_pos)}lowest"
            + (f", after {', '.join(lower_debt[:-1])} and {lower_debt[-1]}." if len(lower_debt) > 1 else ".")
            + f" In Eurostat's latest quarterly figures, for the {QUARTERS[Q[-2:]]} quarter of {Q[:4]}, it was still "
            f"the {_ordinal(q_pos)}lowest, at {_pct(q_bg[Q])}.")
    note_p = ("The ministry's monthly figures and Eurostat's yearly ones measure different things. The ministry "
              "counts cash and covers the central government's debt at face value. Eurostat uses EU accounting "
              "rules, records spending when it is due rather than when it is paid, and covers the whole public "
              "sector, including municipalities and social security funds.")

    # Chart 1: debt as a share of GDP, Bulgaria and EU, yearly.
    start = min(bg_gd)
    pts = lambda s: [{"period": y, "value": v, "status": ""} for y, v in sorted(s.items()) if y >= start]
    s1 = [{"name": "Bulgaria", "key": "bg", "points": pts(bg_gd)}, {"name": "EU", "key": "ea", "points": pts(eu_gd)}]
    t1 = f"Government debt as a share of GDP, Bulgaria and EU, {start} to {Y}"
    o1 = dict(tick_fmt=lambda t: f"{t:g}%", value_fmt=_pct, hover_label=str)
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=lambda a: a if int(a) % 5 == 0 else None, **o1)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=lambda a: a if int(a) % 10 == 0 else None, **o1))
    l1 = ('<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU '
          '<span class="hint">% of GDP, end of year, whole public sector.</span>')

    # Chart 2: budget balance, EU countries.
    t2 = f"Government budget balance as a share of GDP, EU countries, {Y}"
    c2 = viz.diverging([(COUNTRY[g], v) for g, v in def_sorted], fmt=_pct)
    l2 = '<span class="hint">% of GDP. Left of the line = deficit, right = surplus.</span>'

    # Table: central government debt at the end of each month in the bulletin.
    rows = "\n".join(
        f'<tr><th scope="row">{e(month_name(r["period"]))}{"*" if r.get("revised") else ""}</th>'
        f'<td>{r["domestic"]:,.1f}</td><td>{r["external"]:,.1f}</td><td>{r["total"]:,.1f}</td><td>{_pct(r["pct_gdp"])}</td></tr>'
        for r in debt)

    es_src = f"Eurostat, dataset gov_10dd_edpt1, retrieved {_date(pfm['retrieved'])}"
    imf_m = pfm["imf"]

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{MINUS}{_bn(bal)}</span>
      <span class="num-label">Budget balance, January to October {cy}. A year earlier: {MINUS}{_bn(bal0)}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(what)}</p>
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Pensions, pay and investment drive the spending</h2>
      <p>{e(spend_p)}</p>
      <p>{e(why_p)}</p>
      <p>{e(int_p)}</p>
      <p>{e(rev_p)}</p>
      <p>{plan_p}</p>
    </div>
  </section>

  <section class="block">
    <h2>Debt is rising from a low base</h2>
    <div class="prose">
      <p>{e(debt_p)}</p>
      <p>{e(long_p)}</p>
    </div>
    {embed.block(DEBT_SLUG, PATH, t1, l1, c1, es_src, EUROSTAT_EDP)}
    <div class="prose"><p>{e(imf_p)}</p></div>
  </section>

  <section class="block">
    <h2>How Bulgaria compares in the EU</h2>
    <div class="prose"><p>{e(eu_p)}</p></div>
    {embed.block(DEF_SLUG, PATH, t2, l2, c2, es_src, EUROSTAT_EDP)}
    <div class="prose"><p>{e(note_p)}</p></div>
  </section>

  <section class="block">
    <h2>Central government debt, {e(month_name(debt[0]['period']))} to {e(month)}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">End of</th><th scope="col">Domestic</th><th scope="col">External</th><th scope="col">Total</th><th scope="col">% of GDP</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">EUR million, face value. Preliminary data; * = revised by the ministry. The ministry uses GDP of €{x['gdp_forecast_2026']:,.0f} million for {cy}, from its autumn forecast.</p>
    <p class="note">For the latest figures, see our <a href="/government-debt-and-budget/">government debt and budget page</a>, which updates when new bulletins come out.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Budget</dt><dd>Ministry of Finance of Bulgaria, monthly bulletin on the execution of the state budget and the
      consolidated fiscal program, {e(month)}, published {_date(b['published'])}
      (<a href="/data/minfin/{e(meta['budget_file'])}">archived copy</a>), and the consolidated fiscal program
      table for {e(month)} (<a href="/data/minfin/{e(k['file'])}">archived copy</a>). Figures read from the documents by code.</dd>
      <dt>Debt</dt><dd>Ministry of Finance of Bulgaria, monthly bulletin "Debt and guarantees of the central government
      subsector", {e(month)}, preliminary data (<a href="/data/minfin/{e(meta['debt_file'])}">archived copy</a>).
      Eurostat, <a href="{EUROSTAT_EDP}">{e(pfm['deficit_debt_yearly']['dataset_label'])}</a> (gov_10dd_edpt1) and
      <a href="{EUROSTAT_Q}">{e(pfm['debt_quarterly']['dataset_label'])}</a> (gov_10q_ggdebt).</dd>
      <dt>Forecasts</dt><dd>{e(imf_m['institution'])}, <a href="{e(imf_m['page'])}">{e(imf_m['dataset'])}</a>,
      published {_date(imf_m['publication_date'])} (indicators {e(', '.join(imf_m['indicators']))}).</dd>
      <dt>Retrieved</dt><dd>Eurostat and IMF: {_date(pfm['retrieved'])}. Ministry of Finance bulletins: {_date(b['read'])}.</dd>
      <dt>News report</dt><dd>Draft 2026 budget at first reading and the EU's excessive deficit procedure: Novinite, {NOVINITE_DATE}.</dd>
    </dl>
    <p>Growth rates, shares and year-earlier totals are our calculations from the ministry's figures.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ul class=\"diverging\">.*?</ul>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Ministry of Finance, Eurostat, IMF and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": DEBT_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
