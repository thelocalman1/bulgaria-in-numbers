"""The taxes page: taxes and social contributions as a share of GDP. build_site passes in its
shared page() wrapper. No figures are typed here; every number comes from data/taxes/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "taxes"
PATH = "/taxes/"
TOTAL = "total"
PARTS = {"social": "Social security contributions", "vat": "Value added tax (VAT)",
         "income": "Personal income tax", "excise": "Excise duties on fuel, tobacco, alcohol and other goods",
         "corporate": "Tax on company profits"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(TOTAL, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    eu = tp.at(by.get((TOTAL, tp.EU), []), y)
    lead = (f"Taxes and social security contributions in Bulgaria came to {pct(cur['value'])} of the "
            f"country's GDP in {y}{tp.est(cur)}")
    lead += f", compared with {pct(eu['value'])} across the EU." if eu else "."
    rest = []
    ph = tp.place(by, TOTAL, y)
    if ph:
        rest.append(f"Bulgaria's share was {ph}.")
    ten = tp.at(bg, str(int(y) - 10))
    if ten:
        d = round(cur["value"] - ten["value"], 1)
        rest.append(f"Ten years earlier, in {ten['period']}, it was {pct(ten['value'])}." if d else
                    f"It was the same ten years earlier, in {ten['period']}.")
    vat = tp.at(by.get(("vat", "BG"), []), y)
    if vat and cur["value"]:
        rest.append(f"VAT alone brought in {pct(vat['value'])} of GDP, or {100 * vat['value'] / cur['value']:.0f}% of the total.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(TOTAL, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    ds = meta["series"][TOTAL]["dataset"]
    src = f"Eurostat, dataset {ds}, retrieved {fmt_date(meta['retrieved'])}"
    title = f"Taxes and social contributions as a share of GDP, Bulgaria and EU, {start} to {y}"

    def val(key, geo):
        r = tp.at(by.get((key, geo), []), y)
        return r["value"] if r else None

    def shown(v):
        return pct(v) if v is not None else "n/a"
    rows, left = [], {"BG": cur["value"], tp.EU: val(TOTAL, tp.EU)}
    for k, name in PARTS.items():
        b, u = val(k, "BG"), val(k, tp.EU)
        rows.append((name, b, u))
        for g, v in (("BG", b), (tp.EU, u)):
            left[g] = left[g] - v if v is not None and left[g] is not None else None
    rows.sort(key=lambda r: -(r[1] or 0))
    rows.append(("Everything else, such as property and vehicle taxes", left["BG"], left[tp.EU]))
    prow = "".join(f'<tr><th scope="row">{e(n)}</th><td>{shown(b)}</td><td>{shown(u)}</td></tr>' for n, b, u in rows)

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, geo, p):
        r = idx.get((key, geo), {}).get(p)
        return pct(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{pct(r["value"])}</td>'
        + "".join(f'<td>{cell(k, "BG", r["period"])}</td>' for k in ("social", "vat", "income", "excise", "corporate"))
        + f'<td>{cell(TOTAL, tp.EU, r["period"])}</td></tr>' for r in reversed(bg))
    trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("taxes")}
  <h1>Taxes in Bulgaria</h1>
  <section class="hero">
    {embed.headline("taxes-headline", PATH, "Taxes in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Taxes and social contributions as a share of GDP, {y}{tp.est(cur)}</span>
      {trend}""",
                    like="taxes")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Tax revenue since {start}, Bulgaria and the EU</h2>
    {embed.block("taxes", PATH, title, tp.legend(hint="Taxes and social security contributions, % of GDP."),
                 tp.bg_eu_chart(by, TOTAL, title, pct, tick_fmt=lambda v: f"{v:g}%"), src, tp.BROWSER.format(ds))}
  </section>

  <section class="block">
    <h2>Which taxes bring in the money</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Share of GDP, {y}</th><th scope="col">Bulgaria</th><th scope="col">EU</th></tr></thead>
      <tbody>{prow}</tbody>
    </table></div>
    <p class="note">The last row is what remains of the total after the listed taxes, worked out by our code.</p>
  </section>
{tp.ranking_block(by, TOTAL, y, f"Taxes as a share of GDP across the EU, {y}", "Countries are listed from the highest share to the lowest.", pct, f"Taxes and social security contributions, % of GDP, {y}.",
                  slug="taxes-eu", path=PATH, title=f"Taxes as a share of GDP across the EU, {y}", source=src)}

  <section class="block two">
    <div>
      <h2>What the share tells you</h2>
      <p>The figure adds up everything collected in taxes and social security contributions and
      compares it with the size of the economy. It shows how much money passes through the state. The
      share a single person pays depends on their income and on what they buy.</p>
    </div>
    <div>
      <h2>A low share has more than one cause</h2>
      <p>Tax rates matter, and so do unpaid taxes, undeclared work and the mix of companies in a
      country. Ireland's share, for example, is held down by a GDP swollen by the profits
      of multinational companies. What Bulgaria spends and borrows is on the
      <a href="/government-debt-and-budget/">government debt and budget</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria, all taxes</th><th scope="col">Social contributions</th><th scope="col">VAT</th><th scope="col">Personal income tax</th><th scope="col">Excise</th><th scope="col">Company profits</th><th scope="col">EU, all taxes</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="note">All figures are a share of GDP.</p>
    <p class="download"><a href="/data/taxes.csv" download>Download as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from national accounts compiled in Bulgaria by the National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {TOTAL: "All taxes and contributions", **PARTS})}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat; the ranking,
    VAT's share of the total and the row for all other taxes are our calculation. Taxes collected for the EU's
    own budget are included.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {ds}", "url": tp.BROWSER.format(ds),
                          "retrieved": meta["retrieved"]}}
    return page(f"Taxes in Bulgaria: {pct(cur['value'])} of GDP in {y}", lead, PATH, body), summary
