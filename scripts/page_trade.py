"""The trade and investment page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/trade/ (Bulgarian National Bank).
Twelve-month and year-to-date totals, shares and changes are our calculation."""
from __future__ import annotations

import csv
import html
import json

import embed
import eu_trade
import nav
import viz
from chart import line_chart
from common import ROOT, month_name, month_short

DATA_DIR = ROOT / "data" / "trade"
PATH = "/trade-and-investment/"

# Display names for the country codes in BNB's series codes (labels only).
NAMES = {
    "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CY": "Cyprus", "CZ": "Czechia",
    "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "GR": "Greece", "ES": "Spain",
    "FI": "Finland", "FR": "France", "HR": "Croatia", "HU": "Hungary", "IE": "Ireland",
    "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "MT": "Malta",
    "NL": "the Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden",
    "SI": "Slovenia", "SK": "Slovakia", "GB": "United Kingdom", "CH": "Switzerland",
    "NO": "Norway", "IS": "Iceland", "LI": "Liechtenstein", "RU": "Russia", "UA": "Ukraine",
    "TR": "Turkey", "RS": "Serbia", "MK": "North Macedonia", "AL": "Albania",
    "BA": "Bosnia and Herzegovina", "ME": "Montenegro", "XK": "Kosovo", "MD": "Moldova",
    "GE": "Georgia", "AM": "Armenia", "AZ": "Azerbaijan", "KZ": "Kazakhstan", "BY": "Belarus",
    "US": "United States", "CA": "Canada", "BR": "Brazil", "MX": "Mexico", "CN": "China",
    "JP": "Japan", "KR": "South Korea", "IN": "India", "IL": "Israel", "AE": "United Arab Emirates",
    "SA": "Saudi Arabia", "QA": "Qatar", "SG": "Singapore", "HK": "Hong Kong", "TW": "Taiwan",
    "LB": "Lebanon", "SY": "Syria", "EG": "Egypt", "VG": "British Virgin Islands",
    "KY": "Cayman Islands", "BS": "Bahamas", "PA": "Panama", "BZ": "Belize", "SC": "Seychelles",
    "MU": "Mauritius", "MH": "Marshall Islands", "JE": "Jersey", "GG": "Guernsey",
    "IM": "Isle of Man", "GI": "Gibraltar", "LR": "Liberia", "AU": "Australia",
}
EU = {"AT", "BE", "CY", "CZ", "DE", "DK", "EE", "GR", "ES", "FI", "FR", "HR", "HU", "IE", "IT",
      "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
# Region and total codes in BNB's trade and FDI tables, left out of country rankings.
AGGREGATES = {"W1", "B6", "B69", "EEU6", "BC", "A1", "S1", "OC", "U29", "U49", "W19"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def name(code: str) -> str:
    return NAMES.get(code, code)


def bn(v: float) -> str:
    """EUR million -> '€9.2 billion' (sign shown by the caller)."""
    return f"€{abs(v) / 1000:,.1f} billion"


def bn_signed(v: float) -> str:
    return ("−" if v < 0 else "+" if v > 0 else "") + f"€{abs(v) / 1000:,.1f}bn"


def mn(v: float) -> str:
    return ("−" if v < 0 else "") + f"€{abs(v):,.0f} million"


def mn_cell(v: float) -> str:
    return f"{v:,.0f}".replace("-", "−")


def pct(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%"


def _read(name_: str) -> list[dict]:
    with (DATA_DIR / name_).open(newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            if k in ("period", "code"):
                d[k] = v
            elif k == "year":
                d[k] = int(v)
            else:
                d[k] = float(v) if v not in ("", None) else None
        out.append(d)
    return out


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return (_read("balance_of_payments.csv"), _read("fdi_monthly.csv"), _read("fdi_yearly.csv"),
            _read("fdi_stock_by_country.csv"), _read("trade_partners.csv"), meta)


def year_earlier(period: str) -> str:
    y, m = period.split("-")
    return f"{int(y) - 1}-{m}"


def window(rows: list[dict], end: str, n: int = 12) -> list[dict]:
    """The n months ending with end (fewer if the data starts later)."""
    idx = next((i for i, r in enumerate(rows) if r["period"] == end), None)
    return [] if idx is None else rows[max(0, idx - n + 1): idx + 1]


def total(rows: list[dict], key: str) -> float:
    return sum(r[key] for r in rows)


def twelve(rows: list[dict], end: str, key: str) -> float | None:
    w = window(rows, end)
    return total(w, key) if len(w) == 12 else None


def ytd(rows: list[dict], end: str, key: str) -> float:
    y = end[:4]
    return sum(r[key] for r in rows if r["period"][:4] == y and r["period"] <= end)


def rolling(rows: list[dict], key: str, start: str = "") -> list[dict]:
    """12-month rolling totals, one point a month, in EUR billion."""
    out = []
    for i in range(11, len(rows)):
        p = rows[i]["period"]
        if p >= start:
            out.append({"period": p, "value": sum(r[key] for r in rows[i - 11: i + 1]) / 1000, "status": ""})
    return out


def partners(trade: list[dict]) -> tuple[str, dict[str, dict]]:
    """Latest trade month and 12-month exports and imports by partner code ending then."""
    end = max(r["period"] for r in trade if r["code"] == "W1")
    months = sorted({r["period"] for r in trade if r["code"] == "W1" and r["period"] <= end})[-12:]
    sums: dict[str, dict] = {}
    for r in trade:
        if r["period"] in months:
            s = sums.setdefault(r["code"], {"exports": 0.0, "imports": 0.0, "n": 0})
            s["exports"] += r["exports"]
            s["imports"] += r["imports"]
            s["n"] += 1
    return end, {c: s for c, s in sums.items() if s["n"] == len(months)}


def sentences(bop: list[dict], fdi: list[dict]) -> tuple[str, list[str]]:
    cur = bop[-1]["period"]
    prev = year_earlier(cur)
    ca, ca0 = twelve(bop, cur, "current_account"), twelve(bop, prev, "current_account")
    word = "more" if ca < 0 else "less"
    lead = (f"In the 12 months to {month_name(cur)}, Bulgaria paid {bn(ca)} {word} to the rest of "
            f"the world than it received from it for goods, services, income and transfers, according "
            f"to the Bulgarian National Bank (BNB)." if ca < 0 else
            f"In the 12 months to {month_name(cur)}, Bulgaria received {bn(ca)} more from the rest of "
            f"the world than it paid to it for goods, services, income and transfers, according "
            f"to the Bulgarian National Bank (BNB).")
    rest = []
    if ca0 is not None:
        kind0 = "a deficit" if ca0 < 0 else "a surplus"
        rest.append(f"This balance, the current account, was {kind0} of {bn(ca0)} in the 12 months to "
                    f"{month_name(prev)}.")
    gx, gm = twelve(bop, cur, "goods_exports"), twelve(bop, cur, "goods_imports")
    sv = twelve(bop, cur, "services_exports") - twelve(bop, cur, "services_imports")
    tr = twelve(bop, cur, "travel_exports")
    rest.append(f"Bulgaria sold {bn(gx)} worth of goods abroad and bought {bn(gm)}. Services earned "
                f"{bn(sv)} more than they cost, and foreign visitors spent {bn(tr)} in the country.")
    f_cur = fdi[-1]["period"]
    f12, f12_0 = twelve(fdi, f_cur, "total"), twelve(fdi, year_earlier(f_cur), "total")
    if f12 is not None and f12_0 is not None:
        rest.append(f"Foreign companies invested {bn(f12)} in Bulgaria over the 12 months to "
                    f"{month_name(f_cur)}, against {bn(f12_0)} a year earlier.")
    return lead, rest


def _rank_list(rows: list[tuple[str, float]], fmt) -> str:
    top = max(abs(v) for _c, v in rows) or 1
    return "\n".join(
        f'<li><span class="c">{html.escape(name(c))}</span>'
        f'<span class="bar"><i style="width:{100 * max(v, 0) / top:.1f}%"></i></span>'
        f'<span class="v">{fmt(v)}</span></li>' for c, v in rows)


def build(page, fmt_date) -> tuple[str, dict]:
    bop, fdi, years, by_country, trade, meta = load()
    e = html.escape
    cur = bop[-1]["period"]
    prev = year_earlier(cur)
    lead, rest = sentences(bop, fdi)
    ca = twelve(bop, cur, "current_account")
    bm, fm, tm = meta["bop"], meta["fdi"], meta["trade"]

    # Chart 1: goods exports and imports, 12-month totals.
    start = bop[11]["period"]
    gseries = [{"name": "Exports of goods", "key": "bg", "points": rolling(bop, "goods_exports")},
               {"name": "Imports of goods", "key": "ea", "points": rolling(bop, "goods_imports")}]
    gtitle = f"Bulgaria's exports and imports of goods, 12-month totals, {month_short(start)} to {month_short(cur)}"
    opts = dict(tick_fmt=lambda t: f"€{t:g}bn", value_fmt=lambda v: f"€{v:,.1f} bn",
                x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else None)
    gchart = (line_chart(gseries, gtitle, 720, 360, "wide", **opts)
              + line_chart(gseries, gtitle, 360, 300, "narrow",
                           **{**opts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 8 == 0 else None}))

    # Current account parts: 12 months, now and a year earlier.
    parts = [("Goods", lambda w: total(w, "goods_exports") - total(w, "goods_imports")),
             ("Services", lambda w: total(w, "services_exports") - total(w, "services_imports")),
             ("of which travel (tourism)", lambda w: total(w, "travel_exports") - total(w, "travel_imports")),
             ("Primary income (wages, profits, interest)", lambda w: total(w, "primary_income")),
             ("Secondary income (transfers, remittances)", lambda w: total(w, "secondary_income")),
             ("Current account", lambda w: total(w, "current_account"))]
    w_now, w_old = window(bop, cur), window(bop, prev)
    prow = "\n".join(
        f'<tr{" class=\"total\"" if lab == "Current account" else ""}><th scope="row">{e(lab)}</th>'
        f'<td>{mn_cell(fn(w_old)) if len(w_old) == 12 else "n/a"}</td><td>{mn_cell(fn(w_now))}</td></tr>'
        for lab, fn in parts)
    pi = twelve(bop, cur, "primary_income")
    ytd_now, ytd_old = ytd(bop, cur, "current_account"), ytd(bop, prev, "current_account")

    # FDI: 12-month rolling inflows chart and yearly table.
    f_cur = fdi[-1]["period"]
    fseries = [{"name": "Investment", "key": "bg",
                "points": rolling(fdi, "total")}]
    ftitle = f"Foreign direct investment in Bulgaria, 12-month totals, {month_short(fdi[11]['period'])} to {month_short(f_cur)}"
    fopts = {**opts, "value_fmt": lambda v: f"€{v:,.2f} bn"}
    fchart = (line_chart(fseries, ftitle, 720, 340, "wide", **fopts)
              + line_chart(fseries, ftitle, 360, 280, "narrow",
                           **{**fopts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 8 == 0 else None}))
    f_ytd, f_ytd0 = ytd(fdi, f_cur, "total"), ytd(fdi, year_earlier(f_cur), "total")
    f_last = fdi[-1]
    fy = [y for y in years if y["flow_total"] is not None]
    reinv_share = ""
    ly = fy[-1] if fy else None
    if ly and ly["flow_total"] > 0 and ly["flow_reinvested"] > 0:
        if ly["flow_reinvested"] <= ly["flow_total"]:
            reinv_share = (f" In {ly['year']}, profits that foreign-owned companies kept in Bulgaria and put "
                           f"back into their business made up {bn(ly['flow_reinvested'])} of the "
                           f"{bn(ly['flow_total'])} invested.")
        else:
            out = [f"{bn(-v)} in {what}" for v, what in ((ly["flow_debt"], "loans"), (ly["flow_equity"], "equity"))
                   if v is not None and v < 0]
            reinv_share = (f" In {ly['year']}, profits that foreign-owned companies kept in Bulgaria and put "
                           f"back into their business came to {bn(ly['flow_reinvested'])}, more than the "
                           f"{bn(ly['flow_total'])} total"
                           + (f", because owners also took out {' and '.join(out)}." if out else "."))
    yrows = "\n".join(
        f'<tr><th scope="row">{y["year"]}</th><td>{mn_cell(y["flow_total"])}</td>'
        f'<td>{mn_cell(y["flow_equity"])}</td><td>{mn_cell(y["flow_reinvested"])}</td>'
        f'<td>{mn_cell(y["flow_debt"])}</td>'
        f'<td>{mn_cell(y["stock_total"]) if y["stock_total"] is not None else "n/a"}</td></tr>'
        for y in reversed(fy))

    # FDI stock by investor country, latest year.
    sy = max(r["year"] for r in by_country if r["code"] == "W1")
    world = next(r["value"] for r in by_country if r["year"] == sy and r["code"] == "W1")
    ranked = sorted(((r["code"], r["value"]) for r in by_country
                     if r["year"] == sy and r["code"] not in AGGREGATES and r["value"] is not None),
                    key=lambda cv: -cv[1])[:10]
    eu_stock = sum(v for c, v in ((r["code"], r["value"]) for r in by_country if r["year"] == sy)
                   if c in EU and v is not None)
    top3 = [name(c) for c, _v in ranked[:3]]
    top_txt = ", ".join(top3[:-1]) + " and " + top3[-1]
    stock_block = f"""
  <section class="block">
    <h2>Who owns foreign investment in Bulgaria, end of {sy}</h2>
    <p>At the end of {sy}, foreign investors held {bn(world)} of direct investment in Bulgaria.
    The largest amounts were registered to investors from {e(top_txt)}. Companies from EU countries
    held {pct(eu_stock, world)} of the total. BNB records the country of the immediate investor, so money
    routed through holding companies in the Netherlands, Austria or Cyprus shows up under those countries
    even when the owner is elsewhere.</p>
    {embed.visual("fdi-by-country", PATH, f"Who owns foreign investment in Bulgaria, end of {sy}", f"""<ol class="ranking">
{_rank_list(ranked, lambda v: bn(v).replace(" billion", " bn"))}
    </ol>""",
                  legend="Stock of foreign direct investment by country of the immediate investor, the ten largest.",
                  like="trade-fdi")}
    <p class="note">Stock of foreign direct investment in Bulgaria by country of the immediate investor,
    the ten largest, EUR billion.</p>
  </section>"""

    # Trade partners, last 12 months.
    t_end, sums = partners(trade)
    t_start = sorted({r["period"] for r in trade if r["code"] == "W1" and r["period"] <= t_end})[-12]
    tw = sums["W1"]
    countries = {c: s for c, s in sums.items() if c not in AGGREGATES}
    top_x = sorted(countries.items(), key=lambda cs: -cs[1]["exports"])[:10]
    top_m = sorted(countries.items(), key=lambda cs: -cs[1]["imports"])[:10]
    eu_x = sums.get("B6", {}).get("exports")
    eu_m = sums.get("B6", {}).get("imports")
    eu_txt = (f" The EU took {pct(eu_x, tw['exports'])} of Bulgaria's exports and supplied "
              f"{pct(eu_m, tw['imports'])} of its imports." if eu_x and eu_m else "")
    surplus = max(countries.items(), key=lambda cs: cs[1]["exports"] - cs[1]["imports"])
    deficit = min(countries.items(), key=lambda cs: cs[1]["exports"] - cs[1]["imports"])
    trow = lambda rows, k: "\n".join(  # noqa: E731
        f'<tr><th scope="row">{e(name(c))}</th><td>{mn_cell(s[k])}</td><td>{pct(s[k], tw[k])}</td></tr>'
        for c, s in rows)
    trade_block = f"""
  <section class="block">
    <h2>Main trading partners, {month_short(t_start)} to {month_short(t_end)}</h2>
    <p>Over these 12 months, {e(name(top_x[0][0]))} bought the most Bulgarian goods, {mn(top_x[0][1]['exports'])}
    worth, and {e(name(top_m[0][0]))} sold the most to Bulgaria, {mn(top_m[0][1]['imports'])} worth.{eu_txt}
    Bulgaria's largest trade surplus was with {e(name(surplus[0]))}
    ({mn(surplus[1]['exports'] - surplus[1]['imports'])}) and its largest deficit with
    {e(name(deficit[0]))} ({mn(deficit[1]['exports'] - deficit[1]['imports'])}).</p>
    <div class="two">
    <div class="table-wrap">
    <table>
      <caption>Top 10 export markets</caption>
      <thead><tr><th scope="col">Country</th><th scope="col">Exports, € million</th><th scope="col">Share</th></tr></thead>
      <tbody>
{trow(top_x, "exports")}
      </tbody>
    </table>
    </div>
    <div class="table-wrap">
    <table>
      <caption>Top 10 suppliers</caption>
      <thead><tr><th scope="col">Country</th><th scope="col">Imports, € million</th><th scope="col">Share</th></tr></thead>
      <tbody>
{trow(top_m, "imports")}
      </tbody>
    </table>
    </div>
    </div>
    <p class="note">Goods only, as registered by customs and the Intrastat survey and published by BNB.
    Imports are valued including transport and insurance to the border (CIF), so these totals differ
    from the goods figures in the balance of payments above. BNB lists about 50 main partners.</p>
  </section>"""

    # Month by month, last 24 months.
    fdi_by = {r["period"]: r for r in fdi}
    mrows = "\n".join(
        f'<tr><th scope="row">{month_short(r["period"])}</th><td>{mn_cell(r["current_account"])}</td>'
        f'<td>{mn_cell(r["goods_exports"])}</td><td>{mn_cell(r["goods_imports"])}</td>'
        f'<td>{mn_cell(r["services_exports"] - r["services_imports"])}</td>'
        f'<td>{mn_cell(fdi_by[r["period"]]["total"]) if r["period"] in fdi_by else "n/a"}</td></tr>'
        for r in reversed(bop[-24:]))

    def us_date(s: str) -> str:  # '19 January 2027' -> 'January 19, 2027'
        d, m, y = s.split()
        return f"{m} {int(d)}, {y}"
    revised = f" With this release BNB revised its figures for {e(bm['revised'])}." if bm.get("revised") else ""
    next_rel = (f" The next release, with figures for the following month, is due on {e(us_date(bm['next_release']))}."
                if bm.get("next_release") else "")
    ca_vals = [p["value"] for p in rolling(bop, "current_account")][-36:]
    _trend = viz.trend([viz.chip(ca / 1000 - twelve(bop, prev, "current_account") / 1000,
                                 f"{bn_signed(ca - twelve(bop, prev, 'current_account'))} on a year earlier")]
                       if twelve(bop, prev, "current_account") is not None else [],
                       ca_vals, caption="Current account, 12-month total, last three years")
    body = f"""
<article class="indicator">
  {nav.kicker("trade")}
  <h1>Trade and investment: Bulgaria and the rest of the world</h1>
  <section class="hero">
    {embed.headline("trade-and-investment-headline", PATH, "Bulgaria's current account balance", f"""
      <span class="num num-long" style="white-space:nowrap">{bn_signed(ca)}</span>
      <span class="num-label">Current account balance, 12 months to {month_name(cur)}</span>
      {_trend}""",
                    like="trade-goods")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Exports and imports of goods since {start[:4]}</h2>
    {embed.block("trade-goods", PATH, gtitle,
                 '<span class="key s-bg"></span>Exports <span class="key s-ea"></span>Imports '
                 '<span class="hint">Sum of the last 12 months, EUR billion.</span>',
                 gchart, f"Bulgarian National Bank (BNB), balance of payments ({bm['file']}), retrieved {fmt_date(meta['retrieved'])}",
                 bm["page"])}
  </section>

  <section class="block">
    <h2>What makes up the current account</h2>
    <p>The current account adds up trade in goods and services, income such as wages, profits and
    interest, and transfers such as money sent home by people working abroad. A minus sign means more
    money went out of Bulgaria than came in. From January to {month_name(cur).split()[0]} {cur[:4]} the
    current account came to {mn(ytd_now)}, against {mn(ytd_old)} in the same months of {prev[:4]}.
    Primary income was {mn(pi)} over the last 12 months, mostly profits earned by foreign-owned
    companies in Bulgaria.</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">EUR million, 12 months to</th><th scope="col">{month_short(prev)}</th><th scope="col">{month_short(cur)}</th></tr></thead>
      <tbody>
{prow}
      </tbody>
    </table>
    </div>
  </section>

  <section class="block">
    <h2>Foreign direct investment in Bulgaria</h2>
    <p>In {month_name(f_cur)}, foreign direct investment in Bulgaria came to {mn(f_last['total'])}.
    From January to {month_name(f_cur).split()[0]} it added up to {mn(f_ytd)}, against {mn(f_ytd0)}
    in the same months of {int(f_cur[:4]) - 1}.{reinv_share}</p>
    {embed.block("trade-fdi", PATH, ftitle,
                 '<span class="key s-bg"></span>Foreign direct investment in Bulgaria '
                 '<span class="hint">Sum of the last 12 months, EUR billion.</span>',
                 fchart, f"Bulgarian National Bank (BNB), foreign direct investment in Bulgaria, retrieved {fmt_date(meta['retrieved'])}",
                 fm["page"])}
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Invested, € million</th><th scope="col">New equity</th><th scope="col">Reinvested profits</th><th scope="col">Loans from owners</th><th scope="col">Total held at year end</th></tr></thead>
      <tbody>
{yrows}
      </tbody>
    </table>
    </div>
    <p class="note">Directional principle: investment by foreign owners in companies in Bulgaria, minus
    what they take out. Loans from owners can be negative when companies repay them.</p>
  </section>
{stock_block}
{trade_block}

{eu_trade.section("/trade-and-investment/", fmt_date) if eu_trade.available() else ""}

  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Current account, € million</th><th scope="col">Goods exports</th><th scope="col">Goods imports</th><th scope="col">Services balance</th><th scope="col">Foreign direct investment</th></tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/balance-of-payments.csv" download>Download the balance of payments as CSV</a> &middot; <a href="/data/fdi-monthly.csv" download>investment by month</a> &middot; <a href="/data/fdi-yearly.csv" download>by year</a> &middot; <a href="/data/fdi-by-country.csv" download>by country</a> &middot; <a href="/data/trade-partners.csv" download>trade by partner</a></p>
  </section>

  <section class="block two">
    <div>
      <h2>Why recent months can change</h2>
      <p>BNB calls its monthly balance of payments figures preliminary. Each month it revises the
      months before, and figures for the last two years change again when annual company reports and
      NSI's yearly data come in.{revised}{next_rel}</p>
    </div>
    <div>
      <h2>Two ways of counting investment</h2>
      <p>The balance of payments counts direct investment by whether money is owed to or by
      Bulgaria (the asset and liability principle). The figures in the investment section follow
      the directional principle, which looks at who owns whom, so they differ a little. For a
      reader asking how much foreign owners put into Bulgarian companies, the directional figure
      is the one to use.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Bulgarian National Bank (BNB), statistics, external sector</dd>
      <dt>Balance of payments</dt><dd><a href="{e(bm['page'])}">{e(bm['title'])}</a>, file <a href="{e(bm['url'])}">{e(bm['file'])}</a>, EUR million. <a href="{e(bm['press'])}">BNB press releases</a>.{f" Data as of {e(us_date(bm['as_of']))}." if bm.get('as_of') else ""}</dd>
      <dt>Foreign direct investment</dt><dd><a href="{e(fm['page'])}">{e(fm['title'])}</a>: monthly and yearly flows by kind of investment, yearly stock by kind and by country of the investor, from the BNB statistical database.</dd>
      <dt>Trade partners</dt><dd><a href="{e(tm['page'])}">Exports</a> and <a href="{e(tm['imports_page'])}">imports</a> by main trading partner, monthly, BNB statistical database.</dd>
      {eu_trade.source_row(fmt_date) if eu_trade.available() else ""}
      <dt>Latest month</dt><dd>Balance of payments and investment {month_name(cur)}, trade by partner {month_name(t_end)}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Monthly values are those published by BNB; the
    12-month and year-to-date totals, the shares and the rankings are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The data is from the Bulgarian National Bank.</p>
  </section>
</article>
"""
    summary = {"value": ca, "period": cur, "status": "", "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Bulgarian National Bank (BNB), balance of payments ({bm['file']})",
                          "url": bm["page"], "retrieved": meta["retrieved"]}}
    page_title = f"Trade and investment: Bulgaria's current account {bn_signed(ca)} in the year to {month_short(cur)}"
    return page(page_title, lead, PATH, body), summary
