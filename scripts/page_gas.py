"""The natural gas prices page: what homes and businesses pay for gas in Bulgaria and the EU.
build_site passes in its shared page() wrapper. No figures are typed here; every number comes from
data/gas/ (Eurostat, and the monthly price decisions of the energy regulator KEVR). Prices are stored in
euros per kWh (KEVR: per MWh) and shown in cents per kWh."""
from __future__ import annotations

import html
import json
from decimal import ROUND_HALF_UP, Decimal

import embed
import nav
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short
from fetch_gas_kevr import META_PATH as KEVR_META, read_rows

DATA_DIR = ROOT / "data" / "gas"
PATH = "/natural-gas-prices/"
PRICES = ("home", "home_no_tax", "home_pps", "business", "part_energy", "part_network", "part_taxes")
PARTS = {"part_energy": "The gas itself, with the supplier's margin", "part_network": "Pipelines and delivery",
         "part_taxes": "Taxes and levies"}
KEVR = "https://www.dker.bg/"
VAT = 0.20                  # standard rate, applies to gas for homes
EXAMPLE = 10_000            # kWh a year, for the example bill; inside the 5,556 to 55,556 kWh band
BAND = "Homes using about 5,600 to 55,600 kWh a year"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    by, meta = tp.read(DATA_DIR)
    for k in [k for k in by if k[0] in PRICES]:
        by[k] = [{**r, "value": 100 * r["value"]} for r in by[k]]
    for _k, g in [k for k in by if k[0] == "home_gas"]:
        rows = [(r, tp.at(by.get(("home_energy", g), []), r["period"])) for r in by[("home_gas", g)]]
        by[("gas_share", g)] = [{**r, "value": 100 * r["value"] / t["value"]} for r, t in rows if t and t["value"]]
    return by, meta


def one(v: float) -> str:
    """One decimal, with 7.65 shown as 7.7 whatever its binary form is."""
    return str(Decimal(str(round(v, 4))).quantize(Decimal("0.1"), ROUND_HALF_UP))


def monthly() -> list[dict]:
    """KEVR's approved prices by month, cents per kWh before VAT (1 EUR per MWh is 0.1 cents per kWh)."""
    return [{**r, "home": r["home"] / 10, "bulgargaz": r["bulgargaz"] / 10} for r in read_rows()]


def cents(v: float) -> str:
    return one(v) + " cents"


def short(v: float) -> str:
    return one(v) + "c"


def half(p: str) -> str:
    y, s = p.split("-S")
    return f"the {'first' if s == '1' else 'second'} half of {y}"


def months(p: str) -> str:
    y, s = p.split("-S")
    return f"{'January to June' if s == '1' else 'July to December'} {y}"


def half_short(p: str) -> str:
    y, s = p.split("-S")
    return f"{'Jan to Jun' if s == '1' else 'Jul to Dec'} {y}"


def year_before(p: str, n: int = 1) -> str:
    return f"{int(p[:4]) - n}{p[4:]}"


def than(new: float, old: float, more: str = "more", less: str = "less") -> str:
    c = round(viz.pct_change(new, old))
    return "about the same as" if not c else f"{abs(c)}% {more if c > 0 else less} than"


def sentences(by: dict) -> tuple[str, list[str]]:
    s = by[("home", "BG")]
    cur, p = s[-1], s[-1]["period"]
    eu, prev = tp.at(by.get(("home", tp.EU), []), p), tp.at(s, year_before(p))
    lead = f"Homes in Bulgaria paid {cents(cur['value'])} per kilowatt-hour of natural gas in {half(p)}, with all taxes included."
    rest = []
    if eu:
        rest.append(f"The EU average was {cents(eu['value'])}.")
    if prev:
        rest.append(f"Gas for homes in Bulgaria cost {than(cur['value'], prev['value'])} a year earlier.")
    rest.append(f"At that price, a home that uses {EXAMPLE:,} kilowatt-hours a year would pay about €{EXAMPLE * cur['value'] / 100:,.0f}.")
    return lead, rest


def history_text(by: dict) -> str:
    """From the start of the rise to the peak and on to today, in order of time."""
    s = by[("home", "BG")]
    cur, top = s[-1], max(s, key=lambda r: r["value"])
    before = tp.at(s, year_before(top["period"], 2))
    if top is cur or not before:
        return ""
    return (f"In {half(before['period'])}, homes in Bulgaria paid {cents(before['value'])} per kilowatt-hour. Two years later, in "
            f"{half(top['period'])}, the price reached {cents(top['value'])}, the highest since these records begin in "
            f"{s[0]['period'][:4]}. By {half(cur['period'])} it was {cents(cur['value'])}, "
            f"{than(cur['value'], before['value'], 'higher', 'lower')} before the rise.")


def rank_text(by: dict) -> str:
    p = by[("home", "BG")][-1]["period"]
    pl = tp.place(by, "home", p)
    b, u = tp.at(by.get(("home_pps", "BG"), []), p), tp.at(by.get(("home_pps", tp.EU), []), p)
    out = f"Bulgaria's price was {pl}." if pl else ""
    if b and u:
        out += (f" Most things cost less in Bulgaria than in the EU as a whole. After adjusting for that, gas in Bulgaria was "
                f"{than(b['value'], u['value'], 'more expensive', 'cheaper')} the EU average.")
    return out.strip()


def parts(by: dict) -> tuple[list[tuple], str]:
    """(name, Bulgaria, share of the price, EU, share of the EU price) for the newest year with all three parts."""
    y = by[("part_energy", "BG")][-1]["period"]
    got = {(k, g): tp.at(by.get((k, g), []), y) for k in PARTS for g in ("BG", tp.EU)}
    if not all(got.values()):
        return [], y
    tot = {g: sum(got[(k, g)]["value"] for k in PARTS) for g in ("BG", tp.EU)}
    return [(n, got[(k, "BG")]["value"], 100 * got[(k, "BG")]["value"] / tot["BG"],
             got[(k, tp.EU)]["value"], 100 * got[(k, tp.EU)]["value"] / tot[tp.EU]) for k, n in PARTS.items()], y


def parts_text(by: dict) -> str:
    rows, y = parts(by)
    if not rows:
        return ""
    return (f"In {y}, the gas itself made up {rows[0][2]:.0f}% of what homes in Bulgaria paid, delivery {rows[1][2]:.0f}% and taxes "
            f"{rows[2][2]:.0f}%. Across the EU, taxes and levies were {rows[2][4]:.0f}% of the price.")


def use_text(by: dict) -> str:
    c = by[("gas_share", "BG")][-1]
    u = tp.at(by.get(("gas_share", tp.EU), []), c["period"])
    return (f"Few homes in Bulgaria are connected to the gas network. In {c['period']}, natural gas covered {c['value']:.1f}% of the energy "
            f"used by households" + (f", against {u['value']:.1f}% in the EU." if u else ".")
            + " Electricity, firewood and district heating cover most of the rest in Bulgaria.")


def business_text(by: dict) -> str:
    c = by[("business", "BG")][-1]
    u = tp.at(by.get(("business", tp.EU), []), c["period"])
    return (f"Medium-sized business users paid {cents(c['value'])} per kilowatt-hour before VAT in {half(c['period'])}"
            + (f", against {cents(u['value'])} across the EU." if u else "."))


def monthly_sentences(rows: list[dict]) -> tuple[str, list[str]]:
    cur = rows[-1]
    prev = tp.at(rows, year_before(cur["period"]))
    lead = (f"In {month_name(cur['period'])}, homes that buy gas from Overgas, the supplier in Sofia, could be charged at most "
            f"{cents(cur['home'])} per kilowatt-hour before VAT")
    lead += f", {than(cur['home'], prev['home'])} a year earlier." if prev else "."
    rest = [f"With {VAT:.0%} VAT that is {cents(cur['home'] * (1 + VAT))}.",
            f"The supplier itself paid the state company Bulgargaz {cents(cur['bulgargaz'])} per kilowatt-hour"
            + (f", against {cents(prev['bulgargaz'])} a year earlier." if prev else ".")]
    top = max(rows, key=lambda r: r["home"])
    if top is cur:
        rest.append(f"Both figures are approved by the energy regulator KEVR, and the price for homes is the highest since at least "
                    f"{month_name(rows[0]['period'])}.")
    else:
        later = [r for r in rows if r["home"] >= cur["home"] and r is not cur]
        rest.append("Both figures are approved by the energy regulator KEVR."
                    + (f" The price for homes was last this high in {month_name(later[-1]['period'])}." if later else ""))
    return lead, rest


# State refund decided on December 16, 2026: half of what the Bulgargaz price exceeds the reference (cents per kWh; 41.57 euros per MWh).
REFUND = {"reference": 4.157, "share": 0.5, "first": "2026-11", "last": "2027-03", "households": 142000,
          "url": "https://www.overgas.bg/novini/odobreni-sa-kompensatsii-za-bitovite-potrebiteli-na-priroden-gaz/"}


def refund_text(rows: list[dict]) -> str:
    """What the state refund does to the newest price. Empty outside the months it covers."""
    cur = rows[-1]
    if not REFUND["first"] <= cur["period"] <= REFUND["last"]:
        return ""
    text = (f"On December 16, 2026, the government decided to refund part of the increase. Homes get back half of the amount by which the "
            f"Bulgargaz price exceeds {REFUND['reference']:.2f} cents per kilowatt-hour. The refund covers {month_name(REFUND['first'])} "
            f"to {month_name(REFUND['last'])}, and about {REFUND['households']:,} households qualify.")
    back = REFUND["share"] * (cur["bulgargaz"] - REFUND["reference"])
    if back <= 0:
        return text + f" The {month_name(cur['period'])} price is below that level, so there is no refund for the month."
    net = cur["home"] - back
    text += f" For {month_name(cur['period'])} it lowers the price before VAT from {cents(cur['home'])} to {cents(net)}"
    prev = tp.at(rows, year_before(cur["period"]))
    return text + (f". That is still {than(net, prev['home'])} a year earlier." if prev and net > prev["home"] else ".")


def monthly_section(fmt_date) -> str:
    rows = monthly()
    if not rows:
        return ""
    e = html.escape
    lead, rest = monthly_sentences(rows)
    got = fmt_date(json.loads(KEVR_META.read_text())["retrieved"])
    cur, first = rows[-1], rows[0]
    refund = refund_text(rows)
    refund_html = (f'\n    <p>{e(refund)} The price after the refund is our calculation from the terms published by '
                   f'<a href="{REFUND["url"]}" hreflang="bg">Overgas</a> (in Bulgarian), which do not say how VAT is treated.</p>') if refund else ""
    title = f"Approved natural gas prices by month, {month_short(first['period'])} to {month_short(cur['period'])}"
    series = [{"name": "Homes, Sofia", "key": "bg", "points": [{"period": r["period"], "value": r["home"], "status": ""} for r in rows]},
              {"name": "Bulgargaz", "key": "ea", "points": [{"period": r["period"], "value": r["bulgargaz"], "status": ""} for r in rows]}]
    opts = dict(tick_fmt=lambda v: f"{v:g}", value_fmt=short, hover_label=month_short, floor_zero=True,
                x_label=lambda p: p[:4] if p.endswith("-01") else "")
    chart = line_chart(series, title, 720, 340, "wide", **opts) + line_chart(series, title, 360, 280, "narrow", **opts)
    trs = "\n".join(f'<tr><th scope="row">{month_name(r["period"])}</th><td>{short(r["home"])}</td><td>{short(r["bulgargaz"])}</td></tr>'
                    for r in reversed(rows))
    return f"""
  <section class="block" id="monthly">
    <h2>The price approved every month</h2>
    <p>{e(lead)} {e(" ".join(rest))}</p>{refund_html}
    {embed.block("natural-gas-monthly", PATH, title,
                 '<span class="key s-bg"></span>Highest price for homes, Overgas <span class="key s-ea"></span>What suppliers pay Bulgargaz '
                 '<span class="hint">Cents per kWh, before VAT and before any refund.</span>',
                 chart, f"KEVR, Decision {cur['decision']} of {fmt_date(cur['decision_date'])} and earlier decisions, retrieved {got}", cur["url"])}
    <p class="note">The price for homes includes delivery through the city network, but not the charge for the national pipelines.
    Other towns have other suppliers, whose prices differ. Decisions before 2026 were in leva and are converted at the fixed
    rate of 1.95583 leva to the euro.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Homes, Overgas</th><th scope="col">Bulgargaz to suppliers</th></tr></thead>
      <tbody>
{trs}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/natural-gas-monthly.csv" download>Download the monthly prices as CSV</a> (euros per MWh)</p>
  </section>"""


def since_text(half_period: str) -> str:
    """For the top of the page: what has happened since the last half-year Eurostat covers."""
    rows = monthly()
    end = half_period[:4] + ("-06" if half_period.endswith("S1") else "-12")
    then = tp.at(rows, end)
    if not rows or not then or rows[-1]["period"] <= end:
        return ""
    cur = rows[-1]
    if abs(viz.pct_change(cur["home"], then["home"])) < 1:
        return ""
    went = "risen" if cur["home"] > then["home"] else "fallen"
    return (f"Prices have {went} since then. The highest price approved for homes in Sofia was {cents(cur['home'])} before VAT in "
            f"{month_name(cur['period'])}, compared with {cents(then['home'])} in {month_name(end)}.")


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    s = by[("home", "BG")]
    cur, p = s[-1], s[-1]["period"]
    eu, prev = tp.at(by.get(("home", tp.EU), []), p), tp.at(s, year_before(p))
    lead, rest = sentences(by)
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])
    chips = []
    if prev:
        c = viz.pct_change(cur["value"], prev["value"])
        chips.append(viz.chip(c, f"{viz.signed(c)}% in a year"))
    if eu:
        c = viz.pct_change(cur["value"], eu["value"])
        chips.append(viz.chip(c, f"{viz.signed(c)}% vs the EU average"))
    title = f"Natural gas price for homes, Bulgaria and EU, {s[0]['period'][:4]} to {p[:4]}"
    prows, py = parts(by)
    ptable = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{short(a)}</td><td>{b:.0f}%</td><td>{short(c)}</td><td>{d:.0f}%</td></tr>'
                       for n, a, b, c, d in prows)
    cols = [{r["period"]: r["value"] for r in by.get(k, [])} for k in
            (("home", "BG"), ("home", tp.EU), ("home_no_tax", "BG"), ("business", "BG"), ("business", tp.EU))]
    rows = "\n".join(f'<tr><th scope="row">{half_short(r["period"])}</th>'
                     + "".join(f"<td>{short(d[r['period']])}</td>" if r["period"] in d else "<td>n/a</td>" for d in cols) + "</tr>"
                     for r in reversed(s))
    body = f"""
<article class="indicator">
  {nav.kicker("gas")}
  <h1>Natural gas prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("natural-gas-headline", PATH, "Natural gas prices in Bulgaria", f"""
      <span class="num">{short(cur['value'])}</span>
      <span class="num-label">Price of natural gas for homes per kWh, taxes included, {months(p)}{tp.est(cur)}</span>
      {viz.trend(chips)}""", source=src("home"), source_url=url("home"))}
    <div class="explain">
      <p>{e(lead)} {e(rest[0]) if eu else ""}</p>
      <p>{e(" ".join(rest[1 if eu else 0:]))}</p>
      {f'<p>{e(since_text(p))} <a href="#monthly">See every month</a>.</p>' if since_text(p) else ""}
      <p>{e(use_text(by))}</p>
    </div>
  </section>

{monthly_section(fmt_date)}

  <section class="block">
    <h2>What homes have paid since {s[0]['period'][:4]}</h2>
    <p>{e(history_text(by))}</p>
    {embed.block("natural-gas", PATH, title, tp.legend(hint="Cents per kWh, all taxes included."),
                 tp.bg_eu_chart(by, "home", title, short, every=2, floor_zero=True, hover_label=half_short), src("home"), url("home"))}
  </section>
{tp.ranking_block(by, "home", p, f"Gas prices for homes across the EU, {months(p)}", rank_text(by), short, f"{BAND}, cents per kWh, taxes included, from the lowest price to the highest.",
                  high_first=False, slug="natural-gas-eu", path=PATH, title=f"Natural gas prices for homes across the EU, {months(p)}", source=src("home"), when=months(p))}
{f'''
  <section class="block">
    <h2>What the price is made of</h2>
    <p>{e(parts_text(by))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Part of the price, {py}</th><th scope="col">Bulgaria, per kWh</th><th scope="col">Share</th><th scope="col">EU, per kWh</th><th scope="col">Share</th></tr></thead>
      <tbody>
{ptable}
      </tbody>
    </table></div>
    <p class="note">Averages for the whole year {py}, so they differ from the half-year price above.</p>
  </section>''' if prows else ""}

  <section class="block two">
    <div>
      <h2>What businesses pay</h2>
      <p>{e(business_text(by))} That covers companies that use between 2.8 and 28 million kilowatt-hours a year.</p>
    </div>
    <div>
      <h2>Other ways to heat a home</h2>
      <p>Electricity and district heating prices, which the energy regulator sets, are on the
      <a href="/household-energy-prices/">household energy prices</a> page. Gasoline and diesel are on the
      <a href="/fuel-prices/">fuel prices</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Every half-year</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Period</th><th scope="col">Homes, Bulgaria</th><th scope="col">Homes, EU</th><th scope="col">Homes, Bulgaria, before taxes</th><th scope="col">Businesses, Bulgaria</th><th scope="col">Businesses, EU</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">Cents per kWh. Prices for businesses are before VAT. Eurostat counts government support for customers as a negative tax, so the price with taxes can be lower than the price before them.</p>
    <p class="download"><a href="/data/natural-gas-prices.csv" download>Download all figures as CSV</a> (euros per kWh, all EU countries with data)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union</dd>
      {tp.source_rows(meta, fmt_date, {"home": "Prices for homes", "home_pps": "Adjusted for price levels", "business": "Prices for businesses", "part_energy": "Parts of the price", "home_gas": "Gas used by homes", "home_energy": "All energy used by homes"})}
      <dt>Monthly prices</dt><dd><a href="{KEVR}" hreflang="bg">Energy and Water Regulatory Commission (KEVR)</a>, monthly decisions on the price of Bulgargaz and the highest prices of local suppliers (in Bulgarian).</dd>
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Eurostat's prices are averages over six months for everyone in the same range of use, so a single bill can differ.
    Text is generated from the data by code. Shares, changes and the example bill are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series']['home']['dataset']}", "url": url("home"),
                          "retrieved": meta["retrieved"]}}
    return page(f"Natural gas prices in Bulgaria: {cents(cur['value'])} per kWh in {half(p)}", lead, PATH, body), summary
