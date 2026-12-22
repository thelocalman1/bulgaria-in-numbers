"""The waste and recycling page. build_site passes in its shared page() wrapper. No figures are
typed here; every number comes from data/waste/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "waste"
PATH = "/waste-and-recycling/"
RATE, CIRCULAR, WASTE, LANDFILL = "municipal_recycling", "circular_use", "municipal_waste", "municipal_landfill"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def kg(v: float) -> str:
    return f"{v:.0f} kg"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(RATE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    eu = tp.at(by.get((RATE, tp.EU), []), y)
    lead = f"In {y}, {pct(cur['value'])} of municipal waste in Bulgaria was recycled or composted{tp.est(cur)}"
    lead += f", compared with {pct(eu['value'])} across the EU." if eu else "."
    rest = []
    ph = tp.place(by, RATE, y)
    if ph:
        rest.append(f"Bulgaria's rate was {ph}.")
    peak = max(bg, key=lambda r: r["value"])
    if peak["period"] != y and peak["value"] - cur["value"] >= 1:
        rest.append(f"The highest rate on record was {pct(peak['value'])}, in {peak['period']}.")
    w = tp.at(by.get((WASTE, "BG"), []), y)
    if w:
        s = f"Each person in Bulgaria accounted for {kg(w['value'])} of municipal waste in {y}"
        lf = tp.at(by.get((LANDFILL, "BG"), []), y)
        s += f", of which {kg(lf['value'])} went to landfill." if lf else "."
        rest.append(s)
    return lead, rest


def circular_sentence(by: dict) -> str:
    c = by[(CIRCULAR, "BG")][-1]
    s = f"Of all the materials used by Bulgaria's economy in {c['period']}, {pct(c['value'])} came from recycled waste{tp.est(c)}"
    eu = tp.at(by.get((CIRCULAR, tp.EU), []), c["period"])
    s += f", against {pct(eu['value'])} in the EU." if eu else "."
    ph = tp.place(by, CIRCULAR, c["period"])
    return s + (f" Bulgaria's share was {ph}." if ph else "")


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(RATE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    got = f"retrieved {fmt_date(meta['retrieved'])}"
    ds = meta["series"][RATE]["dataset"]
    src = f"Eurostat, dataset {ds}, {got}"
    title = f"Share of municipal waste recycled, Bulgaria and EU, {start} to {y}"

    circular = ""
    if by.get((CIRCULAR, "BG")):
        cy = by[(CIRCULAR, "BG")][-1]["period"]
        cds = meta["series"][CIRCULAR]["dataset"]
        circular = tp.ranking_block(
            by, CIRCULAR, cy, f"Recycled materials in the whole economy, {cy}",
            circular_sentence(by) + " Countries are listed from the highest share to the lowest.", pct,
            f"Share of all materials used that comes from recycled waste, {cy}. Eurostat calls it the circular material use rate.",
            slug="recycled-materials-eu", path=PATH, title=f"Recycled materials as a share of all materials used across the EU, {cy}",
            source=f"Eurostat, dataset {cds}, {got}")

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, geo, p, fmt=pct):
        r = idx.get((key, geo), {}).get(p)
        return fmt(r["value"]) if r else "n/a"
    years = sorted({r["period"] for k in (RATE, CIRCULAR) for r in by.get((k, "BG"), [])}, reverse=True)
    trows = "\n".join(
        f'<tr><th scope="row">{p}</th><td>{cell(RATE, "BG", p)}</td><td>{cell(RATE, tp.EU, p)}</td>'
        f'<td>{cell(WASTE, "BG", p, kg)}</td><td>{cell(LANDFILL, "BG", p, kg)}</td>'
        f'<td>{cell(CIRCULAR, "BG", p)}</td><td>{cell(CIRCULAR, tp.EU, p)}</td></tr>' for p in years)
    trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("waste")}
  <h1>Waste and recycling in Bulgaria</h1>
  <section class="hero">
    {embed.headline("recycling-headline", PATH, "Recycling in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Share of municipal waste recycled or composted, {y}{tp.est(cur)}</span>
      {trend}""",
                    like="recycling")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Recycling since {start}, Bulgaria and the EU</h2>
    {embed.block("recycling", PATH, title, tp.legend(hint="Share of municipal waste recycled or composted, %."),
                 tp.bg_eu_chart(by, RATE, title, pct, tick_fmt=lambda v: f"{v:g}%", floor_zero=True), src,
                 tp.BROWSER.format(ds))}
  </section>
{tp.ranking_block(by, RATE, y, f"Municipal waste recycled across the EU, {y}", "Countries are listed from the highest share to the lowest.", pct, f"Share of municipal waste recycled or composted, {y}.",
                  slug="recycling-eu", path=PATH, title=f"Share of municipal waste recycled across the EU, {y}", source=src)}
{circular}

  <section class="block two">
    <div>
      <h2>What counts as municipal waste</h2>
      <p>Municipal waste is what households throw away, along with similar waste from shops, offices and
      schools that municipalities collect. Waste from factories, mines and building sites is not
      part of it.</p>
    </div>
    <div>
      <h2>Two ways to measure recycling</h2>
      <p>The recycling rate starts from the trash that municipalities collect and shows how much of it is
      recycled. The share of recycled materials starts from everything the economy uses, including fuel,
      stone and metal ores, so in most countries it is much lower.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Municipal waste recycled, Bulgaria</th><th scope="col">Municipal waste recycled, EU</th><th scope="col">Municipal waste per person, Bulgaria</th><th scope="col">Sent to landfill per person, Bulgaria</th><th scope="col">Recycled materials used, Bulgaria</th><th scope="col">Recycled materials used, EU</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/waste-and-recycling.csv" download>Download as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data reported by each country</dd>
      {tp.source_rows(meta, fmt_date, {RATE: "Municipal waste recycled", CIRCULAR: "Recycled materials used", WASTE: "Municipal waste", LANDFILL: "Sent to landfill"})}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat; the
    rankings are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {ds}", "url": tp.BROWSER.format(ds),
                          "retrieved": meta["retrieved"]}}
    return page(f"Recycling in Bulgaria: {pct(cur['value'])} of municipal waste in {y}", lead, PATH, body), summary
