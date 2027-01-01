"""The government debt and budget page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/public-finances/."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT, month_name
from eurostat import COUNTRY

DATA_DIR = ROOT / "data" / "public-finances"
PATH = "/government-debt-and-budget/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
QUARTER_END = {1: "March", 2: "June", 3: "September", 4: "December"}
MINUS = "\u2212"
# Plain American English names for the ten COFOG functions.
FUNCTION_NAMES = {"GF01": "General public services (administration, debt interest)", "GF02": "Defense",
                  "GF03": "Police, courts and fire service", "GF04": "Economic affairs (transport, energy, farming)",
                  "GF05": "Environmental protection", "GF06": "Housing and community amenities",
                  "GF07": "Health", "GF08": "Recreation, culture and religion", "GF09": "Education",
                  "GF10": "Social protection (pensions, benefits)"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", MINUS)


def pct_gdp(v: float) -> str:
    return f"{abs(v):.1f}% of GDP"


def signed(v: float) -> str:
    return ("+" if v > 0 else MINUS if v < 0 else "") + f"{abs(v):.1f}%"


def q_short(p: str) -> str:
    y, q = p.split("-Q")
    return f"Q{q} {y}"


def q_end(p: str) -> str:
    y, q = p.split("-Q")
    return f"the end of {QUARTER_END[int(q)]} {y}"


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


MINFIN_DIR = ROOT / "data" / "minfin"
MINFIN_NAME = ("Monthly bulletin on the execution of the state budget and the main indicators of the "
               "consolidated fiscal programme")


def load_minfin() -> list[dict]:
    """Year-to-date cash figures from the Ministry of Finance bulletins (read_minfin_inbox.py)."""
    p = MINFIN_DIR / "budget_monthly.csv"
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return sorted(csv.DictReader(f), key=lambda r: r["period"])


def load_kfp() -> list[dict]:
    p = MINFIN_DIR / "kfp_monthly.csv"
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return sorted(csv.DictReader(f), key=lambda r: r["period"])


def load_mf_debt() -> list[dict]:
    p = MINFIN_DIR / "debt_monthly.csv"
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return sorted(csv.DictReader(f), key=lambda r: r["period"])


def load_state() -> list[dict]:
    p = MINFIN_DIR / "state_budget_monthly.csv"
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return sorted(csv.DictReader(f), key=lambda r: r["period"])


TAXES = [("vat", "Value added tax (VAT)", "VAT"), ("income", "Personal income tax", "personal income tax"),
         ("excise", "Excise duties (fuel, tobacco, alcohol)", "excise duties"),
         ("corporate", "Corporate tax, including tax on dividends", "corporate tax"),
         ("customs", "Customs duties", "customs duties"),
         ("insurance", "Tax on insurance premiums", "the tax on insurance premiums"),
         ("other", "Other taxes", "other taxes")]


def state_taxes_block(s: dict, e) -> str:
    """Which taxes the state budget lives on, from table 1 of the monthly bulletin."""
    total = float(s["taxes"])
    items = sorted(((lab, short, float(s[f]), float(s[f + "_plan"])) for f, lab, short in TAXES), key=lambda x: -x[2])
    rows = "\n".join(f'<tr><th scope="row">{e(lab)}</th><td>{v:,.1f}</td><td>{100 * v / total:.1f}%</td>'
                     f'<td>{100 * v / plan:.1f}%</td></tr>' for lab, _s, v, plan in items)
    months = "January" if s["period"].endswith("-01") else f"January to {month_name(s['period']).split()[0]}"
    a, b = items[0], items[1]
    text = (f"The state budget alone collected {bn(total)} in taxes from {months} {s['period'][:4]}. "
            f"Of every €100, about €{100 * a[2] / total:.0f} came from {a[1]} and €{100 * b[2] / total:.0f} from {b[1]}. "
            f"Taxes collected so far equal {100 * total / float(s['taxes_plan']):.1f}% of the amount planned for the year.")
    return f"""
    <h3>Which taxes brought in the money</h3>
    <p>{e(text)}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Tax, {e(months)} {s['period'][:4]}</th><th scope="col">€ million</th><th scope="col">Share of taxes</th><th scope="col">Collected, % of year's plan</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">State budget only. Social security and health contributions go to separate funds, and
    property taxes to municipalities, so neither is counted here.</p>
    <p class="download"><a href="/data/minfin-state-budget-monthly.csv" download>Download the taxes as CSV</a></p>"""


def mf_debt_block(rows: list[dict], e) -> str:
    r = rows[-1]
    m = month_name(r["period"])
    tot, ext = float(r["total"]), float(r["external"])
    text = [f"At the end of {m}, the central government owed {bn(tot)}, equal to {float(r['pct_gdp']):.1f}% of GDP, "
            f"according to the Ministry of Finance's preliminary monthly figures. Of that, {bn(ext)} "
            f"({100 * ext / tot:.0f}%) was owed abroad, mostly on bonds sold on international markets."]
    prev = rows[-2] if len(rows) > 1 else None
    if prev:
        d = tot - float(prev["total"])
        # In billions a small change would read "rose by €0.0 billion", so it is given in millions.
        size = bn(d) if abs(d) >= 100 else f"€{abs(d):.0f} million"
        text.append(f"That was almost the same as at the end of {month_name(prev['period'])}." if abs(d) < 1 else
                    f"Debt {'rose' if d > 0 else 'fell'} by {size} from the end of {month_name(prev['period'])}.")
    if r.get("guaranteed"):
        text.append(f"On top of that, the state had guaranteed {bn(float(r['guaranteed']))} of loans taken by others.")
    trows = "\n".join(
        f'<tr><th scope="row">End of {month_name(x["period"])}</th><td>{float(x["total"]):,.1f}</td>'
        f'<td>{float(x["domestic"]):,.1f}</td><td>{float(x["external"]):,.1f}</td><td>{float(x["pct_gdp"]):.1f}%</td></tr>'
        for x in reversed(rows[-12:]))
    return f"""
  <section class="block" id="monthly-debt">
    <h2>Debt at the end of each month</h2>
    <p>{e(" ".join(text))}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Date</th><th scope="col">Total, € million</th><th scope="col">Owed in Bulgaria</th><th scope="col">Owed abroad</th><th scope="col">% of GDP</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Central government only, at face value. Eurostat's figure below also counts municipalities and
    social security funds and is published quarterly. Monthly shares use the Ministry of Finance's forecast of
    this year's GDP, so they can differ from Eurostat's.</p>
    <p class="download"><a href="/data/minfin/{e(r['file'])}">Ministry of Finance debt bulletin for {e(m)}</a> (PDF, archived copy) &middot; <a href="/data/minfin-debt-monthly.csv" download>Download as CSV</a></p>
  </section>"""


KFP_ITEMS = [("social", "Pensions, benefits, scholarships and other social payments"), ("staff", "Staff pay"),
             ("capital", "Investment (capital spending)"), ("running_costs", "Running costs"),
             ("subsidies", "Subsidies"), ("interest", "Interest on debt"),
             ("transfers_abroad", "Transfers abroad"), ("state_reserve", "State reserve, net")]


def kfp_block(k: dict, e) -> str:
    """Spending by kind and the EU funds part, from the monthly consolidated fiscal programme table."""
    total = float(k["expenditure"])
    items = sorted(((lab, float(k[f])) for f, lab in KFP_ITEMS), key=lambda x: -x[1])
    rows = "\n".join(f'<tr><th scope="row">{e(lab)}</th><td>{v:,.1f}</td><td>{100 * v / total:.1f}%</td></tr>'
                      for lab, v in items if abs(v) >= 0.05)
    months = "January" if k["period"].endswith("-01") else f"January to {month_name(k['period']).split()[0]}"
    top = items[0]
    text = (f"Of the {bn(total)} spent from {months} {k['period'][:4]}, not counting Bulgaria's payment into the "
            f"EU budget, {100 * top[1] / total:.0f}% went to {top[0].lower()}. Money from EU funds made up "
            f"{bn(float(k['eu_revenue']))} of the revenue and paid for {bn(float(k['eu_expenditure']))} of the spending.")
    return f"""
    <h3>What the money was spent on</h3>
    <p>{e(text)}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Kind of spending, {e(months)} {k['period'][:4]}</th><th scope="col">€ million</th><th scope="col">Share</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>"""


def bn(v: float) -> str:
    return f"€{abs(v) / 1000:.1f} billion"


def minfin_text(r: dict) -> list[str]:
    """Sentences on the newest bulletin. Year to date, cash basis, EUR million in the file."""
    m = month_name(r["period"])
    rev, exp_, bal = float(r["revenue"]), float(r["expenditure"]), float(r["balance"])
    months = "January" if r["period"].endswith("-01") else f"January to {m.split()[0]}"
    out = [f"From {months} {r['period'][:4]}, the consolidated budget, which covers the state budget, "
           f"municipalities and the social security funds, took in {bn(rev)} and spent {bn(exp_)}."]
    gap = (f"The gap, a deficit of {bn(bal)}, equals {abs(float(r['balance_pct_gdp'])):.1f}% of the GDP "
           f"the Ministry of Finance expects for the year." if bal < 0 else
           f"That left a surplus of {bn(bal)}, equal to {float(r['balance_pct_gdp']):.1f}% of the GDP "
           f"the Ministry of Finance expects for the year.")
    out.append(gap)
    out.append(f"Revenue reached {float(r['revenue_plan_pct']):.1f}% of the amount planned for the whole year, "
               f"and spending {float(r['expenditure_plan_pct']):.1f}%.")
    if r.get("expenditure_prev_year"):
        d = exp_ - float(r["expenditure_prev_year"])
        out.append(f"Spending was {bn(d)} {'higher' if d > 0 else 'lower'} than in the same months of "
                   f"{int(r['period'][:4]) - 1}.")
    if r.get("pensions_benefits"):
        out.append(f"Pensions, benefits and allowances paid by the social security funds came to "
                   f"{bn(float(r['pensions_benefits']))}.")
    if r.get("fiscal_reserve") and r.get("fiscal_reserve_date"):
        out.append(f"The fiscal reserve, the government's cash buffer, stood at {bn(float(r['fiscal_reserve']))} "
                   f"at the end of {month_name(r['fiscal_reserve_date'][:7]).split()[0]}.")
        st = next((x for x in load_state() if x["period"] == r["period"] and x.get("reserve_deposits")), None)
        if st:
            out.append(f"Of that, {bn(float(st['reserve_deposits']))} was money in bank accounts and "
                       f"{bn(float(st['reserve_eu_claims']))} was still due from EU funds.")
    return out


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for name in ("debt_quarterly.csv", "deficit_debt_yearly.csv", "revenue_spending.csv"):
        freq = "Q" if "quarterly" in name else "A"
        for r in _read(name):
            by.setdefault((freq, r["geo"], r["item"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, _read("spending_by_function.csv"), _read("imf_forecasts.csv"), meta


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def eu_values(by: dict, freq: str, item: str, period: str) -> dict[str, float]:
    return {g: r["value"] for (f, g, i), s in by.items() if f == freq and i == item and g in COUNTRY
            for r in s if r["period"] == period}


def sentences(by: dict, meta: dict) -> tuple[str, list[str]]:
    bg = by[("Q", "BG", "GD")]
    cur, p = bg[-1], bg[-1]["period"]
    lead = (f"At {q_end(p)}, Bulgaria's government owed debts equal to {pct(cur['value'])} of the "
            f"country's yearly economic output (GDP).")
    rest = []
    eu = at(by.get(("Q", "EU27_2020", "GD"), []), p)
    ea = at(by.get(("Q", meta.get("euro_area_code", "EA21"), "GD"), []), p)
    if eu and ea:
        rest.append(f"Across the EU the figure was {pct(eu['value'])}, and in the euro area {pct(ea['value'])}.")
    rk = ranks.phrase(ranks.order(eu_values(by, "Q", "GD", p)), "lowest")
    if rk:
        rest.append(f"Bulgaria's debt was {rk}.")
    ya = at(bg, f"{int(p[:4]) - 1}{p[4:]}")
    if ya:
        d = cur["value"] - ya["value"]
        rest.append(f"A year earlier it was {pct(ya['value'])}"
                    + (f", so it rose by {abs(d):.1f} percentage points." if d > 0.05 else
                       f", so it fell by {abs(d):.1f} percentage points." if d < -0.05 else "."))
    return lead, rest


def deficit_text(by: dict) -> str:
    b9 = by[("A", "BG", "B9")]
    cur = b9[-1]
    y = cur["period"]
    if cur["value"] < 0:
        s = (f"In {y} the government spent more than it collected, and the gap, the budget deficit, "
             f"was {pct_gdp(cur['value'])}.")
        s += (" That is above the 3% limit in the EU's fiscal rules." if cur["value"] < -3.0 else
              " That is within the 3% limit in the EU's fiscal rules.")
    else:
        s = f"In {y} the government collected more than it spent, a surplus of {pct_gdp(cur['value'])}."
    eu = at(by.get(("A", "EU27_2020", "B9"), []), y)
    if eu:
        s += (f" The EU as a whole had a deficit of {pct_gdp(eu['value'])}." if eu["value"] < 0 else
              f" The EU as a whole had a surplus of {pct_gdp(eu['value'])}.")
    prev = at(b9, str(int(y) - 1))
    if prev:
        s += (f" Bulgaria's deficit in {prev['period']} was {pct_gdp(prev['value'])}." if prev["value"] < 0
              else f" In {prev['period']} Bulgaria had a surplus of {pct_gdp(prev['value'])}.")
    return s


def build(page, fmt_date) -> tuple[str, dict]:
    by, cofog, imf, meta = load()
    e = html.escape
    bg = by[("Q", "BG", "GD")]
    eu = by.get(("Q", "EU27_2020", "GD"), [])
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by, meta)
    mq, my, mm, mc = (meta["debt_quarterly"], meta["deficit_debt_yearly"], meta["revenue_spending"],
                      meta["spending_by_function"])

    # Ministry of Finance bulletins, year to date
    mf = load_minfin()
    kfp = load_kfp()
    mfd = load_mf_debt()
    mf_debt_html = mf_debt_block(mfd, e) if mfd else ""
    mf_block, mf_dd = "", ""
    kfp_html = kfp_block(kfp[-1], e) if kfp else ""
    state = load_state()
    taxes_html = state_taxes_block(state[-1], e) if state else ""
    kfp_link = (f' &middot; <a href="/data/minfin/{e(kfp[-1]["file"])}">Consolidated fiscal programme table for '
                f'{e(month_name(kfp[-1]["period"]))}</a> (Excel, archived copy)' if kfp else "")
    if mf:
        r = mf[-1]
        mrows = "\n".join(
            f'<tr><th scope="row">January to {month_name(x["period"]).split()[0]} {x["period"][:4]}</th>'
            f'<td>{float(x["revenue"]):,.1f}</td><td>{float(x["expenditure"]):,.1f}</td>'
            f'<td>{float(x["balance"]):,.1f}</td><td>{signed(float(x["balance_pct_gdp"]))}</td></tr>'.replace("-", MINUS)
            for x in reversed(mf[-12:]))
        pub = f", published {fmt_date(r['published'])}" if r.get("published") else ""
        mf_block = f"""
  <section class="block" id="this-year">
    <h2>This year's budget so far</h2>
    <p>{e(" ".join(minfin_text(r)))}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Period</th><th scope="col">Revenue, € million</th><th scope="col">Spending, € million</th><th scope="col">Balance, € million</th><th scope="col">Balance, % of GDP</th></tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table>
    </div>
    <p class="note">Cash figures from the Ministry of Finance on the national method, added up from January.
    They differ from Eurostat's deficit below, which counts income and spending when they are due
    rather than when money moves.</p>
{taxes_html}
{kfp_html}
    <p class="download"><a href="/data/minfin/{e(r['file'])}">Ministry of Finance bulletin for {e(month_name(r['period']))}</a> (PDF, archived copy){kfp_link} &middot; <a href="/data/minfin-budget-monthly.csv" download>Download the monthly figures as CSV</a></p>
  </section>"""
        mf_dd = (f'<dt>This year\'s budget</dt><dd>Ministry of Finance of Bulgaria, {e(MINFIN_NAME)} '
                 f'(Информационен бюлетин „Изпълнение на държавния бюджет и основните показатели по '
                 f'консолидираната фискална програма“), {e(month_name(r["period"]))}{e(pub)}. '
                 f'<a href="/data/minfin/{e(r["file"])}">Archived copy</a>. Figures read from the text by code.'
                 + (f' Spending by kind: Ministry of Finance, Данни по консолидираната фискална програма (месечни), '
                    f'{e(month_name(kfp[-1]["period"]))}, <a href="/data/minfin/{e(kfp[-1]["file"])}">archived copy</a>.' if kfp else "")
                 + '</dd>')

    # Debt chart, quarterly
    start = bg[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": bg},
              {"name": "EU", "key": "ea", "points": [r for r in eu if r["period"] >= start]}]
    title = f"Government debt as a share of GDP, Bulgaria and EU, {q_short(start)} to {q_short(p)}"
    opts = dict(tick_fmt=lambda t: f"{t:g}%", value_fmt=pct, hover_label=q_short,
                x_label=lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda q: q[:4] if q.endswith("Q1") and int(q[:4]) % 4 == 0 else ""}))

    # Deficit chart, yearly
    b9 = by[("A", "BG", "B9")]
    eu9 = by.get(("A", "EU27_2020", "B9"), [])
    y = b9[-1]["period"]
    dseries = [{"name": "Bulgaria", "key": "bg", "points": b9},
               {"name": "EU", "key": "ea", "points": [r for r in eu9 if r["period"] >= b9[0]["period"]]}]
    dtitle = f"Government budget balance as a share of GDP, Bulgaria and EU, {b9[0]['period']} to {y}"
    dopts = dict(tick_fmt=lambda t: f"{t:g}%".replace("-", MINUS), value_fmt=signed, hover_label=str,
                 floor_zero=False, x_label=lambda a: a if int(a) % 5 == 0 else "")
    dchart = (line_chart(dseries, dtitle, 720, 340, "wide", **dopts)
              + line_chart(dseries, dtitle, 360, 280, "narrow",
                           **{**dopts, "x_label": lambda a: a if int(a) % 10 == 0 else ""}))

    debt_y_rank = ranks.order(eu_values(by, "A", "GD", y))
    def_rank = ranks.order(eu_values(by, "A", "B9", y), high_first=True)

    # Revenue and spending
    rev_block = ""
    tr, te = by.get(("A", "BG", "TR"), []), by.get(("A", "BG", "TE"), [])
    if tr and te:
        ry = tr[-1]["period"]
        etr, ete = at(by.get(("A", "EU27_2020", "TR"), []), ry), at(by.get(("A", "EU27_2020", "TE"), []), ry)
        t_bg, s_bg = tr[-1]["value"], at(te, ry)["value"]
        eu_part = (f" Across the EU, governments collected {pct(etr['value'])} and spent {pct(ete['value'])}, "
                   f"so the state takes a smaller share of the economy in Bulgaria than across the EU as a whole."
                   if etr and ete and t_bg < etr["value"] else
                   f" Across the EU, governments collected {pct(etr['value'])} and spent {pct(ete['value'])}."
                   if etr and ete else "")
        rrows = "\n".join(
            f'<tr><th scope="row">{r["period"]}</th><td>{pct(r["value"])}</td>'
            f'<td>{pct(at(te, r["period"])["value"]) if at(te, r["period"]) else "n/a"}</td></tr>'
            for r in reversed(tr[-10:]))
        rev_block = f"""
  <section class="block">
    <h2>How much the state collects and spends</h2>
    <p>In {e(ry)} all levels of government in Bulgaria, including social security funds and
    municipalities, collected revenue equal to {pct(t_bg)} of GDP and spent {pct(s_bg)}.{e(eu_part)}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Revenue, % of GDP</th><th scope="col">Spending, % of GDP</th></tr></thead>
      <tbody>
{rrows}
      </tbody>
    </table>
    </div>
  </section>"""

    # Spending by function
    fun_block = ""
    if cofog:
        cy = max(r["period"] for r in cofog if r["geo"] == "BG")
        bgf = {r["code"]: r["value"] for r in cofog if r["geo"] == "BG" and r["period"] == cy}
        euf = {r["code"]: r["value"] for r in cofog if r["geo"] == "EU27_2020" and r["period"] == cy}
        order = sorted(bgf, key=lambda c: -bgf[c])
        top = order[0]
        frows = "\n".join(
            f'<tr><th scope="row">{e(FUNCTION_NAMES.get(c, c))}</th><td>{pct(bgf[c])}</td>'
            f'<td>{pct(euf[c]) if c in euf else "n/a"}</td></tr>' for c in order)
        bigger = [c for c in order if c in euf and bgf[c] - euf[c] >= 1.5]
        names = [FUNCTION_NAMES[c].split(" (")[0].lower() for c in bigger[:3]]
        joined = (names[0] if len(names) == 1 else f"{names[0]} and to {names[1]}" if len(names) == 2
                  else f"{names[0]}, to {names[1]} and to {names[2]}" if names else "")
        more = f" Compared with the EU average, a larger share went to {joined}." if names else ""
        per100 = round(bgf[top])
        fun_block = f"""
  <section class="block">
    <h2>Where the money goes</h2>
    <p>Of every €100 that Bulgarian governments spent in {e(cy)}, about €{per100} went to
    {e(FUNCTION_NAMES[top].split(" (")[0].lower())}, the largest item.{e(more)}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">What the money paid for</th><th scope="col">Bulgaria, share of spending</th><th scope="col">EU, share of spending</th></tr></thead>
      <tbody>
{frows}
      </tbody>
    </table>
    </div>
    <p class="note">Classification of the functions of government (COFOG). Eurostat publishes this split about a year after the other figures.</p>
  </section>"""

    # IMF forecasts
    imf_block, imf_dd = "", ""
    proj = [r for r in imf if r["projection"] == "1"]
    if proj:
        im = meta.get("imf", {})
        years = sorted({r["period"] for r in proj})[:5]
        get = {(r["indicator"], r["period"]): r["value"] for r in imf}
        last = years[-1]
        irows = "\n".join(
            f'<tr><th scope="row">{yy}</th><td>{pct(get[("debt", yy)]) if ("debt", yy) in get else "n/a"}</td>'
            f'<td>{signed(get[("balance", yy)]) if ("balance", yy) in get else "n/a"}</td></tr>' for yy in years)
        pub = fmt_date(im.get("publication_date", "")) if im.get("publication_date") else ""
        d_last = get.get(("debt", last))
        imf_block = f"""
  <section class="block">
    <h2>What the IMF expects</h2>
    <p>The International Monetary Fund's World Economic Outlook{f" of {e(pub)}" if pub else ""} projects
    Bulgaria's government debt at {pct(d_last)} of GDP in {e(last)}. These are forecasts, not
    official statistics, and the IMF's past years can differ slightly from Eurostat's newer figures.</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year (IMF projection)</th><th scope="col">Government debt, % of GDP</th><th scope="col">Budget balance, % of GDP</th></tr></thead>
      <tbody>
{irows}
      </tbody>
    </table>
    </div>
  </section>"""
        imf_dd = (f'<dt>Forecasts</dt><dd>International Monetary Fund (IMF), <a href="{e(im.get("page", ""))}">'
                  f'World Economic Outlook</a>, indicators GGXWDG_NGDP (general government gross debt) and '
                  f'GGXCNL_NGDP (net lending/borrowing), % of GDP. <a href="{e(im.get("query_url", ""))}">API query</a>. '
                  f'Retrieved {fmt_date(im.get("retrieved", ""))}.</dd>')

    # Yearly table
    gd = by[("A", "BG", "GD")]
    eu_gd, eu_b9 = by.get(("A", "EU27_2020", "GD"), []), by.get(("A", "EU27_2020", "B9"), [])
    def cell(s, yy, f):
        r = at(s, yy)
        return f(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}</th><td>{signed(r["value"])}</td><td>{cell(gd, r["period"], pct)}</td>'
        f'<td>{cell(eu_b9, r["period"], signed)}</td><td>{cell(eu_gd, r["period"], pct)}</td></tr>'
        for r in reversed(b9[-15:]))

    chips = []
    ya = at(bg, f"{int(p[:4]) - 1}{p[4:]}")
    if ya:
        d = cur["value"] - ya["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} pts on a year earlier"))
    eq = at(eu, p)
    if eq:
        d = cur["value"] - eq["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} pts vs EU"))
    trend = viz.trend(chips, [r["value"] for r in bg[-20:]],
                      caption=f"Last five years, {q_short(bg[-20:][0]['period'])} to {q_short(p)}")
    prov = " (provisional)" if "p" in cur["status"] else ""
    body = f"""
<article class="indicator">
  {nav.kicker("publicfinance")}
  <h1>Government debt and budget</h1>
  <section class="hero">
    {embed.headline("government-debt-headline", PATH, "Government debt of Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Government debt as a share of GDP, {e(q_end(p)[4:])}{prov}</span>
      {trend}""",
                    like="government-debt")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

{mf_block}
{mf_debt_html}

  <section class="block">
    <h2>Debt since {e(start[:4])}, Bulgaria and the EU</h2>
    {embed.block("government-debt", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU '
                 '<span class="hint">Consolidated gross debt of all levels of government, % of GDP.</span>',
                 chart, f"Eurostat, dataset {mq['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(mq["dataset"]))}
    <p class="note">The EU's fiscal rules set a reference value of 60% of GDP for government debt.</p>
  </section>

  <section class="block">
    <h2>Budget deficit and surplus each year</h2>
    <p>{e(deficit_text(by))}</p>
    {embed.block("government-deficit", PATH, dtitle,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU '
                 '<span class="hint">Below zero is a deficit, above zero a surplus, % of GDP.</span>',
                 dchart, f"Eurostat, dataset {my['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(my["dataset"]))}
  </section>

  <section class="block">
    <h2>Government debt across the EU, {e(y)}</h2>
    <p>Countries are listed from the lowest debt to the highest.</p>
    {embed.visual("government-debt-eu", PATH, f"Government debt across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(debt_y_rank, pct)}
    </ol>""",
                  legend="% of GDP, end of year.",
                  like="government-deficit")}
    <p class="note">% of GDP, end of year.{ranks.missing(debt_y_rank, y)}</p>
  </section>

  <section class="block">
    <h2>Budget balance across the EU, {e(y)}</h2>
    <p>Countries are listed from the largest surplus to the largest deficit.</p>
    {embed.visual("budget-balance-eu", PATH, f"Budget balance across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(def_rank, signed)}
    </ol>""",
                  legend="% of GDP. Above zero is a surplus, below zero a deficit.",
                  like="government-deficit")}
    <p class="note">% of GDP.{ranks.missing(def_rank, y)}</p>
  </section>
{rev_block}
{fun_block}
{imf_block}

  <section class="block two">
    <div>
      <h2>What counts as government debt</h2>
      <p>The figure covers everything owed by the central government, municipalities and the
      social security funds, after debts they owe each other are taken out. It is measured at
      face value and divided by the GDP of the past four quarters, the method every EU country
      uses so that the figures can be compared.</p>
    </div>
    <div>
      <h2>Why the deficit matters for debt</h2>
      <p>A deficit has to be covered by borrowing or by spending savings, so years of deficits
      push debt up. Debt as a share of GDP can still fall if the economy and prices grow faster
      than the debt itself.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria, budget balance</th><th scope="col">Bulgaria, debt</th><th scope="col">EU, budget balance</th><th scope="col">EU, debt</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">% of GDP. A minus sign marks a deficit.</p>
    <p class="download"><a href="/data/government-debt-quarterly.csv" download>Download quarterly debt as CSV</a> &middot; <a href="/data/government-deficit-debt-yearly.csv" download>Download yearly deficit and debt as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from figures reported by Bulgaria's Ministry of Finance and National Statistical Institute</dd>
      <dt>Quarterly debt</dt><dd><a href="{BROWSER.format(mq['dataset'])}">{e(mq.get('dataset_label') or 'Quarterly government debt')}</a>, code {e(mq['dataset'])}, government consolidated gross debt (GD), general government (S13), % of GDP. Euro area = {e(meta.get('euro_area_code', 'EA21'))}. Updated by Eurostat {fmt_date(mq.get('eurostat_updated', ''))}. <a href="{e(mq['query_url'])}">API query</a></dd>
      <dt>Yearly deficit and debt</dt><dd><a href="{BROWSER.format(my['dataset'])}">{e(my.get('dataset_label') or 'Government deficit/surplus, debt and associated data')}</a>, code {e(my['dataset'])}, net lending (+) / net borrowing (−) (B9) and gross debt (GD), % of GDP. Updated by Eurostat {fmt_date(my.get('eurostat_updated', ''))}. <a href="{e(my['query_url'])}">API query</a></dd>
      <dt>Revenue and spending</dt><dd><a href="{BROWSER.format(mm['dataset'])}">{e(mm.get('dataset_label') or 'Government revenue, expenditure and main aggregates')}</a>, code {e(mm['dataset'])}, total revenue (TR) and total expenditure (TE), % of GDP. <a href="{e(mm['query_url'])}">API query</a></dd>
      <dt>Spending by function</dt><dd><a href="{BROWSER.format(mc['dataset'])}">{e(mc.get('dataset_label') or 'General government expenditure by function (COFOG)')}</a>, code {e(mc['dataset'])}, total expenditure, share of the total. <a href="{e(mc['query_url'])}">API query</a></dd>
      {mf_dd}
      {('<dt>Monthly debt</dt><dd>Ministry of Finance of Bulgaria, monthly bulletin "Debt and guarantees of the central government subsector" (Дълг и гаранции на подсектор „Централно управление“), ' + e(month_name(mfd[-1]["period"])) + ', preliminary data. <a href="/data/minfin/' + e(mfd[-1]["file"]) + '">Archived copy</a>.</dd>') if mfd else ''}
      {imf_dd}
      <dt>Latest period</dt><dd>Debt: {e(q_short(p))}{prov}. Deficit: {e(y)}.</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Figures are those published by Eurostat and the
    IMF; the rankings and the "of every €100" figure are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.
    IMF forecasts &copy; International Monetary Fund.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {mq['dataset']}", "url": BROWSER.format(mq["dataset"]),
                          "retrieved": meta["retrieved"]}}
    page_title = f"Bulgaria's government debt: {pct(cur['value'])} of GDP in {q_short(p)}"
    return page(page_title, lead, PATH, body), summary
