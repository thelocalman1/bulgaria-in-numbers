"""Analysis article: CITUB's November 2026 food price survey set against official data.

Official figures come from files written once by fetch_food_markups.py into
data/analysis/food-prices/ (Eurostat HICP and price level indices, NSI EKATTE, KZP shop
prices by place), from the fuel and inflation data already in the repository, and from a few
official figures copied by hand below, each with its source. The union's own figures are in
citub_claims.csv and in the constants below; the page always attributes them to CITUB.
"""
from __future__ import annotations

import csv
import html
import json
from datetime import date

from common import ROOT, month_name
import embed
import seo
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY

SLUG = "food-prices-markups-bulgaria"
CHART_SLUG = "analysis-food-prices-citub-vs-hicp"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-15"
DIR = ROOT / "data" / "analysis" / "food-prices"
CLAIMS = DIR / "citub_claims.csv"
HICP_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"
PLI_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_ppp_ind_1/default/table?lang=en"

# Novinite's article on the same survey. Fill in the address once it is published; the
# sentence that links it appears only when this is set. (One Novinite link in the text.)
NOVINITE_URL = "https://www.novinite.com/articles/242072/Bulgaria%27s+Essential+Goods+Basket+Rises+8.3+in+a+Year"

# News reports and the union's own release.
CITUB_RELEASE = "https://knsb-bg.org/index.php/2026/12/14/pkf-2/"
# CITUB's presentation of its November 2026 survey (Google Slides); the source of every CITUB
# figure in citub_claims.csv, citub_regional.csv and citub_markups.csv.
CITUB_SLIDES = "https://docs.google.com/presentation/d/1bdMX6_kh_sdTyUTlFmkJzLgb6vrm2OV5/edit"
BTA_BASKET = ("https://www.bta.bg/en/news/economy/1266833-small-consumer-basket-reaches-eur-62-45-in-"
              "november-confederation-of-independen")
NEWSBG = "https://news.bg/society/62-45-evro-dostiga-stoynostta-na-malkata-potrebitelska-koshnitsa-prez-noemvri.html"
BURGASMEDIA = "https://burgasmedia.com/news/hlyabat-poskapna-s-7-8-za-godina-gazat-vdigna-cenata-mu-s-blizo-32-2?lang=en"
SOFIAGLOBE_GAS = "https://sofiaglobe.com/2026/11/02/bulgaria-utilities-regulator-raises-gas-prices-by-32-5-for-november-2026/"

# CITUB's figures used in the text (as reported on December 14, 2026).
CITUB_BASKET_EUR = 62.45
CITUB_BASKET_OCT_EUR = 62.28
CITUB_SHOPS = "more than 600 small and large shops in 81 municipalities"
CITUB_SURVEY = "November 3 to 7"

# Official figures copied by hand, each with its source.
# Regulated natural gas price, Bulgargaz (EWRC decisions C-18/01.10.2026 and C-19/02.11.2026),
# euros per MWh before transport, excise and VAT.
GAS_URL = "https://www.bulgargaz.bg/en/regulated-prices"
GAS_OCT, GAS_NOV = 44.09, 58.43
# Ministry of Agriculture information board on chicken meat, updated September 8, 2026 (SAPI
# data, week of September 2): average chilled chicken prices, euros per kg with VAT.
MZH_CHICKEN_URL = "https://www.mzh.government.bg/media/filer_public/2026/09/09/info_tablo_pileshko_meso_-_2026-09-08.pdf"
MZH_CHICKEN_WHOLESALE, MZH_CHICKEN_RETAIL = 3.89, 4.38
# Basket of Care, Ministry of Agriculture announcement of June 8, 2026.
BASKET_OF_CARE = "https://www.mzh.government.bg/en/press-center/news/government-and-leading-retail-chains-launch-basket/"
VAT_FOOD = 20  # standard rate; bread and flour back at 20% since January 1, 2025

TITLE = "Food prices in Bulgaria: the union's basket is up 8.3%, the official food index 1.8%"
DEK = "CITUB's November survey checked against Eurostat, shop price and ministry data."
TOPIC = "Prices"

ITEM_NAMES = {"flour": "Flour, type 500", "rice": "Rice", "beans": "Dry beans", "milk": "Fresh milk",
              "cheese": "White brine cheese", "eggs": "Eggs, 10", "chicken": "Whole chicken",
              "bread": "White bread", "franks": "Frankfurters"}
MARKUP_ITEMS = ["flour", "rice", "beans", "milk", "cheese", "eggs", "chicken"]


PLACE = {"Sofia (stolitsa)": "Sofia city", "Sofia": "Sofia province"}


def _place(name: str) -> str:
    return PLACE.get(name, name)


def available() -> bool:
    return (DIR / "meta.json").exists() and CLAIMS.exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _read(name: str) -> list[dict]:
    with (DIR / name).open(newline="") as f:
        return list(csv.DictReader(f))


def _pct(v: float, plus: bool = True) -> str:
    s = f"{v:.1f}".replace("-", "−")
    return ("+" + s if plus and v > 0 else s) + "%"


def _eur(v: float) -> str:
    return f"€{v:.2f}"


def bar_chart(rows: list[dict], title: str, W: int, cls: str) -> str:
    """Grouped horizontal bars: rows of {label, sub, a, b}; a = CITUB, b = official."""
    e = html.escape
    narrow = W < 500
    lab_w = 130 if narrow else 250
    row_h, bar_h, gap = (52, 14, 4) if narrow else (46, 14, 4)
    top, right = 30, 56
    H = top + row_h * len(rows) + 16
    vals = [v for r in rows for v in (r["a"], r["b"])]
    lo, hi = min(0.0, min(vals)), max(vals)
    step = 10
    hi = (int(hi // step) + 1) * step
    lo = -step if lo < 0 else 0
    pw = W - lab_w - right

    def x(v):
        return lab_w + pw * (v - lo) / (hi - lo)

    out = [f'<svg class="chart bars {cls}" viewBox="0 0 {W} {H}" role="img" aria-label="{e(title)}" '
           f'preserveAspectRatio="xMidYMid meet">']
    t = lo
    while t <= hi + 1e-9:
        out.append(f'<line class="grid{" zero" if t == 0 else ""}" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top - 6}" y2="{H - 12}"/>')
        out.append(f'<text class="tick" x="{x(t):.1f}" y="{top - 12}" text-anchor="middle">{str(int(t)).replace("-", "\u2212")}%</text>')
        t += step if not narrow else step * 2
    for i, r in enumerate(rows):
        y0 = top + i * row_h + 6
        out.append(f'<text class="lab" x="0" y="{y0 + 12}">{e(r["label"])}</text>')
        sub = r.get("sub_short" if narrow else "sub")
        if sub:
            out.append(f'<text class="lab sub" x="0" y="{y0 + 30}">{e(sub)}</text>')
        for j, (k, v, who) in enumerate((("a", r["a"], "CITUB"), ("b", r["b"], "Eurostat"))):
            yy = y0 + j * (bar_h + gap)
            x0, x1 = sorted((x(0), x(v)))
            out.append(f'<rect class="b-{k}" x="{x0:.1f}" y="{yy}" width="{max(1.0, x1 - x0):.1f}" height="{bar_h}">'
                       f'<title>{e(r["label"])}, {who}: {_pct(v)}</title></rect>')
            out.append(f'<text class="val v-{k}" x="{max(x(v), x(0)) + 5:.1f}" y="{yy + 11}">{_pct(v)}</text>')
    out.append("</svg>")
    return "".join(out)


def build(page) -> tuple[str, dict]:
    e = html.escape
    meta = json.loads((DIR / "meta.json").read_text())
    hicp = _read("hicp_food_rates.csv")
    pli = _read("price_levels_food.csv")
    shops = _read("shop_prices_by_place.csv")
    claims = _read("citub_claims.csv")

    # Eurostat HICP: latest month with the food detail for Bulgaria.
    H = {(r["geo"], r["coicop"], r["period"]): float(r["value"]) for r in hicp}
    hp = max(r["period"] for r in hicp if r["geo"] == "BG" and r["coicop"] == "CP01")
    food_bg, food_ea = H[("BG", "CP01", hp)], H[("EA", "CP01", hp)]
    total_bg = H[("BG", "TOTAL", hp)]
    veg_bg, fruit_bg = H[("BG", "CP0117", hp)], H[("BG", "CP0116", hp)]
    dairy_bg = H[("BG", "CP0114", hp)]
    hmonth = month_name(hp)
    prev_year = month_name(f"{int(hp[:4]) - 1}{hp[4:]}")

    rows = []
    for c in claims:
        rows.append({"label": c["label"] if c["item"] != "basket" else "All food",
                     "sub": ("Union's basket vs official food index" if c["item"] == "basket"
                             else ("Official: " + c["hicp_note"].split(" (")[0].lower() if c["item"] in ("tomatoes", "cucumbers")
                                   else "")),
                     "sub_short": ("Basket vs index" if c["item"] == "basket"
                                   else ("Official: fruit veg." if c["item"] in ("tomatoes", "cucumbers") else "")),
                     "a": float(c["citub_change"]), "b": H[("BG", c["hicp_code"], hp)],
                     "item": c["item"], "note": c["hicp_note"]})
    by_item = {r["item"]: r for r in rows}
    gaps_lower = [r for r in rows if r["b"] < r["a"]]

    # Price levels (EU27 = 100), latest year.
    labels = meta["pli"]["labels"]
    py = max(r["period"] for r in pli if r["geo"] == "BG")
    P = {(r["geo"], r["ppp_cat"]): float(r["value"]) for r in pli if r["period"] == py}
    cat_by_label = {v.lower(): k for k, v in labels.items()}
    c_food = cat_by_label["food and non-alcoholic beverages"]
    c_aic = cat_by_label["actual individual consumption"]
    c_dairy = cat_by_label["milk, other dairy products and eggs"]
    c_oils = cat_by_label["oils and fats"]
    c_meat = next(k for k, v in labels.items() if v.lower().startswith("live animals, meat"))
    c_veg = next(k for k, v in labels.items() if v.lower().startswith("vegetables"))

    def rank(cat):
        vals = sorted(((P[(g, cat)], g) for g in COUNTRY if (g, cat) in P), reverse=True)
        return [g for _, g in vals].index("BG") + 1, len(vals), vals

    d_rank, d_n, d_vals = rank(c_dairy)
    o_rank, o_n, _ = rank(c_oils)
    ord_ = {1: "highest", 2: "second highest", 3: "third highest", 4: "fourth highest", 5: "fifth highest"}

    # Shop prices by place (KZP).
    kz = meta["kzp"]
    S = {(r["level"], r["code"], r["item"]): r for r in shops}
    nat = {i: float(S[("country", "BG", i)]["median"]) for i in MARKUP_ITEMS}
    prov_rows = []
    over20 = 0
    for i in MARKUP_ITEMS:
        pv = sorted((float(r["median"]), _place(r["name"])) for r in shops
                    if r["level"] == "province" and r["item"] == i and r["median"])
        lo_v, lo_n = pv[0]
        hi_v, hi_n = pv[-1]
        gap = 100 * (hi_v / lo_v - 1)
        over20 += gap > 20
        prov_rows.append((i, nat[i], lo_v, lo_n, hi_v, hi_n, gap, len(pv)))
    chick = sorted((float(r["median"]), _place(r["name"])) for r in shops
                   if r["level"] == "province" and r["item"] == "chicken" and r["median"])
    ch_lo, ch_hi = chick[0][0], chick[-1][0]
    ch_hi_names = [n for v, n in chick if v == ch_hi]
    n_at_lo = sum(1 for v, _ in chick if v == ch_lo)
    regional = _read("citub_regional.csv")
    markups = sorted(_read("citub_markups.csv"), key=lambda r: -float(r["gap"]))
    MK = {r["item"]: r for r in markups}
    prov = lambda code, i: S.get(("province", code, i))  # noqa: E731
    days = kz["archives"]
    d0, d1 = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    period_txt = (f"{d0:%B} {d0.day} to {d1.day}, {d1.year}" if d0.month == d1.month
                  else f"{_date(days[0])[:-6]} to {_date(days[-1])}")

    # Fuel (EC Weekly Oil Bulletin, already in the repository): the bulletin dated nearest to
    # the start of CITUB's survey week, against the same week a year earlier.
    with (ROOT / "data" / "fuel" / "fuel_prices_weekly.csv").open(newline="") as f:
        fuel = [r for r in csv.DictReader(f) if r["geo"] == "BG"]

    def fuel_at(prod, d):
        s = sorted((r["period"], float(r["value"])) for r in fuel if r["product"] == prod and r["period"] <= d)
        return s[-1]

    fy = {}
    for prod in ("petrol", "diesel", "lpg"):
        (d1, v1), (d0, v0) = fuel_at(prod, "2026-11-03"), fuel_at(prod, "2025-11-04")
        fy[prod] = (100 * (v1 / v0 - 1), d1, d0)
    fuel_week = _date(fy["petrol"][1])

    # Headline inflation, latest month incl. flash (inflation page data).
    with (ROOT / "data" / "inflation" / "hicp_annual_rate.csv").open(newline="") as f:
        infl = [r for r in csv.DictReader(f) if r["geo"] == "BG"]
    il = infl[-1]
    infl_txt = (f"Eurostat's {'flash estimate' if il['status'] == 'e' else 'figure'} for {month_name(il['period'])} "
                f"put Bulgaria's annual inflation at {float(il['value']):.1f}%")

    gas_ch = 100 * (GAS_NOV / GAS_OCT - 1)
    mzh_gap = 100 * (MZH_CHICKEN_RETAIL / MZH_CHICKEN_WHOLESALE - 1)

    # ---- Text. Every number below comes from the data above.
    novinite = (f' <a href="{e(NOVINITE_URL)}">Novinite</a> also covered the survey.' if NOVINITE_URL else "")
    hook = (f'The Confederation of Independent Trade Unions in Bulgaria (CITUB) <a href="{CITUB_RELEASE}">said on '
            f'December 14</a>, in a <a href="{CITUB_SLIDES}">presentation</a> of its monthly survey, that its "small consumer basket" of 20 foods and a liter of petrol cost '
            f'{_eur(CITUB_BASKET_EUR)} in November, up from {_eur(CITUB_BASKET_OCT_EUR)} in October and '
            f'8.3% more than a year earlier, <a href="{BTA_BASKET}">BTA reported</a>.{novinite} The union also '
            f'said retail prices of some staples were more than 50% above wholesale prices and that the same '
            f'goods cost far more in some towns than in others.')
    lead = (f"Eurostat's harmonized index, which follows all the food people buy, rose {food_bg:.1f}% in the "
            f"year to {hmonth}, the latest month with a full breakdown. That is a much smaller rise than the "
            f"union's, and the two measure different things. Official data agree with the union in some "
            f"places, though: Bulgarian dairy is dear by EU standards, and vegetable prices have climbed.")

    why_diff = (f"The union prices a fixed list of goods in {CITUB_SHOPS}, once a month, and its basket "
                f"includes petrol. The official index weights hundreds of products by how much households "
                f"spend on them, so a jump in tomatoes counts for less than a small change in bread or meat. "
                f"The periods also differ: the union compares November with November, while Eurostat's "
                f"latest detailed figures compare {hmonth} with {prev_year}. Eurostat publishes the November "
                f"breakdown later in December.")
    agree = (f"The two sources are close on potatoes ({_pct(by_item['potatoes']['a'])} for the union, "
             f"{_pct(by_item['potatoes']['b'])} officially) and both show vegetables rising fastest: the official "
             f"vegetables index was up {_pct(veg_bg, False)}, while fruit was {_pct(fruit_bg, False)}. They are far apart on "
             f"bread, chicken and pork. Eurostat recorded {_pct(by_item['bread']['b'])} for bread, "
             f"{_pct(by_item['chicken']['b'])} for poultry and {_pct(by_item['pork']['b'])} for pork, against the "
             f"union's {_pct(by_item['bread']['a'])}, {_pct(by_item['chicken']['a'])} and {_pct(by_item['pork']['a'])}. "
             f"Overall inflation is higher than food inflation: {infl_txt}.")

    dairy_txt = (f"CITUB president Plamen Dimitrov said Bulgaria has some of the highest prices for milk and "
                 f"dairy products in the EU. Eurostat's price level indices support that. In {py}, milk, dairy "
                 f"products and eggs cost {P[('BG', c_dairy)]:.0f}% of the EU average in Bulgaria, the "
                 f"{ord_.get(d_rank, str(d_rank) + 'th highest')} of {d_n} countries, and oils and fats "
                 f"{P[('BG', c_oils)]:.0f}%, the {ord_.get(o_rank, str(o_rank) + 'th highest')}. Food as a whole "
                 f"cost {P[('BG', c_food)]:.0f}% of the EU average, with meat at {P[('BG', c_meat)]:.0f}% and "
                 f"vegetables at {P[('BG', c_veg)]:.0f}%. Household consumption overall cost {P[('BG', c_aic)]:.0f}% "
                 f"of the EU average, which makes the dairy figure stand out further.")
    dairy_now = (f"Dairy prices are not rising fast now: the official index for milk, dairy products and "
                 f"eggs was up {_pct(dairy_bg, False)} in the year to {hmonth}.")

    rc = {r["item"]: r for r in regional}
    ch = rc["chicken"]
    region_claim = (f"Dimitrov said price gaps of 20% or more between places 50 to 120 km apart could not be "
                    f"justified. The union's presentation compares provinces. It found whole chilled chicken at "
                    f"{_eur(float(ch['high_price']))} a kilogram in Pleven province and {_eur(float(ch['low_price']))} in Burgas "
                    f"province, against a national average of {_eur(float(ch['national_avg']))}. It also listed boneless pork "
                    f"leg at {_eur(float(rc['pork']['high_price']))} in Yambol and {_eur(float(rc['pork']['low_price']))} in Sliven, "
                    f"and frankfurters at {_eur(float(rc['franks']['high_price']))} in Veliko Tarnovo and "
                    f"{_eur(float(rc['franks']['low_price']))} in Varna. The union noted that average wages in Pleven, "
                    f"Yambol and Veliko Tarnovo are more than 20% below the national average.")
    pch, bch = prov(ch["high_code"], "chicken"), prov(ch["low_code"], "chicken")
    vf, wf = prov(rc["franks"]["high_code"], "franks"), prov(rc["franks"]["low_code"], "franks")
    same = pch["median"] == bch["median"]
    region_ours = (f"The Commission for Consumer Protection (KZP) publishes every shelf price filed by large "
                   f"retailers each day. We took the files for {period_txt}, placed each shop in its province "
                   f"with the National Statistical Institute's settlement register, and worked out the median "
                   f"price, the middle of all price tags. On that measure, a kilogram of whole chicken cost "
                   f"{_eur(float(pch['median']))} in Pleven province and {_eur(float(bch['median']))} in Burgas province"
                   f"{', the same price' if same else ''}. Across the 28 provinces the chicken median ran from "
                   f"{_eur(ch_lo)}, the figure in {n_at_lo} of them, to {_eur(ch_hi)} in {' and '.join(ch_hi_names)}. "
                   f"Frankfurters, filed by fewer shops, came out at {_eur(float(vf['median']))} in Veliko Tarnovo "
                   f"province and {_eur(float(wf['median']))} in Varna province. Our basket does not include pork leg.")
    words = {5: "five", 6: "six", 7: "seven", 4: "four", 3: "three", 2: "two", 1: "one", 0: "none"}
    widest = sorted(prov_rows, key=lambda r: -r[6])[:2]
    region_why = (f"For chicken the medians sit close together, which suggests that the big chains charge much "
                  f"the same across the country. The union's monitoring looks at fewer, named shops, including "
                  f"smaller ones, where prices can vary far more, so both pictures can be right at once. Other "
                  f"staples vary more. Of the {words[len(MARKUP_ITEMS)]} staples the union named in its markup findings, "
                  f"{words.get(over20, str(over20))} showed a gap of more than 20% between the cheapest and the dearest "
                  f"province, widest for {ITEM_NAMES[widest[0][0]].lower()} ({widest[0][6]:.0f}%) and "
                  f"{ITEM_NAMES[widest[1][0]].lower()} ({widest[1][6]:.0f}%). In smaller provinces a median rests on "
                  f"fewer price tags, so a handful of shops can move it.")

    lo_m, hi_m = markups[-1], markups[0]
    durable = (f"dry beans ({float(MK['beans']['gap']):.1f}%), flour ({float(MK['flour']['gap']):.1f}%) and "
               f"rice ({float(MK['rice']['gap']):.1f}%)")
    markup_txt = (f"The union compared its November shop prices with wholesale prices from the State Commission "
                  f"on Commodity Exchanges and Markets. The difference ran from {float(lo_m['gap']):.1f}% for "
                  f"{lo_m['label'].lower()} to {float(hi_m['gap']):.1f}% for {hi_m['label'].lower()}, and was "
                  f"{float(MK['apples']['gap']):.1f}% for apples. For goods that keep, such as {durable}, the union "
                  f'said the gaps are hard to justify, <a href="{CITUB_SLIDES}">according to its presentation</a>. It '
                  f"accepted that cold storage, short shelf life and waste can explain part of the gap for fresh milk "
                  f"({float(MK['milk']['gap']):.1f}%), cheese ({float(MK['cheese']['gap']):.1f}%) and eggs "
                  f"({float(MK['eggs']['gap']):.1f}%). Dimitrov called on the Commission for Protection of Competition to "
                  f"finish the proceedings it has opened.")
    markup_ctx = (f"No Bulgarian institution publishes retailers' markups, so these figures cannot be checked "
                  f"against an official series. A gap between an exchange price and a shelf price is also not the "
                  f"same as a retailer's profit. It covers packing, transport, rent, wages and losses, and the shelf "
                  f"price includes VAT, charged at {VAT_FOOD}% on most food in Bulgaria. Where the ministry does publish "
                  f'both prices, the gap can be small. Its <a href="{MZH_CHICKEN_URL}">information board for chicken</a>, '
                  f"updated on September 8, put chilled chicken at {_eur(MZH_CHICKEN_WHOLESALE)} a kilogram wholesale and "
                  f"{_eur(MZH_CHICKEN_RETAIL)} retail, both with VAT, a difference of {mzh_gap:.0f}%. For November the union "
                  f"put the same gap for chicken at {float(MK['chicken']['gap']):.1f}%.")

    costs_txt = (f"The union pointed to energy as a cost that will feed into food prices. The regulated natural "
                 f'gas price rose from €{GAS_OCT:.2f} to €{GAS_NOV:.2f} per megawatt-hour in November, an increase of '
                 f'{gas_ch:.1f}%, according to <a href="{GAS_URL}">Bulgargaz</a> (also reported by '
                 f'<a href="{SOFIAGLOBE_GAS}">The Sofia Globe</a>). The union said this puts pressure on bread in '
                 f'particular, <a href="{BURGASMEDIA}">BurgasMedia reported</a>. In the EC Weekly Oil Bulletin for '
                 f"{fuel_week}, the start of the union's survey week, average pump prices in Bulgaria were up "
                 f"{_pct(fy['petrol'][0], False)} for petrol, {_pct(fy['diesel'][0], False)} for diesel and {_pct(fy['lpg'][0], False)} "
                 f"for LPG on a year earlier.")

    care_txt = (f'The government and eight retail chains launched the "Basket of Care" on June 8, 2026, '
                f'<a href="{BASKET_OF_CARE}">according to the Ministry of Agriculture</a>. Each chain picked at '
                f"least 30 essential products and either cut their price by at least 15% or kept it stable, for "
                f"at least six months. Six months on, the union concluded that the scheme had not met its aim. "
                f"In many shops, it said, the label covers a few products that households rarely buy, such as salt, "
                f"vinegar or tomato paste, and some products already on promotion were added without a further "
                f"price cut. "
                f"We did not find a published official assessment of the scheme, and its product lists are not "
                f"part of the KZP open data, so we cannot test either view.")

    # ---- Chart.
    ctitle = (f"Annual change in food prices: CITUB's November survey and Eurostat's index for Bulgaria, "
              f"{hmonth}")
    chart = bar_chart(rows, ctitle, 720, "wide") + bar_chart(rows, ctitle, 360, "narrow")
    legend = ('<span class="key b-a"></span>CITUB, November 2026 on a year earlier '
              f'<span class="key b-b"></span>Eurostat HICP, Bulgaria, {e(hmonth)} on a year earlier '
              '<span class="hint">For tomatoes and cucumbers the official figure is for all fruit-bearing '
              'vegetables, which also include peppers and eggplants.</span>')
    chart_block = embed.block(CHART_SLUG, PATH, ctitle, legend, chart,
                              f"CITUB (December 14, 2026); Eurostat, dataset prc_hicp_minr, retrieved "
                              f"{_date(meta['retrieved'])}", HICP_BROWSER)

    # ---- Price level ranking (dairy).
    top = d_vals
    mx = max(v for v, _ in top)
    rank_items = "\n".join(
        f'<li class="{"me" if g == "BG" else ""}"><span>{e(COUNTRY[g])}</span><span class="bar"><i style="width:{100 * v / mx:.1f}%"></i></span>'
        f'<span class="v">{v:.0f}</span></li>' for v, g in top)

    # ---- Tables.
    prov_tr = "\n".join(
        f'<tr><th scope="row">{e(ITEM_NAMES[i])}</th><td>{_eur(n)}</td><td>{_eur(lv)} <span class="where">{e(ln)}</span></td>'
        f'<td>{_eur(hv)} <span class="where">{e(hn)}</span></td><td>{g:.0f}%</td></tr>'
        for i, n, lv, ln, hv, hn, g, _ in prov_rows)
    def pcell(code, i, name):
        r = prov(code, i)
        if not (r and r["median"]):
            return '<span class="where">Not in our basket</span>'
        return f'{_eur(float(r["median"]))} <span class="where">{e(name)}</span>'

    pair_tr = "\n".join(
        f'<tr><th scope="row">{e(r["label"])}</th>'
        f'<td>{_eur(float(r["high_price"]))} <span class="where">{e(r["high_name"])}</span></td>'
        f'<td>{_eur(float(r["low_price"]))} <span class="where">{e(r["low_name"])}</span></td>'
        f'<td>{pcell(r["high_code"], r["item"], r["high_name"])}</td>'
        f'<td>{pcell(r["low_code"], r["item"], r["low_name"])}</td></tr>'
        for r in regional)
    claim_tr = "\n".join(
        f'<tr><th scope="row">{e(r["label"])}</th><td>{_pct(r["a"])}</td><td>{_pct(r["b"])}</td><td class="t">{e(r["note"])}</td></tr>'
        for r in rows)

    hicp_meta, pli_meta = meta["hicp"], meta["pli"]
    retrieved = _date(meta["retrieved"])
    body = f"""
<article class="indicator analysis-article food-prices">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Analysis</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{food_bg:.1f}%</span>
      <span class="num-label">Annual rise in food prices in Bulgaria, Eurostat HICP, {e(hmonth)}. The euro area: {food_ea:.1f}%.</span>
    </div>
    <div class="explain">
      <p>{hook}</p>
      <p>{e(lead)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Why the union's figure is higher</h2>
    <div class="prose"><p>{e(why_diff)}</p><p>{e(agree)}</p></div>
    {chart_block}
  </section>

  <section class="block">
    <h2>Dairy really is expensive by EU standards</h2>
    <div class="prose"><p>{e(dairy_txt)}</p><p>{e(dairy_now)}</p></div>
    <p class="legend">Price level of milk, dairy products and eggs, {py}, EU average = 100</p>
    <ol class="ranking">
{rank_items}
    </ol>
    <p class="note">Source: Eurostat, dataset prc_ppp_ind_1, price level indices, retrieved {retrieved}.</p>
  </section>

  <section class="block">
    <h2>Chicken in Pleven and Burgas: two ways to measure</h2>
    <div class="prose"><p>{region_claim}</p><p>{e(region_ours)}</p><p>{e(region_why)}</p></div>
    <div class="table-wrap">
    <table class="places">
      <caption>Median shelf price, {e(period_txt)}, euros per kilogram (milk per liter, eggs per 10)</caption>
      <thead><tr><th scope="col">Item</th><th scope="col">Bulgaria</th><th scope="col">Cheapest province</th><th scope="col">Dearest province</th><th scope="col">Gap</th></tr></thead>
      <tbody>
{prov_tr}
      </tbody>
    </table>
    </div>
    <div class="table-wrap">
    <table class="places pairs">
      <caption>The provinces CITUB compared: the union's prices in November and KZP median shelf prices, {e(period_txt)}, euros per kilogram</caption>
      <thead><tr><th scope="col">Item</th><th scope="col">CITUB, dearest</th><th scope="col">CITUB, cheapest</th><th scope="col">KZP median, same province</th><th scope="col">KZP median, same province</th></tr></thead>
      <tbody>
{pair_tr}
      </tbody>
    </table>
    </div>
    <p class="note">A median needs at least {kz['min_listings']} price tags, otherwise the cell shows n/a.
    The KZP files cover chains and larger shops that must report their prices, not every
    corner shop or market stall. The same median can come up in many provinces because big chains
    often set one price for the whole country.</p>
  </section>

  <section class="block two">
    <div>
      <h2>What the union says about markups</h2>
      <p>{markup_txt}</p>
    </div>
    <div>
      <h2>Why a markup is hard to check</h2>
      <p>{markup_ctx}</p>
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Gas and fuel costs feed into food</h2>
      <p>{costs_txt}</p>
      <h2 class="sub">The "Basket of Care"</h2>
      <p>{care_txt}</p>
      <p>For the latest shop prices, see our <a href="/shopping-basket/">shopping basket</a> page,
      which tracks 17 staples every day. Food and overall inflation are on the
      <a href="/inflation/">inflation</a> page, and pump prices on the <a href="/fuel-prices/">fuel prices</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>The union's figures and the official ones</h2>
    <div class="table-wrap">
    <table class="claims">
      <thead><tr><th scope="col">Item</th><th scope="col">CITUB, Nov 2026, annual change</th><th scope="col">Eurostat, {e(hmonth)}, annual change</th><th scope="col">Official category</th></tr></thead>
      <tbody>
{claim_tr}
      </tbody>
    </table>
    </div>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Food inflation</dt><dd><a href="{HICP_BROWSER}">HICP, monthly data, annual rate of change</a>, Eurostat, code prc_hicp_minr. Retrieved {retrieved}, <a href="{e(hicp_meta['query_url'])}">API query</a>.</dd>
      <dt>Price levels</dt><dd><a href="{PLI_BROWSER}">Purchasing power parities, price level indices</a>, Eurostat, code prc_ppp_ind_1, EU27_2020 = 100. Retrieved {retrieved}.</dd>
      <dt>Shop prices</dt><dd>Commission for Consumer Protection (KZP), <a href="{e(kz['listing_url'])}">Kolko struva open data</a>, daily archives {e(period_txt)}.</dd>
      <dt>Places</dt><dd>National Statistical Institute, <a href="{e(meta['ekatte']['page'])}">EKATTE settlement register</a>, 2025 archive.</dd>
      <dt>Other official data</dt><dd>Regulated gas prices: <a href="{GAS_URL}">Bulgargaz</a>, EWRC decisions C-18/01.10.2026 and C-19/02.11.2026. Chicken prices: <a href="{MZH_CHICKEN_URL}">Ministry of Agriculture and Food</a>, SAPI data. Pump prices: European Commission, Weekly Oil Bulletin. Basket of Care: <a href="{BASKET_OF_CARE}">Ministry of Agriculture and Food</a>, June 8, 2026.</dd>
      <dt>CITUB figures</dt><dd>CITUB, Institute for Social and Trade Union Research and Training, <a href="{CITUB_SLIDES}">presentation of the November 2026 survey</a> and <a href="{CITUB_RELEASE}">press release</a>, December 14, 2026. Also reported by <a href="{BTA_BASKET}">BTA</a>, <a href="{NEWSBG}">News.bg</a> and <a href="{BURGASMEDIA}">BurgasMedia</a>.</dd>
    </dl>
    <p>Medians, gaps between provinces and the changes in gas and fuel prices are our calculations
    from the official figures. The union's figures are its own and were not recalculated.</p>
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
    words = len(_re.sub(r"<svg.*?</svg>|<table.*?</table>|<ol.*?</ol>|<[^>]+>", " ", body, flags=_re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "Eurostat, KZP, NSI, Ministry of Agriculture, Bulgargaz, CITUB and news reports",
             "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": CHART_SLUG, "chart_title": ctitle}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
