"""The producer prices page: what companies in Bulgaria charge for goods and business services.
build_site passes in its shared page() wrapper. No figures are typed here; they come from
data/industry/ (NSI's index), data/nsi-service-prices/ and data/producer-prices/ (Eurostat)."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import topic_page as tp
import viz
from common import ROOT, month_name, month_short
from page_house_prices import q_long, q_short

DATA_DIR = ROOT / "data"
NSI_CSV = ROOT / "data" / "industry" / "nsi_industrial_production.csv"
NSI_META = ROOT / "data" / "industry" / "nsi_meta.json"
SERVICE_DIR = ROOT / "data" / "nsi-service-prices"
EU_DIR = ROOT / "data" / "producer-prices"
PATH = "/producer-prices/"
TOTAL = "B_TO_E36"
BRANCHES = {TOTAL: "Industry in total", "B": "Mining", "C": "Manufacturing", "D": "Electricity, gas and heat"}
SERVICES = {"all": "All services for businesses", "transport": "Transport and storage", "hotels": "Hotels and restaurants",
            "it": "Information and communication", "realestate": "Real estate",
            "professional": "Legal, accounting, engineering and advertising", "admin": "Security, cleaning, travel and staffing"}


def available() -> bool:
    return NSI_META.exists() and (SERVICE_DIR / "meta.json").exists() and (EU_DIR / "meta.json").exists()


def load():
    nsi: dict = {}
    with NSI_CSV.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["measure"] == "ppi":
                nsi.setdefault(r["code"], []).append({"period": r["period"], "value": float(r["value"]), "status": r["status"]})
    for s in nsi.values():
        s.sort(key=lambda r: r["period"])
    serv, serv_meta = tp.read(SERVICE_DIR)
    eu, eu_meta = tp.read(EU_DIR)
    return nsi, json.loads(NSI_META.read_text()), serv, serv_meta, eu, eu_meta


def before(p: str, year: bool) -> str:
    if year:
        return f"{int(p[:4]) - 1}{p[4:]}"
    if "-Q" in p:
        return f"{int(p[:4]) - 1}-Q4" if p.endswith("Q1") else f"{p[:-1]}{int(p[-1]) - 1}"
    return f"{int(p[:4]) - 1}-12" if p.endswith("-01") else f"{p[:5]}{int(p[5:]) - 1:02d}"


def change(series: list[dict], p: str, year: bool = True) -> float | None:
    a, b = tp.at(series, p), tp.at(series, before(p, year))
    return viz.pct_change(a["value"], b["value"]) if a and b else None


def signed(v: float | None) -> str:
    return "n/a" if v is None else viz.signed(v) + "%"


def moved(v: float) -> str:
    v = round(v, 1)
    return f"rose {v:.1f}%" if v > 0 else f"fell {-v:.1f}%" if v < 0 else "did not change"


def sentences(nsi: dict) -> tuple[str, list[str]]:
    tot = nsi[TOTAL]
    p = tot[-1]["period"]
    y, m = change(tot, p), change(tot, p, False)
    lead = (f"In {month_name(p)}, industrial companies in Bulgaria charged {abs(y):.1f}% {'more' if y > 0 else 'less'} "
            f"for what they produce than a year earlier.")
    rest = [f"In a single month, prices {moved(m)}."]
    ch = {c: change(nsi.get(c, []), p) for c in ("B", "C", "D")}
    if all(v is not None for v in ch.values()):
        # "rose 37.3% in ..., 9.9% in ... and 42.0% in ...": the verb once when all three rose.
        same = all(round(v, 1) > 0 for v in ch.values())
        c, b = ((f"{v:.1f}%" if same else moved(v)) for v in (ch["C"], ch["B"]))
        rest.append(f"Over the year, prices {moved(ch['D'])} in the supply of electricity, gas and heat, {c} in manufacturing "
                    f"and {b} in mining.")
    ys = [(r["period"], v) for r in tot if (v := change(tot, r["period"])) is not None]
    earlier = next((q for q, v in reversed(ys[:-1]) if v >= y), None)
    if y > 0 and (earlier is None or earlier <= before(before(p, True), True)):
        rest.append("It is the biggest yearly rise since "
                    + (f"{month_name(earlier)}." if earlier else f"at least {month_name(ys[0][0])}."))
    return lead, rest


def eu_text(eu: dict) -> str:
    p = eu[("industry", "BG")][-1]["period"]
    v, u = eu[("industry", "BG")][-1]["value"], tp.at(eu.get(("industry", tp.EU), []), p)
    out = (f"In {month_name(p)}, the latest month that Eurostat has for Bulgaria, producer prices {moved(v)} in a year"
           + (f". Across the EU they {moved(u['value'])}." if u else "."))
    pl = tp.place(eu, "industry", p)
    if pl:
        out += f" Bulgaria's figure was {pl}."
    h, a = tp.at(eu.get(("home", "BG"), []), p), tp.at(eu.get(("abroad", "BG"), []), p)
    if h and a:
        out += (f" Prices of goods sold inside the country {moved(h['value'])}, and prices of goods sold abroad "
                f"{moved(a['value'])}.")
    return out


def services_text(serv: dict) -> str:
    s = serv[("all", "BG")]
    p = s[-1]["period"]
    y, q = change(s, p), change(s, p, False)
    out = f"In {q_long(p)}, companies paid {abs(y):.1f}% {'more' if y > 0 else 'less'} for services than a year earlier"
    out += f", and prices {moved(q)} in one quarter." if q is not None else "."
    ch = {k: v for k in SERVICES if k != "all" and (v := change(serv.get((k, "BG"), []), p)) is not None}
    if ch:
        k = max(ch, key=ch.get)
        out += f" The biggest rise, {ch[k]:.1f}%, was in {SERVICES[k][0].lower() + SERVICES[k][1:]}."
    return out


def build(page, fmt_date) -> tuple[str, dict]:
    nsi, nsi_meta, serv, serv_meta, eu, eu_meta = load()
    e = html.escape
    tot = nsi[TOTAL]
    p, st = tot[-1]["period"], tot[-1]["status"]
    y = change(tot, p)
    lead, rest = sentences(nsi)
    got = fmt_date(eu_meta["retrieved"])
    ppi = nsi_meta["extra"]["IND_T_PPI_en.xlsx"]

    def esrc(key):
        return f"Eurostat, dataset {eu_meta['series'][key]['dataset']}, retrieved {got}"

    def eurl(key):
        return tp.BROWSER.format(eu_meta["series"][key]["dataset"])

    def pct(v):
        return viz.signed(v) + "%"

    def tick(v):
        return f"{v:g}%".replace("-", "\u2212")
    ep = eu[("industry", "BG")][-1]["period"]
    start = max("2015-01", eu[("industry", "BG")][0]["period"])
    title = f"Producer prices in industry, change in a year, Bulgaria and EU, {month_short(start)} to {month_short(ep)}"
    sp0, spe = eu[("services", "BG")][0]["period"], eu[("services", "BG")][-1]["period"]
    stitle = f"Prices of services for businesses, change in a year, Bulgaria and EU, {q_short(sp0)} to {q_short(spe)}"
    brows = "\n".join(
        f'<tr><th scope="row">{e(n)}</th><td>{signed(change(nsi[c], p))}</td><td>{signed(change(nsi[c], p, False))}</td>'
        f'<td>{signed(tp.at(nsi[c], p)["value"] - 100)}</td></tr>' for c, n in BRANCHES.items() if tp.at(nsi.get(c, []), p))
    sp = serv[("all", "BG")][-1]["period"]
    srows = "\n".join(
        f'<tr><th scope="row">{e(n)}</th><td>{signed(change(serv[(k, "BG")], sp))}</td>'
        f'<td>{signed(change(serv[(k, "BG")], sp, False))}</td><td>{signed(tp.at(serv[(k, "BG")], sp)["value"] - 100)}</td></tr>'
        for k, n in SERVICES.items() if tp.at(serv.get((k, "BG"), []), sp))
    eyo = {r["period"]: r["value"] for r in eu.get(("industry", tp.EU), [])}
    mrows = "\n".join(
        f'<tr><th scope="row">{month_name(r["period"])}</th><td>{signed(change(tot, r["period"]))}</td>'
        f'<td>{signed(change(tot, r["period"], False))}</td><td>{r["value"]:.1f}</td>'
        f'<td>{pct(eyo[r["period"]]) if r["period"] in eyo else "not yet"}</td></tr>' for r in reversed(tot[-24:]))
    vals = [v for r in tot[-25:] if (v := change(tot, r["period"])) is not None]
    trend = viz.trend([viz.chip(change(tot, p, False), f"{pct(change(tot, p, False))} on the month before")], vals,
                      caption=f"Change in a year, {month_short(tot[-25:][0]['period'])} to {month_short(p)}")
    body = f"""
<article class="indicator">
  {nav.kicker("producer")}
  <h1>Producer prices in Bulgaria</h1>
  <section class="hero">
    {embed.headline("producer-prices-headline", PATH, "Producer prices in Bulgaria", f"""
      <span class="num">{pct(y)}</span>
      <span class="num-label">Change in industrial producer prices in a year, {month_name(p)}{" (preliminary)" if st else ""}</span>
      {trend}""",
                    source=f"NSI, producer price indices in industry, retrieved {fmt_date(nsi_meta['retrieved'])}", source_url=ppi["page"])}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Which industries raised prices</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">{month_name(p)}</th><th scope="col">Change in a year</th><th scope="col">Change in a month</th><th scope="col">Change since 2021</th></tr></thead>
      <tbody>
{brows}
      </tbody>
    </table></div>
    <p class="note">The last column compares with the average for 2021.</p>
  </section>

  <section class="block">
    <h2>Bulgaria and the EU</h2>
    <p>{e(eu_text(eu))}</p>
    {embed.block("producer-prices", PATH, title, tp.legend(hint="Change on the same month a year earlier."),
                 tp.bg_eu_chart(eu, "industry", title, pct, tick_fmt=tick, every=2, since=start, hover_label=month_short, floor_zero=True),
                 esrc("industry"), eurl("industry"))}
  </section>
{tp.ranking_block(eu, "industry", ep, f"Producer prices across the EU, {month_name(ep)}", "Countries are listed from the biggest rise in a year to the smallest rise or biggest fall.", pct, f"Producer prices in industry, change on a year earlier, {month_name(ep)}.",
                  slug="producer-prices-eu", path=PATH, title=f"Producer prices in industry across the EU, change in a year, {month_name(ep)}", source=esrc("industry"), when=month_name(ep), both_ways=True)}

  <section class="block">
    <h2>Services for businesses</h2>
    <p>{e(services_text(serv))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">{q_short(sp)}</th><th scope="col">Change in a year</th><th scope="col">Change in a quarter</th><th scope="col">Change since 2021</th></tr></thead>
      <tbody>
{srows}
      </tbody>
    </table></div>
    {embed.block("service-producer-prices", PATH, stitle, tp.legend(hint="Change on the same quarter a year earlier."),
                 tp.bg_eu_chart(eu, "services", stitle, pct, tick_fmt=tick, every=1, hover_label=q_short, floor_zero=True),
                 esrc("services"), eurl("services"))}
  </section>

  <section class="block two">
    <div>
      <h2>What producer prices are</h2>
      <p>They are the prices companies get for their own goods when they leave the factory, mine or
      power plant, before VAT, transport and the margins of shops. The index follows the
      same products each month, for sale in Bulgaria and abroad.</p>
    </div>
    <div>
      <h2>Why they matter in the shops</h2>
      <p>A rise in what factories and power plants charge can reach consumers later, but rarely in full.
      Shop prices also depend on wages, rents, imports and competition, and household electricity
      prices are set by the regulator. What people pay is on the <a href="/inflation/">inflation</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>The latest months</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria, change in a year</th><th scope="col">Bulgaria, change in a month</th><th scope="col">Index, 2021 = 100</th><th scope="col">EU, change in a year</th></tr></thead>
      <tbody>
{mrows}
      </tbody>
    </table></div>
    <p class="download"><a href="/data/producer-prices.csv" download>Download the EU figures as CSV</a> (all EU countries) &middot; <a href="/data/service-producer-prices.csv" download>Download NSI's services index as CSV</a> &middot; <a href="/data/industrial-production-nsi.csv" download>Download NSI's industry index as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Industry, Bulgaria</dt><dd>National Statistical Institute (NSI), <a href="{e(ppi['page'])}">producer price indices in industry</a>, 2021 = 100, file <a href="{e(ppi['url'])}">IND_T_PPI_en.xlsx</a></dd>
      <dt>Services, Bulgaria</dt><dd>National Statistical Institute (NSI), {" ".join(f'<a href="{e(f["page"])}">producer price indices of services</a>, 2021 = 100, file <a href="{e(f["url"])}">{e(n)}</a>' for n, f in serv_meta["files"].items())}</dd>
      {tp.source_rows(eu_meta, fmt_date, {"industry": "Industry, all EU countries", "home": "Goods sold in the country", "abroad": "Goods sold abroad", "services": "Services, all EU countries"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. Changes for Bulgaria in the first table, the services table
    and the last table are our calculation from NSI's indices; the comparisons with the EU use the changes published by
    Eurostat. NSI can revise the newest months.</p>
  </section>
{tp.reuse().replace("The underlying data is", "Data for Bulgaria from NSI. The EU data is")}
</article>
"""
    summary = {"value": y, "period": p, "status": st, "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": "NSI, producer price indices in industry", "url": ppi["page"],
                          "retrieved": nsi_meta["retrieved"]}}
    return page(f"Producer prices in Bulgaria: {pct(y)} in a year, {month_name(p)}", lead, PATH, body), summary
