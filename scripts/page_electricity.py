"""The electricity prices page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/ibex/, data/electricity/ and
data/power-mix/ (the renewables section, built by power_mix.py)."""
from __future__ import annotations

import csv
import html
import json
import shutil
from collections import defaultdict

import embed
import nav
import energy_output
import power_mix
import renewable_energy
import ranks
import viz
from chart import line_chart
from common import ROOT, month_name, month_short
from eurostat import COUNTRY

DATA_DIR = ROOT / "data" / "electricity"
IBEX_DIR = ROOT / "data" / "ibex"
PATH = "/electricity-prices/"
IBEX_PAGE = "https://ibex.bg/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
NEIGHBORS = [("RO", "Romania"), ("EL", "Greece"), ("HU", "Hungary"), ("RS", "Serbia"), ("MK", "North Macedonia"),
             ("HR", "Croatia"), ("DE", "Germany")]
MINUS = "\u2212"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def mwh(v: float) -> str:
    return f"€{v:,.2f}".replace("-", MINUS) + "/MWh"


def kwh_c(v: float) -> str:
    return f"{v * 100:.1f} cents"


def half(p: str) -> str:
    y, s = p.split("-S")
    return ("January to June " if s == "1" else "July to December ") + y


def half_short(p: str) -> str:
    y, s = p.split("-S")
    return f"H{s} {y}"


def pct_change(new: float, old: float) -> float:
    return 100 * (new - old) / old


def _read(path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    ember = defaultdict(dict)
    for r in _read(DATA_DIR / "wholesale_monthly_ember.csv"):
        ember[r["geo"]][r["period"]] = float(r["value"])
    daily = [{**r, "base": float(r["base"]), "low": float(r["low"]), "high": float(r["high"]),
              "volume_mwh": float(r["volume_mwh"])} for r in _read(IBEX_DIR / "day_ahead_daily.csv")]
    house, business = defaultdict(list), defaultdict(list)
    for name, target in (("household_prices.csv", house), ("business_prices.csv", business)):
        for r in _read(DATA_DIR / name):
            target[r["geo"]].append({**r, "value": float(r["value"])})
    return ember, daily, house, business, meta


def ibex_months(daily: list[dict]) -> dict[str, float]:
    """Monthly averages of IBEX's daily base price, for months with every day in our files."""
    by = defaultdict(list)
    for d in daily:
        by[d["date"][:7]].append(d["base"])
    out = {}
    for m, vals in by.items():
        y, mo = map(int, m.split("-"))
        days = (31 if mo in (1, 3, 5, 7, 8, 10, 12) else 30 if mo != 2 else 29 if y % 4 == 0 else 28)
        if len(vals) == days:
            out[m] = round(sum(vals) / len(vals), 2)
    return out


def wholesale(ember: dict, daily: list[dict]) -> tuple[dict[str, float], dict[str, str]]:
    """Bulgaria's monthly wholesale price: IBEX where we hold the whole month, Ember before that."""
    ib = ibex_months(daily)
    out, src = {}, {}
    for m, v in ember.get("BG", {}).items():
        out[m], src[m] = v, "Ember"
    for m, v in ib.items():
        out[m], src[m] = v, "IBEX"
    return dict(sorted(out.items())), src


def write_downloads(out_dir) -> None:
    """The monthly wholesale file (Bulgaria with its source per month, plus neighbors) and IBEX daily file."""
    ember, daily, _h, _b, _m = load()
    bg, src = wholesale(ember, daily)
    with (out_dir / "electricity-wholesale-monthly.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["geo", "period", "eur_per_mwh", "source"])
        for m, v in bg.items():
            w.writerow(["BG", m, f"{v:.2f}", "IBEX" if src[m] == "IBEX" else "Ember (ENTSO-E data)"])
        for g in sorted(ember):
            if g != "BG":
                for m, v in sorted(ember[g].items()):
                    w.writerow([g, m, f"{v:.2f}", "Ember (ENTSO-E data)"])
    if daily:
        with (out_dir / "electricity-ibex-daily.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "base_eur_per_mwh", "low", "high", "volume_mwh", "periods"])
            for d in daily:
                w.writerow([d["date"], f"{d['base']:.2f}", f"{d['low']:.2f}", f"{d['high']:.2f}",
                            f"{d['volume_mwh']:.0f}", d["periods"]])


def copy_files(out_dir) -> None:
    """Archived copies of our IBEX files, linked from the source box."""
    if (IBEX_DIR / "files").exists():
        shutil.copytree(IBEX_DIR / "files", out_dir / "ibex", dirs_exist_ok=True)


def sentences(bg: dict[str, float]) -> tuple[str, list[str]]:
    months = list(bg)
    m = months[-1]
    v = bg[m]
    lead = (f"In {month_name(m)}, electricity on Bulgaria's day-ahead power exchange cost an average of "
            f"{mwh(v)}, or {v / 10:.1f} cents per kilowatt-hour before network fees, taxes and supplier margins.")
    rest = []
    if len(months) > 1:
        p = months[-2]
        c = pct_change(v, bg[p])
        rest.append(f"That is {abs(c):.0f}% {'more' if c > 0 else 'less'} than in {month_name(p)}.")
    ya = f"{int(m[:4]) - 1}{m[4:]}"
    if ya in bg:
        c = pct_change(v, bg[ya])
        rest.append(f"A year earlier the average was {mwh(bg[ya])}, so the price is "
                    f"{abs(c):.0f}% {'higher' if c > 0 else 'lower'}.")
    hi = max(bg.items(), key=lambda kv: kv[1])
    if hi[0] != m:
        rest.append(f"The highest monthly average since {month_name(months[0])} was {mwh(hi[1])} in {month_name(hi[0])}.")
    else:
        rest.append(f"It is the highest monthly average since {month_name(months[0])}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    ember, daily, house, business, meta = load()
    e = html.escape
    bg, src = wholesale(ember, daily)
    m = list(bg)[-1]
    v = bg[m]
    lead, rest = sentences(bg)

    # Monthly chart: Bulgaria and Romania (the two markets are coupled and usually close).
    pts = lambda d: [{"period": k, "value": x, "status": ""} for k, x in d.items()]  # noqa: E731
    ro = {k: x for k, x in ember.get("RO", {}).items() if k >= list(bg)[0]}
    series = [{"name": "Bulgaria", "key": "bg", "points": pts(bg)}, {"name": "Romania", "key": "ea", "points": pts(ro)}]
    title = f"Wholesale electricity price, monthly average, Bulgaria and Romania, {month_short(list(bg)[0])} to {month_short(m)}"
    opts = dict(tick_fmt=lambda t: f"€{t:g}", value_fmt=mwh, hover_label=month_short,
                x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else ""}))

    # Daily IBEX chart
    daily_block = ""
    if daily:
        last = daily[-120:]
        dser = [{"name": "Daily base price", "key": "bg",
                 "points": [{"period": d["date"], "value": d["base"], "status": ""} for d in last]}]
        dtitle = f"Bulgaria's day-ahead electricity price, daily average, {fmt_date(last[0]['date'])} to {fmt_date(last[-1]['date'])}"
        dopts = dict(tick_fmt=lambda t: f"€{t:g}", value_fmt=mwh, hover_label=lambda p: fmt_date(p),
                     x_label=lambda p: month_short(p[:7]) if p.endswith("-01") else "")
        dchart = (line_chart(dser, dtitle, 720, 320, "wide", **dopts)
                  + line_chart(dser, dtitle, 360, 260, "narrow", **dopts))
        hi = max(last, key=lambda d: d["base"])
        lo = min(last, key=lambda d: d["base"])
        peak = max(last, key=lambda d: d["high"])
        daily_block = f"""
  <section class="block">
    <h2>Day by day on the exchange</h2>
    <p>Over these days the daily average ranged from {mwh(lo['base'])} on {fmt_date(lo['date'])} to
    {mwh(hi['base'])} on {fmt_date(hi['date'])}. Within a single day prices swing much more: the highest
    price for one delivery period was {mwh(peak['high'])}, on {fmt_date(peak['date'])}.</p>
    {embed.block("electricity-daily", PATH, dtitle,
                 '<span class="key s-bg"></span>Daily base price <span class="hint">Simple average of all delivery periods of the day, EUR per MWh.</span>',
                 dchart, f"IBEX, day-ahead market, data up to {fmt_date(last[-1]['date'])}", IBEX_PAGE)}
  </section>"""

    # Neighbors in the latest month
    nm = max(k for k in ember.get("RO", {}) if k <= m) if ember.get("RO") else None
    nrows = ""
    if nm:
        items = [("Bulgaria", ember.get("BG", {}).get(nm, bg.get(nm)))] + [
            (name, ember.get(g, {}).get(nm)) for g, name in NEIGHBORS]
        items = sorted([(n, x) for n, x in items if x is not None], key=lambda t: t[1])
        nrows = "\n".join(f'<tr class="{"me" if n == "Bulgaria" else ""}"><th scope="row">{e(n)}</th><td>{mwh(x)}</td></tr>'
                          for n, x in items)

    # Household and business prices, Eurostat
    hb, he = house.get("BG", []), house.get("EU27_2020", [])
    hp = hb[-1]["period"]
    hrank = ranks.order({g: r["value"] for g, s in house.items() if g in COUNTRY for r in s if r["period"] == hp})
    heu = next((r for r in he if r["period"] == hp), None)
    hser = [{"name": "Bulgaria", "key": "bg", "points": hb},
            {"name": "EU", "key": "ea", "points": [r for r in he if r["period"] >= hb[0]["period"]]}]
    htitle = f"Household electricity price including taxes, Bulgaria and EU, {half_short(hb[0]['period'])} to {half_short(hp)}"
    hopts = dict(tick_fmt=lambda t: f"€{t:.2f}", value_fmt=lambda x: f"€{x:.4f}/kWh", hover_label=half_short,
                 gap=("bg", "ea"), x_label=lambda p: p[:4] if p.endswith("S1") and int(p[:4]) % 2 == 0 else "")
    hchart = (line_chart(hser, htitle, 720, 320, "wide", **hopts)
              + line_chart(hser, htitle, 360, 260, "narrow", **hopts))
    bb = business.get("BG", [])
    beu = next((r for r in business.get("EU27_2020", []) if bb and r["period"] == bb[-1]["period"]), None)
    biz = (f" Businesses using 500 to 2,000 MWh a year paid {kwh_c(bb[-1]['value'])} per kWh before VAT in "
           f"{half(bb[-1]['period'])}" + (f", against {kwh_c(beu['value'])} across the EU." if beu else ".")) if bb else ""
    house_text = (f"A household using 2,500 to 5,000 kWh a year paid {kwh_c(hb[-1]['value'])} per kWh in "
                  f"{half(hp)}, all taxes included" + (f", against {kwh_c(heu['value'])} on average in the EU" if heu else "")
                  + f". Household bills in Bulgaria have long been tied to prices approved by the energy regulator, "
                    f"so they follow the exchange price only slowly. Bulgaria's price was {ranks.phrase(hrank, 'lowest')}.{biz}")

    # Monthly table
    trows = "\n".join(
        f'<tr><th scope="row">{month_name(k)}</th><td>{mwh(x)}</td><td>{e(src[k])}</td>'
        f'<td>{mwh(ember["RO"][k]) if k in ember.get("RO", {}) else "n/a"}</td>'
        f'<td>{mwh(ember["EL"][k]) if k in ember.get("EL", {}) else "n/a"}</td></tr>'
        for k, x in reversed(list(bg.items())[-24:]))

    chips = []
    months = list(bg)
    if len(months) > 1:
        c = pct_change(v, bg[months[-2]])
        chips.append(viz.chip(c, f"{viz.signed(c, 0)}% on the month before", 0))
    ya = f"{int(m[:4]) - 1}{m[4:]}"
    if ya in bg:
        c = pct_change(v, bg[ya])
        chips.append(viz.chip(c, f"{viz.signed(c, 0)}% on a year earlier", 0))
    trend = viz.trend(chips, [bg[k] for k in months[-24:]],
                      caption=f"Last two years, {month_short(months[-24:][0])} to {month_short(m)}")
    mix_csv = (' &middot; <a href="/data/electricity-by-source.csv" download>Download electricity by source as CSV</a>'
               if power_mix.available() else "")
    em, ib_files = meta.get("ember", {}), sorted({d["file"] for d in daily})
    hm, bm = meta["household"], meta["business"]
    body = f"""
<article class="indicator">
  {nav.kicker("electricity")}
  <h1>Electricity prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("electricity-prices-headline", PATH, "Wholesale electricity price in Bulgaria", f"""
      <span class="num">€{v:,.0f}</span>
      <span class="num-label">Average wholesale price per megawatt-hour, {e(month_name(m))}</span>
      {trend}""",
                    like="electricity-wholesale")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Monthly wholesale price since {e(month_name(months[0]).split()[1])}</h2>
    {embed.block("electricity-wholesale", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Romania '
                 '<span class="hint">Day-ahead market, monthly average, EUR per MWh.</span>',
                 chart, "IBEX and Ember (ENTSO-E data)", IBEX_PAGE)}
    <p class="note">Bulgaria's and Romania's exchanges are coupled, so power flows to where it is dearer and
    the two prices are often close.</p>
  </section>
{daily_block}
  {f'''<section class="block">
    <h2>Bulgaria and its neighbors, {e(month_name(nm))}</h2>
    <p>Average day-ahead prices, from the lowest to the highest.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Country</th><th scope="col">Average price</th></tr></thead>
      <tbody>
{nrows}
      </tbody>
    </table></div>
    <p class="note">Ember's monthly averages from ENTSO-E data.</p>
  </section>''' if nrows else ''}

  <section class="block">
    <h2>What households and businesses pay</h2>
    <p>{e(house_text)}</p>
    <p>Current prices by supplier, and what heating costs in each city, are on the <a href="/household-energy-prices/">household energy prices</a> page.</p>
    {embed.block("electricity-households", PATH, htitle,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">EUR per kWh, all taxes included, 2,500 to 5,000 kWh a year.</span>',
                 hchart, f"Eurostat, dataset {hm['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(hm["dataset"]))}
    {embed.visual("electricity-households-eu", PATH, f"Household electricity prices in the EU, {half(hp)}", f"""<ol class="ranking">
{ranks.bars(hrank, lambda x: f"{x * 100:.1f}c")}
    </ol>""",
                  legend="Cents per kWh, all taxes included, 2,500 to 5,000 kWh a year.",
                  like="electricity-households")}
    <p class="note">Cents per kWh, {e(half(hp))}, from the lowest price to the highest.{ranks.missing(hrank, half_short(hp))}</p>
  </section>
{power_mix.section(PATH, fmt_date) if power_mix.available() else ""}
{renewable_energy.section(PATH, fmt_date) if renewable_energy.available() else ""}
{energy_output.section(PATH, fmt_date) if energy_output.available() else ""}

  <section class="block two">
    <div>
      <h2>What the exchange price is</h2>
      <p>Every day, power producers and buyers trade the next day's electricity on the Independent Bulgarian
      Energy Exchange (IBEX). The price is set for each quarter hour; the figures here are the plain
      average of all of them. A megawatt-hour is 1,000 kilowatt-hours, so €100/MWh is 10 cents per kWh.</p>
    </div>
    <div>
      <h2>Why bills move differently</h2>
      <p>The exchange price is one part of what a customer pays. Bills also cover the grid, taxes and the
      supplier's costs. Most companies buy at prices linked to the exchange, so they feel its swings
      first; households feel them later and less.</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month</h2>
    <div class="table-wrap">
    <table class="text-3">
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria</th><th scope="col">Source</th><th scope="col">Romania</th><th scope="col">Greece</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">Monthly average day-ahead price, EUR per MWh.</p>
    <p class="download"><a href="/data/electricity-wholesale-monthly.csv" download>Download monthly wholesale prices as CSV</a>{' &middot; <a href="/data/electricity-ibex-daily.csv" download>Download IBEX daily prices as CSV</a>' if daily else ''} &middot; <a href="/data/electricity-household-prices.csv" download>Download household prices as CSV</a> (all EU countries){mix_csv}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Exchange price</dt><dd>Independent Bulgarian Energy Exchange (IBEX), <a href="{IBEX_PAGE}">day-ahead market</a>, historical prices and volumes. IBEX does not allow automatic downloads, so we export its files by hand each month; code reads them and averages each day's delivery periods. A month is shown from IBEX once we hold every day of it.{(' Archived files: ' + ', '.join(f'<a href="/data/ibex/{e(f)}">{e(f)}</a>' for f in ib_files[-3:]) + '.') if ib_files else ''}</dd>
      <dt>Earlier months and neighbors</dt><dd>{e(em.get('institution', 'Ember'))}, <a href="{e(em.get('page', ''))}">{e(em.get('dataset', 'European wholesale electricity price data'))}</a>, {e(em.get('license', 'CC BY 4.0'))}, compiled from ENTSO-E transparency platform data. Ember is an independent energy think tank, not an official statistics body; for months covered by both, its averages match IBEX's to within a few cents. Retrieved {fmt_date(em.get('retrieved', meta['retrieved']))}.</dd>
      <dt>Household prices</dt><dd>Eurostat, <a href="{BROWSER.format(hm['dataset'])}">{e(hm.get('dataset_label') or hm['dataset'])}</a>, code {e(hm['dataset'])}, band DC (2,500 to 4,999 kWh), all taxes and levies included, EUR. Updated by Eurostat {fmt_date(hm.get('eurostat_updated', ''))}. <a href="{e(hm['query_url'])}">API query</a></dd>
      <dt>Business prices</dt><dd>Eurostat, <a href="{BROWSER.format(bm['dataset'])}">{e(bm.get('dataset_label') or bm['dataset'])}</a>, code {e(bm['dataset'])}, band IC (500 to 1,999 MWh), excluding VAT and other recoverable taxes, EUR. <a href="{e(bm['query_url'])}">API query</a></dd>
      {power_mix.source_row(fmt_date) if power_mix.available() else ""}
      {renewable_energy.source_row(fmt_date) if renewable_energy.available() else ""}
      {energy_output.source_row(fmt_date) if energy_output.available() else ""}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Monthly IBEX averages, percentage changes and rankings are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit Bulgaria in Numbers with a
    link to this page. Exchange prices from IBEX; wholesale data from Ember under CC BY 4.0; household and business
    prices and electricity by source &copy; European Union, published by Eurostat under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": v, "period": m, "status": "", "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": "IBEX day-ahead market" if src[m] == "IBEX" else "Ember, from ENTSO-E data",
                          "url": IBEX_PAGE if src[m] == "IBEX" else em.get("page", ""),
                          "retrieved": meta["retrieved"]}}
    page_title = f"Electricity prices in Bulgaria: €{v:,.0f}/MWh on the exchange in {month_short(m)}"
    return page(page_title, lead, PATH, body), summary
