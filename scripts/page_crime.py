"""The crime page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/crime/ (the Ministry of Interior's
yearly police statistics workbook and monthly bulletins, and Eurostat crim_off_cat)."""
from __future__ import annotations

import csv
import html
import json

import embed
import justice
import nav
import ranks
import viz
from chart import line_chart
from common import ROOT, MONTHS
from eurostat import EU_MEMBERS

DATA_DIR = ROOT / "data" / "crime"
PATH = "/crime/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
# Eurostat offence groups shown in the EU table, in this order
EU_ROWS = [("ICCS0101", "Intentional homicide"), ("ICCS0401", "Robbery"),
           ("ICCS05012", "Burglary of homes"), ("ICCS0502", "Theft"),
           ("ICCS05021", "Theft of motor vehicles"), ("ICCS0301", "Sexual violence"),
           ("ICCS0701", "Fraud"), ("ICCS0601", "Drug offences")]
KIND_ORDER = ["person", "murder", "murder_attempt", "rape", "injury", "property", "robbery", "theft",
              "burglary", "home_theft", "shop_theft", "car_parts", "farm_theft", "fraud", "damage"]
SUB = {"murder", "murder_attempt", "rape", "injury", "robbery", "theft", "fraud", "damage"}
SUBSUB = {"burglary", "home_theft", "shop_theft", "car_parts", "farm_theft"}
MONTH_COLS = [("murders", "Murders and attempts"), ("robberies", "Robberies"), ("thefts", "Thefts"),
              ("drunk_driving", "Drunk driving"), ("drug_crimes", "Drug crimes"),
              ("domestic_violence", "Domestic violence")]


def available() -> bool:
    return (DATA_DIR / "meta.json").exists() and (DATA_DIR / "mvr_crimes_by_year.csv").exists()


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            if k not in ("geo", "iccs", "unit", "period", "status", "kind", "name", "province", "url") and v not in (None, ""):
                r[k] = float(v)
    return rows


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return (_read("mvr_crimes_by_year.csv"), _read("mvr_crimes_by_kind.csv"), _read("mvr_crimes_by_province.csv"),
            _read("mvr_crimes_monthly.csv"), _read("recorded_offences_eu.csv"), meta)


def whole(v: float) -> str:
    return f"{v:,.0f}"


def pct(v: float) -> str:
    return f"{v:.1f}%"


def month_label(period: str) -> str:
    return f"{MONTHS[int(period[5:7]) - 1]} {period[:4]}"


def kinds_for(kinds: list[dict], year: int) -> dict[str, dict]:
    return {k["kind"]: k for k in kinds if int(k["year"]) == year}


def eu_ranked(eu: list[dict], iccs: str, y: str) -> list[tuple[str, float]]:
    vals = {r["geo"]: r["value"] for r in eu if r["iccs"] == iccs and r["unit"] == "P_HTHAB"
            and r["period"] == y and r["geo"] in EU_MEMBERS}
    return ranks.order(vals, high_first=True)


def eu_latest(eu: list[dict], iccs: str = "ICCS0101") -> str:
    return max(r["period"] for r in eu if r["geo"] == "BG" and r["iccs"] == iccs and r["unit"] == "P_HTHAB")


def sentences(years, kinds, monthly, eu) -> tuple[str, list[str]]:
    cur = years[-1]
    y = int(cur["year"])
    k = kinds_for(kinds, y)
    tot = k.get("total", {})
    lead = (f"The police in Bulgaria registered {whole(cur['registered'])} crimes against people and "
            f"their property in {y}")
    if len(years) > 1:
        p = years[-2]
        ch = viz.pct_change(cur["registered"], p["registered"])
        lead += f", {abs(ch):.1f}% {'fewer' if ch < 0 else 'more'} than in {int(p['year'])}"
    lead += "."
    rest = []
    if tot:
        rest.append(f"That is {whole(tot['rate'])} for every 100,000 people. The police solved "
                    f"{pct(tot['solved_pct'])} of them within the year.")
    if "theft" in k and "total" in k:
        rest.append(f"Theft was the most common kind, with {whole(k['theft']['registered'])} cases, "
                    f"while {whole(k['murder']['registered']) if 'murder' in k else 'n/a'} murders were recorded.")
    if monthly:
        m = monthly[-1]
        rest.append(f"In {month_label(m['period'])}, the latest monthly bulletin, the police registered "
                    f"{whole(m['registered'])} crimes of all kinds.")
    return lead, rest


def province_bars(rows: list[dict]) -> str:
    top = max(r["rate"] for r in rows) or 1
    return "\n".join(
        f'<li><span class="c">{html.escape(r["province"])}</span>'
        f'<span class="bar"><i style="width:{100 * r["rate"] / top:.1f}%"></i></span>'
        f'<span class="v">{whole(r["rate"])}</span></li>' for r in rows)


SO_FAR = {"registered": "All crimes", "murders": "Murders and attempts", "robberies": "Robberies", "thefts": "Thefts",
          "drug_crimes": "Drug crimes"}


def so_far(monthly: list[dict], col: str) -> dict[str, float]:
    """Year -> sum from January to the newest month, for years where every month has the figure."""
    n = int(monthly[-1]["period"][5:])
    out = {}
    for y in sorted({r["period"][:4] for r in monthly}):
        v = [r[col] for r in monthly if r["period"][:4] == y and int(r["period"][5:]) <= n and r.get(col) not in ("", None)]
        if len(v) == n:
            out[y] = sum(float(x) for x in v)
    return out


def so_far_text(monthly: list[dict]) -> str:
    y, n = monthly[-1]["period"][:4], int(monthly[-1]["period"][5:])
    prev = str(int(y) - 1)
    months = "January" if n == 1 else f"January to {month_label(monthly[-1]['period']).split()[0]}"
    out = []
    for col, what in (("registered", "crimes"), ("murders", "murders and attempted murders"), ("drug_crimes", "drug crimes")):
        d = so_far(monthly, col)
        if y in d and prev in d:
            t = f"{whole(d[y])} {what}, against {whole(d[prev])} a year earlier"
            out.append(f"From {months} {y}, the police registered {t}." if not out else f"There were {t}.")
    return " ".join(out)


def so_far_block(monthly: list[dict], path: str, source: str, url: str) -> str:
    y, last = monthly[-1]["period"][:4], month_label(monthly[-1]["period"])
    sums = {c: so_far(monthly, c) for c in SO_FAR}
    if y not in sums["drug_crimes"] or len(sums["drug_crimes"]) < 2:
        return ""
    years = [q for q in sorted(sums["registered"], reverse=True)][:6]
    head = "".join(f'<th scope="col">{html.escape(n)}</th>' for n in SO_FAR.values())
    rows = "".join(f'<tr><th scope="row">{q}</th>' + "".join(f"<td>{whole(sums[c][q]) if q in sums[c] else 'n/a'}</td>" for c in SO_FAR)
                   + "</tr>" for q in years)
    pts = [{"period": r["period"], "value": float(r["drug_crimes"]), "status": ""} for r in monthly if r.get("drug_crimes") not in ("", None)]
    # Start after the last month without a figure, so the line has no hidden gaps.
    gap = max((r["period"] for r in monthly if r.get("drug_crimes") in ("", None)), default="")
    pts = [q for q in pts if q["period"] > gap]
    if len(pts) < 13:
        return ""
    title = f"Drug crimes registered by the police each month in Bulgaria, {month_label(pts[0]['period'])} to {last}"
    s = [{"name": "Drug crimes", "key": "bg", "points": pts}]
    o = dict(tick_fmt=lambda v: f"{v:,.0f}", value_fmt=whole, hover_label=month_label,
             x_label=lambda q: q[:4] if q.endswith("-01") else "")
    chart = line_chart(s, title, 720, 340, "wide", **o) + line_chart(s, title, 360, 280, "narrow", **{
        **o, "x_label": lambda q: q[:4] if q.endswith("-01") and int(q[:4]) % 2 == 0 else ""})
    first = "January" if monthly[-1]["period"].endswith("-01") else f"January to {last.split()[0]}"
    return f"""
  <section class="block" id="this-year">
    <h2>Crime in {y} so far</h2>
    <p>{html.escape(so_far_text(monthly))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">{first}</th>{head}</tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
    <p class="note">Sums of the monthly bulletins, our calculation. The yearly total published later can differ, because cases are
    added and reclassified. The number of drug crimes depends a lot on how many checks the police make, and says nothing about the amount of drugs seized.</p>
    {embed.block("drug-crimes", path, title, '<span class="key s-bg"></span>Drug crimes<span class="hint">Registered per month.</span>', chart, source, url)}
  </section>"""


def build(page, fmt_date) -> tuple[str, dict]:
    years, kinds, provinces, monthly, eu, meta = load()
    e = html.escape
    lead, rest = sentences(years, kinds, monthly, eu)
    cur = years[-1]
    y = int(cur["year"])
    k = kinds_for(kinds, y)
    kp = kinds_for(kinds, y - 1)

    reg = [{"period": str(int(r["year"])), "value": r["registered"], "status": ""} for r in years]
    sol = [{"period": str(int(r["year"])), "value": r["solved"], "status": ""} for r in years]
    chart_series = [{"name": "Registered", "key": "bg", "points": reg},
                    {"name": "Solved", "key": "ea", "points": sol}]
    title = f"Crimes against people and property registered and solved in Bulgaria, {reg[0]['period']} to {y}"
    legend = ('<span class="key s-bg"></span>Registered <span class="key s-ea"></span>Solved in the same year '
              '<span class="hint">Number of crimes a year.</span>')
    opts = dict(tick_fmt=lambda v: f"{v / 1000:g}k", value_fmt=whole, hover_label=str,
                x_label=lambda p: p if int(p) % 5 == 0 else "")
    chart = (line_chart(chart_series, title, 720, 360, "wide", **opts)
             + line_chart(chart_series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 10 == 0 else ""}))
    ym = meta.get("mvr_yearly", {})

    krows = ""
    for key in KIND_ORDER:
        if key not in k:
            continue
        r, p = k[key], kp.get(key)
        cls = ' class="sub"' if key in SUB else ' class="subsub"' if key in SUBSUB else ""
        krows += (f'<tr{cls}><th scope="row">{e(r["name"])}</th><td>{whole(r["registered"])}</td>'
                  f'<td>{whole(p["registered"]) if p else "n/a"}</td><td>{r["rate"]:,.1f}</td>'
                  f'<td>{pct(r["solved_pct"])}</td></tr>')

    prov = sorted((r for r in provinces if int(r["year"]) == y), key=lambda r: -r["rate"])
    prov_block = ""
    if prov:
        hi, lo = prov[0], prov[-1]
        prov_block = f"""
  <section class="block">
    <h2>Crime rates by province, {y}</h2>
    <p>{e(hi['province'])} had the highest rate of registered crimes against people and property,
    {whole(hi['rate'])} per 100,000 people, and {e(lo['province'])} the lowest, {whole(lo['rate'])}.
    Provinces are listed from the highest rate to the lowest.</p>
    {embed.visual("crime-provinces", PATH, f"Registered crimes by province, {y}", f"""<ol class="ranking">
{province_bars(prov)}
    </ol>""",
                  legend=f"Crimes against people and property per 100,000 people, {y}.",
                  like="crime-registered")}
    <p class="note">Registered crimes against the person and property per 100,000 people, {y}. Crimes
    handled by national police directorates (border police, organized crime) are not assigned to a province.</p>
  </section>"""

    month_block = ""
    if monthly:
        mb = meta.get("mvr_monthly", {})
        month_block_new = so_far_block(monthly, "/crime/", f"MVR, monthly bulletins, retrieved {fmt_date(mb.get('retrieved', ''))}", mb.get("page", ""))
        last = monthly[-13:]
        head = "".join(f'<th scope="col">{n}</th>' for _c, n in MONTH_COLS)
        mrows = "".join(
            f'<tr><th scope="row">{month_label(r["period"])}</th><td>{whole(r["registered"])}</td>'
            f'<td>{r["rate"]:.1f}</td><td>{pct(r["solved_pct"]) if r["solved_pct"] != "" else "n/a"}</td>'
            + "".join(f'<td>{whole(r[c]) if r.get(c) not in ("", None) else "n/a"}</td>' for c, _n in MONTH_COLS)
            + "</tr>" for r in reversed(last))
        mm = meta.get("mvr_monthly", {})
        month_block = month_block_new + f"""
  <section class="block">
    <h2>Month by month</h2>
    <p>The Ministry of Interior's monthly bulletin counts every crime the police registered in the
    month, a wider set than the yearly table of crimes against people and property above. The
    share solved counts only cases cleared in the same month.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">All crimes</th><th scope="col">Per 100,000</th><th scope="col">Solved</th>{head}</tr></thead>
      <tbody>{mrows}</tbody>
    </table></div>
    <p class="download"><a href="/data/crime-mvr-monthly.csv" download>Download all monthly bulletins read so far as CSV</a>. Source: <a href="{e(mm.get('page', ''))}">MVR monthly bulletins</a>.</p>
  </section>"""

    ey = eu_latest(eu)
    hom = eu_ranked(eu, "ICCS0101", ey)
    erows = ""
    for code, name in EU_ROWS:
        rk = eu_ranked(eu, code, ey)
        pos = next((i for i, (g, _v) in enumerate(rk) if g == "BG"), None)
        if pos is None:
            continue
        erows += (f'<tr><th scope="row">{name}</th><td>{rk[pos][1]:,.1f}</td>'
                  f'<td>{pos + 1} of {len(rk)}</td></tr>')
    em = meta["eu"]
    ph = ranks.phrase(hom, "highest")
    bg_h = dict(hom).get("BG")
    eu_text = (f"In {ey}, the police in Bulgaria recorded {bg_h:.2f} intentional homicides per 100,000 people, "
               f"{ph}." if bg_h is not None and ph else "")

    chips = []
    if len(reg) > 1:
        d = viz.pct_change(reg[-1]["value"], reg[-2]["value"])
        chips.append(viz.chip(d, f"{viz.signed(d)}% on {reg[-2]['period']}"))
    if len(reg) > 10:
        d = viz.pct_change(reg[-1]["value"], reg[-11]["value"])
        chips.append(viz.chip(d, f"{viz.signed(d)}% on {reg[-11]['period']}"))
    trend = viz.trend(chips, [p["value"] for p in reg], caption=f"Registered crimes, {reg[0]['period']} to {y}")
    rows = "\n".join(f'<tr><th scope="row">{int(r["year"])}</th><td>{whole(r["registered"])}</td>'
                     f'<td>{whole(r["solved"])}</td><td>{pct(100 * r["solved"] / r["registered"])}</td></tr>'
                     for r in reversed(years))
    mm = meta.get("mvr_monthly", {})
    body = f"""
<article class="indicator">
  {nav.kicker("crime")}
  <h1>Crime in Bulgaria</h1>
  <section class="hero">
    {embed.headline("crime-headline", PATH, "Registered crime in Bulgaria", f"""
      <span class="num">{whole(cur['registered'])}</span>
      <span class="num-label">Crimes against people and property registered by the police, {y}</span>
      {trend}""",
                    like="crime-registered")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Registered and solved crimes since {reg[0]['period']}</h2>
    {embed.block("crime-registered", PATH, title, legend, chart, f"Ministry of Interior, police statistics {y}, retrieved {fmt_date(ym.get('retrieved', ''))}",
                 ym.get("page", ""))}
    <p class="note">A crime counts as solved when the police have identified the person who did it.
    Crimes from earlier years solved later are not included in the solved line.</p>
  </section>

  <section class="block">
    <h2>Kinds of crime, {y}</h2>
    <p>Crimes against people and property registered by the police, with the year before for
    comparison.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Crime</th><th scope="col">{y}</th><th scope="col">{y - 1}</th><th scope="col">Per 100,000, {y}</th><th scope="col">Solved, {y}</th></tr></thead>
      <tbody>{krows}</tbody>
    </table></div>
    <p class="download"><a href="/data/crime-mvr-by-kind.csv" download>Download kinds of crime as CSV</a> &middot; <a href="/data/crime-mvr-by-year.csv" download>Registered and solved since 2000</a> &middot; <a href="/data/crime-mvr-by-province.csv" download>By province</a></p>
  </section>
{prov_block}
{month_block}
  <section class="block">
    <h2>Bulgaria among EU countries, {ey}</h2>
    <p>{e(eu_text)} Countries define and record crimes in different ways, so Eurostat warns that
    the figures say more about each country's trend than about which country is safer. Murder figures
    are the most comparable, because nearly every killing comes to the attention of the police.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Offence</th><th scope="col">Bulgaria, per 100,000</th><th scope="col">Rank, highest first</th></tr></thead>
      <tbody>{erows}</tbody>
    </table></div>
    <h3>Intentional homicide per 100,000 people, {ey}</h3>
    {embed.visual("homicide-eu", PATH, f"Intentional homicide in EU countries, {ey}", f"""<ol class="ranking">
{ranks.bars(hom, lambda v: f"{v:.2f}")}
    </ol>""",
                  legend=f"Police-recorded intentional homicides per 100,000 people, {ey}.",
                  source=f"Eurostat, dataset {em['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=BROWSER.format(em["dataset"]))}
    <p class="note">Police-recorded intentional homicides per 100,000 inhabitants, {ey}.{e(ranks.missing(hom, ey))}</p>
    <p class="download"><a href="/data/crime-eu.csv" download>Download recorded offences for all EU countries as CSV</a></p>
  </section>

{justice.sections(PATH, fmt_date) if justice.available() else ""}
  <section class="block two">
    <div>
      <h2>What registered crime measures</h2>
      <p>These are crimes that were reported to or found by the police and entered in their
      records. Many thefts and assaults are never reported, so the real number is higher. A rise
      can also mean that people report more, or that the police look harder, for example at
      drunk driving.</p>
    </div>
    <div>
      <h2>Why the monthly and yearly totals differ</h2>
      <p>The yearly table used at the top of this page covers crimes against people and their
      property, the measure the Ministry of Interior has published since 2000. The monthly
      bulletin counts all crimes, including drunk driving, drugs and offenses against the state,
      so its totals are higher.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Registered</th><th scope="col">Solved in the same year</th><th scope="col">Share solved</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Ministry of Interior of Bulgaria (MVR), the National Statistical Institute (NSI), and Eurostat, the statistical office of the European Union</dd>
      <dt>Yearly figures</dt><dd>MVR, <a href="{e(ym.get('page', ''))}">yearly police statistics</a>, file <a href="{e(ym.get('url', ''))}">{e(ym.get('url', '').rsplit('/', 1)[-1])}</a>, sheets "Общо състояние" (registered and solved since 2000), "Т1-крим" (by kind) and "Т2-крим" (by province). Retrieved {fmt_date(ym.get('retrieved', ''))}.</dd>
      <dt>Monthly figures</dt><dd>MVR, <a href="{e(mm.get('page', ''))}">monthly bulletin on the state of crime</a>, one PDF a month. Latest: {month_label(mm['latest_period']) if mm.get('latest_period') else 'n/a'}. Retrieved {fmt_date(mm.get('retrieved', ''))}.</dd>
      <dt>EU comparison</dt><dd><a href="{BROWSER.format(em['dataset'])}">{e(em.get('dataset_label') or 'Police-recorded offences by offence category')}</a>, code {e(em['dataset'])}, per hundred thousand inhabitants (P_HTHAB). Updated by Eurostat {fmt_date(em.get('eurostat_updated', ''))}. <a href="{e(em['query_url'])}">API query</a></dd>
      {justice.source_row(fmt_date) if justice.available() else ""}
      <dt>Latest period</dt><dd>{y} (yearly), {month_label(monthly[-1]['period']) if monthly else 'n/a'} (monthly), {ey} (EU)</dd>
    </dl>
    <p>Text is generated from the data by code. The counts, rates and shares solved are as
    published by the Ministry of Interior, NSI and Eurostat; the shares, the changes between years and the
    rankings are our calculation. The ministry's files are in Bulgarian; the names of crimes and
    provinces are our translation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is from the Ministry of
    Interior of Bulgaria, the National Statistical Institute, and &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["registered"], "period": str(y), "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Ministry of Interior (MVR), police statistics {y}",
                          "url": ym.get("page", ""), "retrieved": ym.get("retrieved", meta["retrieved"])}}
    page_title = f"Crime in Bulgaria: {whole(cur['registered'])} crimes against people and property in {y}"
    return page(page_title, lead, PATH, body), summary
