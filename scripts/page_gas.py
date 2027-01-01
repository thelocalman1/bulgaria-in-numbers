"""The natural gas prices page: what homes and businesses pay for gas in Bulgaria and the EU.
build_site passes in its shared page() wrapper. No figures are typed here; every number comes from
data/gas/ (Eurostat). Prices are stored in euros per kWh and shown in cents."""
from __future__ import annotations

import html
from decimal import ROUND_HALF_UP, Decimal

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "gas"
PATH = "/natural-gas-prices/"
PRICES = ("home", "home_no_tax", "home_pps", "business", "part_energy", "part_network", "part_taxes")
PARTS = {"part_energy": "The gas itself, with the supplier's margin", "part_network": "Pipelines and delivery",
         "part_taxes": "Taxes and levies"}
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
    rest.append(f"At this price, a home that uses {EXAMPLE:,} kilowatt-hours a year pays about €{EXAMPLE * cur['value'] / 100:,.0f}.")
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
      <p>{e(use_text(by))}</p>
    </div>
  </section>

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
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Prices are averages over six months for everyone in the same range of use, so a single bill can differ.
    Text is generated from the data by code. Shares, changes and the example bill are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series']['home']['dataset']}", "url": url("home"),
                          "retrieved": meta["retrieved"]}}
    return page(f"Natural gas prices in Bulgaria: {cents(cur['value'])} per kWh in {half(p)}", lead, PATH, body), summary
