"""The shopping basket page (/shopping-basket/). build_site passes in its shared page() wrapper."""
from __future__ import annotations

import nav

import csv
import html

import viz
import json
from datetime import date

import page_nsi
from common import ROOT, month_name, month_short
from chart import line_chart
import embed
from eurostat import load_csv
from kzp import BASKET
from text_templates import fmt_pct
import text_basket as tb

DATA_DIR = ROOT / "data" / "basket"
CHART_MONTHS = 60
TABLE_DAYS = 14
FOOD_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"
# What KZP's product group is called, in English, for the method table.
GROUP_LABEL = {
    1: "White bread, 500 g to 1 kg", 40: "Flour type 500, 1 kg", 35: "Pearl rice, 1 kg",
    33: "Beans, packed, 1 kg", 38: "White sugar, 1 kg", 42: "Sunflower oil, 1 liter",
    6: "Fresh milk 2% to 3.6% fat, 1 liter", 7: "Yogurt 2% to 3.6% fat, 370 g to 500 g tubs",
    8: "Cow's milk white cheese, loose, 1 kg", 31: "Eggs size M, 6 to 10, barn hens",
    15: "Fresh chilled whole chicken, 1 kg", 25: "Minced meat mix 60/40, loose, 1 kg",
    61: "Potatoes, loose, 1 kg", 55: "Onions, loose, 1 kg", 54: "Red tomatoes, loose, 1 kg",
    53: "Apples, loose, 1 kg", 52: "Bananas, 1 kg",
}
HOW = {"fixed": "price as filed", "loose": "price per kg as filed",
       "weight": "converted to per kg from the pack size in the name",
       "count": "converted to 10 eggs from the count in the name"}


def available() -> bool:
    return (DATA_DIR / "archives.csv").exists() and (DATA_DIR / "meta.json").exists()


def load():
    with (DATA_DIR / "archives.csv").open(newline="") as f:
        days = [{**r, "total": float(r["total"])} for r in csv.DictReader(f) if r["total"]]
    with (DATA_DIR / "basket_daily.csv").open(newline="") as f:
        daily = list(csv.DictReader(f))
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    food = load_csv(DATA_DIR / "hicp_food_annual_rate.csv")
    fpath = DATA_DIR / "food_meta.json"
    fmeta = json.loads(fpath.read_text()) if fpath.exists() else None
    by = {}
    for r in food:
        by.setdefault(r["geo"], []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return days, daily, meta, by, fmeta


ORDINAL = {1: "highest", 2: "second highest", 3: "third highest", 4: "fourth highest", 5: "fifth highest"}


def spending_block(fmt_date) -> tuple[str, str]:
    """Household food spending per person and as a share of the budget (Eurostat nama_10_cp18).
    Returns (block html, source <dt>/<dd> html); empty strings if the data is missing."""
    path, mpath = DATA_DIR / "food_spending.csv", DATA_DIR / "food_spending_meta.json"
    if not (path.exists() and mpath.exists()):
        return "", ""
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    meta = json.loads(mpath.read_text())
    bg = [r for r in rows if r["geo"] == "BG"]
    eu = {r["period"]: r for r in rows if r["geo"] == "EU27_2020"}
    if not bg or bg[-1]["period"] not in eu:
        return "", ""
    b = bg[-1]
    y = b["period"]
    u = eu[y]
    shares = sorted((float(r["share"]) for r in rows
                     if r["period"] == y and r["geo"] != "EU27_2020" and r["share"]), reverse=True)
    eur = lambda v: f"&euro;{float(v):,.0f}"  # noqa: E731
    month = lambda v: f"&euro;{float(v) / 12:,.0f}"  # noqa: E731
    share_txt = f"{float(b['share']):.1f}%"
    rank = ""
    if b["share"] and shares:
        n = 1 + sum(1 for v in shares if v > float(b["share"]))
        if n in ORDINAL:
            rank = f", the {ORDINAL[n]} share in the EU,"
    later = max(eu)
    later_txt = ""
    if later > y:
        later_txt = (f" For {later}, Eurostat puts the EU average at {eur(eu[later]['eur_person'])} a person, "
                     f"or {month(eu[later]['eur_person'])} a month. Bulgaria's figure for {later} is not "
                     f"published yet.")
    gap = float(u["eur_person"]) - float(b["eur_person"])
    block = f"""  <section class="block food-spending">
    <h2>How much of the budget goes on food</h2>
    <p>In {y}, the latest year with figures for Bulgaria, households spent {eur(b['eur_person'])} per
    person on food and non-alcoholic drinks, about {month(b['eur_person'])} a month. The EU average was
    {eur(u['eur_person'])}, about {month(u['eur_person'])} a month, so Bulgarians spent about
    {month(gap)} a month less. Yet food took {share_txt} of all household spending in Bulgaria{rank}
    against {float(u['share']):.1f}% across the EU.{later_txt}</p>
    <p class="note">Monthly figures are the annual figures divided by 12. Amounts in euros do not
    allow for lower prices in Bulgaria. Source: Eurostat, household final consumption expenditure
    (national accounts), dataset {meta['dataset']}.</p>
  </section>
"""
    src = (f"<dt>Food spending</dt><dd><a href=\"https://ec.europa.eu/eurostat/databrowser/view/"
           f"{meta['dataset']}/default/table?lang=en\">Household final consumption expenditure by purpose "
           f"(COICOP 2018)</a>, Eurostat, code {meta['dataset']}, category CP01. The share is CP01 "
           f"divided by total spending, both at current prices. Retrieved {fmt_date(meta['retrieved'])}.</dd>")
    return block, src


def items_on(daily: list[dict], d: str) -> dict:
    return {r["item"]: r for r in daily if r["date"] == d}


def week_before(d: str) -> str:
    return date.fromordinal(date.fromisoformat(d).toordinal() - 7).isoformat()


def build(page, fmt_date) -> tuple[str, dict]:
    days, daily, meta, food, fmeta = load()
    e = html.escape
    cur = days[-1]
    d = cur["date"]
    today = items_on(daily, d)
    wk = week_before(d)
    before = items_on(daily, wk) if any(r["date"] == wk for r in days) else {}

    spend_block, spend_source = spending_block(fmt_date)
    bg_f, ea_f, eu_f = food.get("BG", []), food.get("EA", []), food.get("EU27_2020", [])
    fcur = bg_f[-1] if bg_f else None
    at = lambda s: next((r for r in s if fcur and r["period"] == fcur["period"]), None)  # noqa: E731

    lead = tb.headline_sentence(cur["total"], len(BASKET), d)
    paras = [lead + " " + tb.change_sentence(days),
             "Each price is the middle price tag among all the shops that reported that product "
             "to the Commission for Consumer Protection that day, so half the shops charged more "
             "and half charged less. Your own bill depends on where you shop and which brands "
             "you pick.",
             tb.food_inflation_sentence(fcur, at(ea_f), at(eu_f))]
    paras = [x.strip() for x in paras if x.strip()]

    def chg(item_id):
        if not before or not before.get(item_id) or not before[item_id]["value"]:
            return ""
        diff = float(today[item_id]["value"]) - float(before[item_id]["value"])
        if abs(diff) < 0.005:
            return "<td>€0.00</td>"
        return f"<td>{'+' if diff > 0 else '−'}{tb.eur(abs(diff))}</td>"

    week_col = bool(before)
    rows = "\n".join(
        f'<tr><th scope="row">{e(b["name"])}</th><td>{e(b["unit"])}</td>'
        f'<td>{tb.eur(float(today[b["id"]]["value"]))}</td>{chg(b["id"]) if week_col else ""}'
        f'<td class="tags">{int(today[b["id"]]["listings"]):,}</td></tr>'
        for b in BASKET)
    week_head = '<th scope="col">Change in a week</th>' if week_col else ""

    # Daily basket total since tracking started.
    if len(days) >= 2:
        pts = [{"period": r["date"], "value": r["total"], "status": ""} for r in days]
        step = max(1, len(pts) // 6)
        labelled = {r["period"] for r in pts[::-1][::step]}
        series = [{"name": "Basket", "key": "bg", "points": pts}]
        title = f"Cost of the staple basket, {tb.day(days[0]['date'])} to {tb.day(d)}"
        opts = dict(tick_fmt=lambda v: f"€{v:g}", value_fmt=tb.eur, floor_zero=False,
                    x_label=lambda p: tb.day_short(p) if p in labelled else None,
                    hover_label=tb.day_short)
        daily_chart = (line_chart(series, title, 720, 300, "wide", **opts)
                       + line_chart(series, title, 360, 260, "narrow", **opts))
        daily_block = f"""
  <section class="block">
    <h2>The basket day by day since we started tracking</h2>
    {embed.block("shopping-basket", "/shopping-basket/", title,
                 f"""<span class="key s-bg"></span>Basket total <span class="hint">Sum of the {len(BASKET)} typical prices, in euros. KZP keeps only the last two weeks of files, so the history here begins on {tb.day(days[0]['date'])} and grows by one day at a time. The scale does not start at zero, so small changes look larger than they are.</span>""",
                 daily_chart, f"Commission for Consumer Protection (KZP), Kolko struva open data, retrieved {fmt_date(meta['retrieved'])}",
                 meta["listing_url"])}
  </section>"""
    else:
        daily_block = ""

    # Food inflation, Bulgaria and euro area.
    if fcur:
        start = bg_f[-CHART_MONTHS]["period"] if len(bg_f) >= CHART_MONTHS else bg_f[0]["period"]
        fs = [{"name": "Bulgaria", "key": "bg", "points": [r for r in bg_f if r["period"] >= start]},
              {"name": "Euro area", "key": "ea", "points": [r for r in ea_f if r["period"] >= start]}]
        ftitle = f"Annual food price inflation, Bulgaria and euro area, {month_name(start)} to {month_name(fcur['period'])}"
        fchart = line_chart(fs, ftitle, 720, 360, "wide", gap=("bg", "ea")) + line_chart(fs, ftitle, 360, 300, "narrow", gap=("bg", "ea"))
        food_block = f"""
  <section class="block">
    <h2>Five years of food price inflation compared with the euro area</h2>
    {embed.block("food-inflation", "/shopping-basket/", ftitle,
                 f"""<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Euro area """ + viz.GAP_KEYS + f"""<span class="hint">Food and non-alcoholic drinks, annual rate of change, %. A hollow dot marks a flash estimate.</span>""",
                 fchart, f"Eurostat, dataset {fmeta['dataset']} (CP01), retrieved {fmt_date(fmeta['retrieved'])}",
                 FOOD_BROWSER)}
  </section>"""
        fidx = {g: {r["period"]: r for r in s} for g, s in food.items()}

        def fcell(g, p):
            r = fidx.get(g, {}).get(p)
            return f"<td>{fmt_pct(r['value'])}</td>" if r else '<td class="na">n/a</td>'
        frows = "\n".join(
            f'<tr><th scope="row">{month_short(r["period"])}</th>{fcell("BG", r["period"])}'
            f'{fcell("EA", r["period"])}{fcell("EU27_2020", r["period"])}</tr>'
            for r in reversed(bg_f[-12:]))
        food_table = f"""
    <h3>Food price inflation, last twelve months</h3>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria</th><th scope="col">Euro area</th><th scope="col">EU</th></tr></thead>
      <tbody>
{frows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/food-inflation-hicp.csv" download>Download food inflation for all EU countries as CSV</a></p>"""
        food_source = f"""
      <dt>Food inflation</dt><dd>Eurostat, <a href="{FOOD_BROWSER}">{e(fmeta.get('dataset_label') or 'HICP, monthly data')}</a>, code {e(fmeta['dataset'])}, category CP01 food and non-alcoholic beverages, annual rate of change (RCH_A). Latest period {month_name(fcur['period'])}. Updated by Eurostat {fmt_date(fmeta.get('eurostat_updated', ''))}. Retrieved {fmt_date(fmeta['retrieved'])}, <a href="{e(fmeta['query_url'])}">API query</a>.</dd>""" if fmeta else ""
    else:
        food_block = food_table = food_source = ""

    method_rows = "\n".join(
        f'<tr><th scope="row">{e(b["name"])}</th><td>{b["group"]}</td><td>{e(GROUP_LABEL[b["group"]])}</td>'
        f'<td>{HOW[b["kind"]]}</td></tr>' for b in BASKET)

    _chips = []
    _wk = next((r for r in days if r["date"] == wk), None)
    if _wk:
        _d = cur["total"] - _wk["total"]
        _chips.append(viz.chip(_d, f"{viz.signed_eur(_d)} on a week earlier", 2))
    _trend = viz.trend(_chips, [r["total"] for r in days[-60:]],
                       caption=f"Daily, {tb.day(days[-60:][0]['date'])} to {tb.day(d)}")
    body = f"""
<article class="indicator">
  {nav.kicker("basket")}
  <h1>The daily shopping basket</h1>
  <section class="hero">
    {embed.headline("shopping-basket-headline", "/shopping-basket/", "The daily shopping basket in Bulgaria", f"""
      <span class="num">{tb.eur(cur['total'])}</span>
      <span class="num-label">Typical cost of {len(BASKET)} staple foods, shop prices filed on {tb.day(d)}</span>
      {_trend}""",
                    source=f"Commission for Consumer Protection (KZP), Kolko struva open data, retrieved {fmt_date(meta['retrieved'])}", source_url=meta["listing_url"])}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>What each item cost on {tb.day(d)}</h2>
    <div class="table-wrap">
    <table class="basket">
      <thead><tr><th scope="col">Item</th><th scope="col">Amount</th><th scope="col">Typical price</th>{week_head}<th scope="col" class="tags">Price tags counted</th></tr></thead>
      <tbody>
{rows}
      </tbody>
      <tfoot><tr><th scope="row">Basket total</th><td></td><td>{tb.eur(cur['total'])}</td>{'<td></td>' if week_col else ''}<td class="tags"></td></tr></tfoot>
    </table>
    </div>
    <p class="note">Regular shelf prices, before promotions. A price tag is one product in one shop,
    so a shop that sells five brands of milk adds five tags.</p>
    <p class="download"><a href="/data/shopping-basket-daily.csv" download>Download every day as CSV</a> (from {tb.day(days[0]['date'])})</p>
  </section>
{daily_block}
  <section class="block two">
    <div>
      <h2>Where the shop prices come from</h2>
      <p>Under the rules adopted for Bulgaria's switch to the euro, retailers report the daily
      prices of 101 groups of everyday products to the Commission for Consumer Protection (KZP).
      KZP shows them on its Kolko struva ("How much does it cost") portal, which opened in the
      autumn of 2025, and publishes the full daily files as open data. The file dated
      {tb.day(d)} came from {cur['files']} companies with {int(cur['stores']):,} shops between
      them, most of them supermarket and grocery chains. Open-air markets are not in the files,
      so the prices mostly reflect what chains charge.</p>
    </div>
    <div>
      <h2>Why this is not the inflation rate</h2>
      <p>The basket follows a short list of staples, priced at whatever is on the shelves each
      day, and it starts in late 2026. The food inflation figures below come from Eurostat's
      harmonized index, which follows the same products in the same shops over time, covers all
      foods and is measured the same way in every EU country. Use the basket to see what things
      cost now, and the inflation rate to see how fast food prices are rising.</p>
    </div>
  </section>
  <aside class="block other-basket">
    <h2>A trade union's basket, for comparison</h2>
    <p>The Confederation of Independent Trade Unions (CITUB) prices its own "small consumer basket"
    of 20 foods and a liter of petrol in more than 600 shops once a month. It put the basket at
    &euro;62.45 in November 2026, 8.3% more than a year earlier. Its list, shops and method differ
    from ours, so the two totals cannot be compared directly. We checked the union's figures against
    official data <a href="/articles/food-prices-markups-bulgaria/">in an analysis on December 15, 2026</a>.</p>
    <p class="note">CITUB's figure as published by the union on December 14, 2026
    (<a href="https://docs.google.com/presentation/d/1bdMX6_kh_sdTyUTlFmkJzLgb6vrm2OV5/edit">presentation</a>).
    We do not update it.</p>
  </aside>
{spend_block}{food_block}
  <section class="block">
{food_table}
  </section>

{page_nsi.basket_section(fmt_date)}  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Shop prices</dt><dd>Commission for Consumer Protection (KZP), <a href="{e(meta['listing_url'])}">Kolko struva open data</a>, daily archive dated {tb.day(d)} (<a href="{e(meta.get('latest_archive_url') or meta['listing_url'])}">ZIP file</a>). Retrieved {fmt_date(meta['retrieved'])}.</dd>{food_source}{spend_source}
    </dl>
    <p>For each item we take every price tag that retailers filed under the matching KZP product
    group, leave out online shops and count each product in each shop once. Some products are
    filed under the wrong group, such as a 2-liter bottle among the 1-liter milks or a 10 kg sack
    among loose potatoes, so rows whose name shows a pack size outside the group's definition are
    dropped, as are sweet potatoes and cherry tomatoes. Where a group allows a range of pack
    sizes, the price is converted to a common amount. The typical price is the median of what
    remains.</p>
    <div class="table-wrap">
    <table class="text-3 text-4 method">
      <thead><tr><th scope="col">Item</th><th scope="col">KZP group</th><th scope="col">Group as KZP defines it</th><th scope="col">Price used</th></tr></thead>
      <tbody>
{method_rows}
      </tbody>
    </table>
    </div>
    <p>Text is generated from the data by code. If a day's file is incomplete or a price moves
    by an implausible amount, that day is held back and checked by hand before anything is
    published.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The shop price data is published by the
    Commission for Consumer Protection on kolkostruva.bg. Food inflation data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["total"], "date": d, "n": len(BASKET), "lead": lead, "paras": paras,
               "source": {"label": f"{meta['institution']}, {meta['portal']} open data",
                          "url": meta["listing_url"], "retrieved": meta["retrieved"]}}
    page_title = f"Shopping basket in Bulgaria: {tb.eur(cur['total'])} on {tb.day(d)}"
    return page(page_title, lead, "/shopping-basket/", body), summary
