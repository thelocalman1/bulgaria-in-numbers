"""The household electricity and heating prices page. build_site passes in its shared page()
wrapper. No figures are typed here; every number comes from data/household-energy/ (KEVR price
decisions and Eurostat). VAT is the standard rate, named below as a constant."""
from __future__ import annotations

import csv
import html
import json
from datetime import date

import embed
import nav
import ranks
import topic_page as tp
import viz
from chart import line_chart
from common import ROOT, month_name, month_short
from eurostat import COUNTRY
from fetch_household_energy import CHARGES, HEAT_CSV, KEVR_META, POWER_CSV, read_csv, total

DATA_DIR = ROOT / "data" / "household-energy"
PATH = "/household-energy-prices/"
KEVR = "https://www.dker.bg/"
VAT = 0.20                  # standard rate, applies to household electricity
MAIN = "electrohold"        # the supplier in the headline: the one that serves the capital
SUPPLIERS = {"electrohold": ("Electrohold", "Sofia and western Bulgaria"),
             "evn": ("EVN", "Plovdiv, Burgas and the southeast"),
             "energo-pro": ("ENERGO-PRO", "Varna and the northeast"),
             "golden-sands": ("ESP Zlatni Pyasatsi", "Golden Sands resort")}
COMPANIES = {"sofia": ("Sofia", "Toplofikatsia Sofia"), "plovdiv": ("Plovdiv", "EVN Bulgaria Toplofikatsia"),
             "pleven": ("Pleven", "Toplofikatsia Pleven"), "burgas": ("Burgas", "Toplofikatsia Burgas"),
             "varna": ("Varna", "Veolia Energy Varna"), "vratsa": ("Vratsa", "Toplofikatsia Vratsa"),
             "veliko-tarnovo": ("Veliko Tarnovo", "Toplofikatsia VT"), "razgrad": ("Razgrad", "Toplofikatsia Razgrad"),
             "yuliko": ("Plovdiv, a separate small network", "Yuliko-Evrotrade"), "ruse": ("Ruse", "Toplofikatsia Ruse"),
             "pernik": ("Pernik", "Toplofikatsia Pernik"), "sliven": ("Sliven", "Toplofikatsia Sliven")}
EXAMPLE = (200, 100)        # kWh by day and by night, for the example bill
LINES = [("cpi_electricity", "Electricity", "bg"), ("cpi_heating", "District heating", "ea"),
         ("cpi_all", "All prices", "hr")]


def available() -> bool:
    return all(p.exists() for p in (POWER_CSV, HEAT_CSV, KEVR_META, DATA_DIR / "meta.json"))


def load():
    by, meta = tp.read(DATA_DIR)
    return read_csv(POWER_CSV), read_csv(HEAT_CSV), by, meta, json.loads(KEVR_META.read_text())


def in_force(rows: list[dict], key: str, day: str) -> dict[str, dict]:
    """The newest row for each supplier or company that applied on a day."""
    out = {}
    for r in sorted(rows, key=lambda r: (r["effective_from"], r["decision_date"])):
        if r["effective_from"] <= day:
            out[r[key]] = r
    return out


def year_before(day: str) -> str:
    return f"{int(day[:4]) - 1}{day[4:]}"


def with_vat(v: float) -> float:
    return v * (1 + VAT)


def cents(v: float) -> str:
    return f"{100 * v:.1f} cents"


def heat_price(r: dict) -> float:
    return float(r["eur_per_mwh"])


def since(rows: dict[str, dict], old: dict[str, dict], key: str, value) -> float | None:
    return viz.pct_change(value(rows[key]), value(old[key])) if key in old else None


def current(today: date | None = None) -> dict:
    today = (today or date.today()).isoformat()
    power, heat, by, meta, kevr = load()
    p, h = in_force(power, "supplier", today), in_force(heat, "company", today)
    start = p[MAIN]["effective_from"]
    return {"power": p, "heat": h, "start": start, "by": by, "meta": meta, "kevr": kevr,
            "power_old": in_force(power, "supplier", year_before(start)),
            "heat_old": in_force(heat, "company", year_before(h["sofia"]["effective_from"]))}


def outlook(fmt_date, heat: list[dict], reviews: list[dict], today: date | None = None) -> str:
    """HTML sentence on the latest review: decided, or announced and still to be decided."""
    today = (today or date.today()).isoformat()
    with (DATA_DIR / "notices.csv").open(newline="") as f:
        notices = list(csv.DictReader(f))
    n = notices[-1] if notices else None
    last = max(reviews, key=lambda r: r["date"], default=None)
    # A price decision for the announced date, or a later one, replaces the announcement.
    newest = max((r["effective_from"] for r in heat), default="")
    if n and newest < n["applies_from"] and not (last and last["date"] >= n["announced"]):
        said = (f'On {fmt_date(n["announced"])}, KEVR <a href="{html.escape(n["url"])}" hreflang="bg">said</a> that '
                f'electricity and heating prices for households will stay the same after {fmt_date(n["applies_from"])}.')
        return said + (" The final decisions are due that day."
                       if today < n["applies_from"] else " We have not read its final decisions yet.")
    if last and last["date"] > max(r["decision_date"] for r in heat if r["effective_from"][5:] == "07-01"):
        return (f'KEVR reviewed the electricity charges on {fmt_date(last["date"])} and '
                f'<a href="{html.escape(last["url"])}" hreflang="bg">left them unchanged</a>.')
    return ""


def sentences(c: dict, fmt_date) -> tuple[str, list[str]]:
    r = c["power"][MAIN]
    day, night = with_vat(total(r)), with_vat(total(r, "night"))
    lead = (f"Households in Sofia and western Bulgaria pay {cents(day)} per kilowatt-hour of electricity by day and "
            f"{cents(night)} at night, with network charges and VAT included.")
    rest = []
    ch = since(c["power"], c["power_old"], MAIN, total)
    if ch is not None:
        rest.append(f"The day rate has applied since {fmt_date(c['start'])} and is {abs(ch):.1f}% "
                    f"{'higher' if ch > 0 else 'lower'} than a year earlier." if round(ch, 1) else
                    "The day rate is the same as a year earlier.")
    d, n = EXAMPLE
    rest.append(f"A month with {d} kWh used by day and {n} kWh at night costs €{d * day + n * night:.2f}.")
    s = c["heat"]["sofia"]
    hc = since(c["heat"], c["heat_old"], "sofia", heat_price)
    rest.append(f"District heating in Sofia costs €{heat_price(s):.2f} per megawatt-hour before VAT"
                + (f", {abs(hc):.1f}% {'more' if hc > 0 else 'less'} than a year earlier." if hc and round(hc, 1) else "."))
    return lead, rest


def chg(v: float | None) -> str:
    return viz.signed(v) + "%" if v is not None else "n/a"


def build(page, fmt_date) -> tuple[str, dict]:
    c = current()
    e = html.escape
    power, heat, by, meta = c["power"], c["heat"], c["by"], c["meta"]
    main = power[MAIN]
    day = with_vat(total(main))
    lead, rest = sentences(c, fmt_date)
    _p, all_heat, *_ = load()
    note = outlook(fmt_date, all_heat, c["kevr"]["reviews"])

    prow = "\n".join(
        f'<tr><th scope="row">{e(name)}<br><span class="note">{e(area)}</span></th>'
        f'<td>{100 * with_vat(total(power[k])):.1f}c</td><td>{100 * with_vat(total(power[k], "night")):.1f}c</td>'
        f'<td>{chg(since(power, c["power_old"], k, total))}</td></tr>'
        for k, (name, area) in SUPPLIERS.items() if k in power)
    parts = [("Electricity itself, with the supplier's margin", float(main["energy_day"])),
             ("High-voltage grid", float(main["transmission_access"]) + float(main["transmission"])),
             ("Local grid", float(main["distribution_access"]) + float(main["distribution"]))]
    parts.append(("VAT", day - total(main)))
    brow = "\n".join(f'<tr><th scope="row">{e(n)}</th><td>{100 * v:.2f}</td><td>{100 * v / day:.0f}%</td></tr>'
                     for n, v in parts)
    order = sorted(heat, key=lambda k: -heat_price(heat[k]))
    hrow = "\n".join(
        f'<tr class="{"me" if k == "sofia" else ""}"><th scope="row">{e(COMPANIES[k][0])}<br>'
        f'<span class="note">{e(COMPANIES[k][1])}</span></th><td>€{heat_price(heat[k]):.2f}</td>'
        f'<td>{chg(since(heat, c["heat_old"], k, heat_price))}</td></tr>' for k in order)
    top, low = order[0], order[-1]
    hstart, hd = heat["sofia"]["effective_from"], heat["sofia"]

    # Consumer price indexes, rebased so that the first month is 100
    series, grown = [], {}
    for key, name, color in LINES:
        s = by[(key, "BG")]
        base = s[0]["value"]
        series.append({"name": name, "key": color,
                       "points": [{**r, "value": round(100 * r["value"] / base, 2)} for r in s]})
        grown[key] = 100 * (s[-1]["value"] / base - 1)
    first, last = by[("cpi_electricity", "BG")][0]["period"], by[("cpi_electricity", "BG")][-1]["period"]
    ititle = f"Consumer prices of electricity and district heating in Bulgaria, {month_short(first)} to {month_short(last)}"
    opts = dict(tick_fmt=lambda t: f"{t:g}", value_fmt=lambda v: f"{v:.1f}", hover_label=month_short, floor_zero=False)
    years = lambda n: (lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % n == 0 else "")  # noqa: E731
    ichart = (line_chart(series, ititle, 720, 360, "wide", x_label=years(2), **opts)
              + line_chart(series, ititle, 360, 300, "narrow", x_label=years(4), **opts))
    moved = lambda v: f"{'risen' if v > 0 else 'fallen'} {abs(v):.0f}%"  # noqa: E731
    itext = (f"Between {month_name(first)} and {month_name(last)}, household electricity has {moved(grown['cpi_electricity'])} "
             f"and district heating has {moved(grown['cpi_heating'])}, while consumer prices as a whole have "
             f"{moved(grown['cpi_all'])}.")

    # EU ranking in purchasing power standards
    pp = by[("price_pps", "BG")][-1]
    from page_electricity import half, half_short, load as load_wholesale
    prank = tp.ranked(by, "price_pps", pp["period"])
    peu = tp.at(by.get(("price_pps", tp.EU), []), pp["period"])
    ppds = meta["series"]["price_pps"]["dataset"]
    # Bulgaria's place in plain euros comes from the wholesale page's Eurostat file
    house = load_wholesale()[2]
    eur = {g: r["value"] for g, s in house.items() if g in COUNTRY for r in s if r["period"] == pp["period"]}
    eurank = ranks.phrase(ranks.order(eur), "lowest") if "BG" in eur else ""
    ptext = ((f"In {half(pp['period'])}, Bulgaria's household electricity price in plain euros was {e(eurank)} "
              f'(<a href="/electricity-prices/">see the full list</a>). ' if eurank else "")
             + "Price levels differ a lot between countries, so the comparison below uses "
             f"purchasing power standards (PPS), a unit that evens out those differences. "
             f"By that measure Bulgaria's price was {pp['value'] * 100:.1f} PPS cents per kWh in {half(pp['period'])}"
             + (f", against {peu['value'] * 100:.1f} across the EU" if peu else "")
             + f", {tp.place(by, 'price_pps', pp['period'])}.")
    pfmt = lambda v: f"{v * 100:.1f}"  # noqa: E731

    ch = since(power, c["power_old"], MAIN, total)
    chips = [viz.chip(ch, f"{viz.signed(ch)}% on a year earlier")] if ch is not None else []
    cpi = meta["series"]["cpi_electricity"]
    link = lambda r: (f'<a href="{e(r["url"])}" hreflang="bg">Decision {e(r["decision"])} of '  # noqa: E731
                      f'{fmt_date(r["decision_date"])}</a>')
    body = f"""
<article class="indicator">
  {nav.kicker("householdenergy")}
  <h1>Household electricity and heating prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("household-electricity-headline", PATH, "Household electricity price in Bulgaria", f"""
      <span class="num">{100 * day:.1f}c</span>
      <span class="num-label">Day rate per kilowatt-hour with VAT, Sofia and western Bulgaria, since {fmt_date(c['start'])}</span>
      {viz.trend(chips)}""",
                    like="household-energy-index")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
      {f'<p>{note}</p>' if note else ''}
    </div>
  </section>

  <section class="block">
    <h2>Electricity prices by supplier</h2>
    <p>Three large companies each supply one part of the country, and a fourth serves a single resort. The
    energy regulator, KEVR, sets one price for the electricity itself, so the small differences come from the local grids.</p>
    {embed.visual("household-electricity-suppliers", PATH, "Household electricity prices by supplier in Bulgaria", f"""<div class="table-wrap"><table>
      <thead><tr><th scope="col">Supplier</th><th scope="col">Day</th><th scope="col">Night</th><th scope="col">Day rate, change in a year</th></tr></thead>
      <tbody>
{prow}
      </tbody>
    </table></div>""", legend=f"Per kWh, network charges and VAT included, from {fmt_date(c['start'])}.",
                  source=f"KEVR, Decision {main['decision']} of {fmt_date(main['decision_date'])}", source_url=main["url"])}
    <p class="note">Cents per kWh, network charges and {VAT:.0%} VAT included, from {fmt_date(c['start'])}. A home with a
    single-rate meter pays the day rate around the clock.</p>
  </section>

  <section class="block">
    <h2>What makes up the day rate</h2>
    <p>For a household served by {e(SUPPLIERS[MAIN][0])}, in cents per kWh.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Part of the price</th><th scope="col">Cents</th><th scope="col">Share</th></tr></thead>
      <tbody>
{brow}
      </tbody>
    </table></div>
  </section>

  <section class="block">
    <h2>District heating prices by city</h2>
    <p>Heat costs the most in {e(COMPANIES[top][0])}, at €{heat_price(heat[top]):.2f} per megawatt-hour, and the least in
    {e(COMPANIES[low][0])}, at €{heat_price(heat[low]):.2f}. These are prices before VAT, which is added on the bill.</p>
    {embed.visual("district-heating-prices", PATH, "District heating prices in Bulgarian cities", f"""<div class="table-wrap"><table>
      <thead><tr><th scope="col">City and company</th><th scope="col">Price per MWh</th><th scope="col">Change in a year</th></tr></thead>
      <tbody>
{hrow}
      </tbody>
    </table></div>""", legend=f"Heat in hot water, EUR per MWh before VAT, from {fmt_date(hstart)}.",
                  source=f"KEVR, Decision {hd['decision']} of {fmt_date(hd['decision_date'])}", source_url=hd["url"])}
    <p class="note">Heat delivered as hot water, before VAT, from {fmt_date(hstart)}. The 12 companies are those in KEVR's
    list of heating prices for households. A megawatt-hour is 1,000 kWh. Gas for homes is on the <a href="/natural-gas-prices/">natural gas prices</a> page.</p>
  </section>

  <section class="block">
    <h2>How prices have moved since {first[:4]}</h2>
    <p>{e(itext)}</p>
    {embed.block("household-energy-index", PATH, ititle,
                 ''.join(f'<span class="key s-{k}"></span>{n} ' for _s, n, k in LINES)
                 + f'<span class="hint">Consumer price index, {month_name(first)} = 100.</span>',
                 ichart, f"Eurostat, dataset {cpi['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format(cpi["dataset"]))}
  </section>

  <section class="block">
    <h2>Bulgaria's price measured against what money buys</h2>
    <p>{ptext}</p>
    {embed.visual("household-electricity-pps", PATH, f"Household electricity prices in the EU in purchasing power standards, {half_short(pp['period'])}", f"""<ol class="ranking">
{ranks.bars(prank, pfmt)}
    </ol>""", legend="PPS cents per kWh, all taxes included, households using 2,500 to 4,999 kWh a year.",
                  source=f"Eurostat, dataset {ppds}, retrieved {fmt_date(meta['retrieved'])}", source_url=tp.BROWSER.format(ppds))}
    <p class="note">PPS cents per kWh, {e(half(pp['period']))}, from the lowest price to the highest.{ranks.missing(prank, half_short(pp['period']))}</p>
  </section>

  <section class="block two">
    <div>
      <h2>Who sets these prices</h2>
      <p>The Energy and Water Regulatory Commission, known by its Bulgarian initials KEVR, sets household prices from
      July 1 for a year and reviews them after six months. Suppliers buy power at market prices and sell it to homes at
      the fixed price. When the market is dearer, a state fund pays them the difference.</p>
    </div>
    <div>
      <h2>Why a bill can rise when prices do not</h2>
      <p>These are prices per unit. A cold month pushes up a bill because more electricity or heat is used. Heating bills
      in apartment blocks also include a share of the heat used by the whole building.</p>
    </div>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Electricity prices</dt><dd>Energy and Water Regulatory Commission (KEVR), {link(main)}, in Bulgarian. We add the energy price and the four network charges it sets for each supplier's customers, then VAT at {VAT:.0%}.</dd>
      <dt>Heating prices</dt><dd>KEVR, {link(hd)}, in Bulgarian. Single-rate price of heat in hot water.</dd>
      {tp.source_rows(meta, fmt_date, {"cpi_electricity": "Price index, electricity", "cpi_heating": "Price index, district heating", "cpi_all": "Price index, all items", "price_pps": "Household price in PPS"})}
      <dt>Retrieved</dt><dd>KEVR {fmt_date(c['kevr']['retrieved'])}, Eurostat {fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Eurostat's heating index covers heat bought from district heating plants, and it calls the group "other energy for
    heating and cooling". Prices set in leva before 2026 are converted at the fixed rate of 1.95583 leva per euro. Totals
    with VAT, percentage changes, the example bill and the ranking are our calculation. Text is generated from the data by code.</p>
    <p class="download"><a href="/data/household-electricity-tariffs.csv" download>Download electricity prices as CSV</a> &middot;
    <a href="/data/district-heating-prices.csv" download>Download heating prices as CSV</a> &middot;
    <a href="/data/household-energy-eurostat.csv" download>Download Eurostat data as CSV</a></p>
  </section>
{tp.reuse().replace("The underlying data is", "Prices are set and published by KEVR. The Eurostat data is")}
</article>
"""
    summary = {"value": 100 * day, "period": c["start"], "status": "", "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"KEVR, Decision {main['decision']}", "url": main["url"],
                          "retrieved": c["kevr"]["retrieved"]}}
    return page(f"Electricity and heating prices for households in Bulgaria: {cents(day)} per kWh", lead, PATH, body), summary
