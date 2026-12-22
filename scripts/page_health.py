"""The health page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/health/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "health"
PATH = "/health/"
LE = "life_expectancy_T"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def yrs(v: float) -> str:
    return f"{v:.1f} years"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(LE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    eu = tp.at(by.get((LE, tp.EU), []), y)
    lead = f"A baby born in Bulgaria in {y} could expect to live {yrs(cur['value'])}{tp.est(cur)}"
    if eu:
        lead += f", {tp.compare(cur['value'], eu['value'], 'years', more='more', less='fewer')} the EU average of {yrs(eu['value'])}"
    lead += "."
    rest = []
    ph = tp.rank_phrase(by, LE, y, "lowest")
    if ph:
        rest.append(f"That is {ph}.")
    m, f = tp.at(by.get(("life_expectancy_M", "BG"), []), y), tp.at(by.get(("life_expectancy_F", "BG"), []), y)
    if m and f:
        rest.append(f"Women can expect to live {f['value'] - m['value']:.1f} years longer than men, "
                    f"{yrs(f['value'])} against {yrs(m['value'])}.")
    ten = tp.at(bg, str(int(y) - 10))
    if ten:
        d = cur["value"] - ten["value"]
        rest.append(f"Ten years earlier, in {ten['period']}, the figure was {yrs(ten['value'])}, so it has "
                    f"{'risen' if d > 0 else 'fallen'} by {abs(d):.1f} years." if abs(d) >= 0.05 else
                    f"It is about the same as ten years earlier, in {ten['period']}.")
    return lead, rest


def spending_text(by: dict) -> str:
    s = by.get(("health_spending_gdp", "BG"))
    if not s:
        return ""
    cur, y = s[-1], s[-1]["period"]
    eu = tp.at(by.get(("health_spending_gdp", tp.EU), []), y)
    out = f"Bulgaria spent the equivalent of {cur['value']:.1f}% of its GDP on health care in {y}{tp.est(cur)}"
    if eu:
        out += f", against {eu['value']:.1f}% across the EU"
    out += "."
    o = by.get(("out_of_pocket", "BG"))
    if o:
        oc = o[-1]
        out += (f" Households paid {oc['value']:.0f}% of all health spending out of their own pockets in "
                f"{oc['period']}{tp.est(oc)}, for example for medicines, dental care and fees not covered by "
                f"the National Health Insurance Fund.")
        ph = tp.rank_phrase(by, "out_of_pocket", oc["period"], "highest")
        if ph:
            out += f" That share was {ph}."
    return out


def hospital_text(by: dict) -> str:
    cur = by[("hospital_stays", "BG")][-1]
    y = cur["period"]
    s = (f"For every 100 people living in Bulgaria there were {cur['value'] / 1000:.1f} hospital stays of at "
         f"least one night in {y}{tp.est(cur)}.")
    ph = tp.place(by, "hospital_stays", y)
    if ph:
        s += f" That was {ph}."
    d = tp.at(by.get(("hospital_days", "BG"), []), y)
    if d:
        s += f" The average stay lasted {d['value']:.1f} days."
    return s + " One person can be counted several times in a year."


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(LE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    title = f"Life expectancy at birth, Bulgaria and EU, {start} to {y}"
    le_chart = tp.bg_eu_chart(by, LE, title, yrs)
    m_le = meta["series"][LE]

    blocks = []
    st = spending_text(by)
    if st:
        blocks.append(f"""
  <section class="block">
    <h2>Who pays for health care</h2>
    <p>{e(st)}</p>
  </section>""")
        blocks.append(tp.ranking_block(
            by, "out_of_pocket", by[("out_of_pocket", "BG")][-1]["period"],
            "Share paid directly by households, across the EU",
            "Countries are listed from the highest share to the lowest.",
            lambda v: f"{v:.0f}%", "Household out-of-pocket payments as a share of current health spending.",
            slug="health-out-of-pocket-eu", path=PATH,
            title=f"Health costs paid directly by households across the EU, {by[('out_of_pocket', 'BG')][-1]['period']}",
            source=f"Eurostat, dataset {meta['series']['out_of_pocket']['dataset']}, retrieved {fmt_date(meta['retrieved'])}"))

    inf = by.get(("infant_mortality", "BG"))
    if inf:
        ic = inf[-1]
        ieu = tp.at(by.get(("infant_mortality", tp.EU), []), ic["period"])
        s = (f"In {ic['period']}, {ic['value']:.1f} of every 1,000 babies born alive in Bulgaria died before "
             f"their first birthday{tp.est(ic)}")
        s += f", compared with {ieu['value']:.1f} across the EU." if ieu else "."
        ph = tp.rank_phrase(by, "infant_mortality", ic["period"], "highest")
        if ph:
            s += f" The rate was {ph}."
        ititle = f"Infant deaths per 1,000 live births, Bulgaria and EU, {inf[0]['period']} to {ic['period']}"
        blocks.append(f"""
  <section class="block">
    <h2>Babies who die before their first birthday</h2>
    <p>{e(s)}</p>
    {embed.block("infant-mortality", PATH, ititle, tp.legend(hint="Deaths under one year per 1,000 live births."),
                 tp.bg_eu_chart(by, "infant_mortality", ititle, lambda v: f"{v:.1f}", floor_zero=True),
                 f"Eurostat, dataset demo_minfind, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format("demo_minfind"))}
  </section>""")

    hs = by.get(("hospital_stays", "BG"))
    if hs:
        hp = hs[-1]["period"]
        hds = meta["series"]["hospital_stays"]["dataset"]
        blocks.append(tp.ranking_block(
            by, "hospital_stays", hp, f"Hospital stays across the EU, {hp}",
            hospital_text(by) + " Countries are listed from the most stays to the fewest.",
            lambda v: f"{v / 1000:.1f}", f"Hospital stays of at least one night per 100 residents, {hp}.",
            slug="hospital-stays-eu", path=PATH, title=f"Hospital stays per 100 residents across the EU, {hp}",
            source=f"Eurostat, dataset {hds}, retrieved {fmt_date(meta['retrieved'])}"))

    un = by.get(("unmet_need", "BG"))
    doc = by.get(("doctors", "BG"))
    side = []
    if un:
        uc = un[-1]
        ueu = tp.at(by.get(("unmet_need", tp.EU), []), uc["period"])
        s = (f"In {uc['period']}, {uc['value']:.1f}% of people aged 16 and over in Bulgaria said they had needed a "
             f"medical examination in the past year but did not get one because it cost too much, was too far "
             f"away or the waiting list was too long{tp.est(uc)}")
        s += f". Across the EU the share was {ueu['value']:.1f}%." if ueu else "."
        side.append(f"<div>\n      <h2>Care people needed but did not get</h2>\n      <p>{e(s)}</p>\n    </div>")
    if doc:
        dc = doc[-1]
        prev = tp.at(doc, str(int(dc["period"]) - 10))
        s = f"Bulgaria had {dc['value']:.0f} doctors for every 100,000 people in {dc['period']}{tp.est(dc)}."
        if prev:
            s += f" Ten years earlier there were {prev['value']:.0f}."
        s += (" Bulgaria counts all professionally active doctors, including some who work in administration "
              "or research, while many EU countries count only those treating patients, so the figures are not "
              "compared here.")
        side.append(f"<div>\n      <h2>Doctors</h2>\n      <p>{e(s)}</p>\n    </div>")
    if side:
        blocks.append('\n  <section class="block two">\n    ' + "\n    ".join(side) + "\n  </section>")

    eu_by = {r["period"]: r for r in by.get((LE, tp.EU), [])}
    mby = {r["period"]: r for r in by.get(("life_expectancy_M", "BG"), [])}
    fby = {r["period"]: r for r in by.get(("life_expectancy_F", "BG"), [])}

    def cell(d, p):
        return f'{d[p]["value"]:.1f}' if p in d else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{r["value"]:.1f}</td><td>{cell(fby, r["period"])}</td>'
        f'<td>{cell(mby, r["period"])}</td><td>{cell(eu_by, r["period"])}</td></tr>' for r in reversed(bg))

    _trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("health")}
  <h1>Health in Bulgaria</h1>
  <section class="hero">
    {embed.headline("health-headline", PATH, "Life expectancy in Bulgaria", f"""
      <span class="num">{cur['value']:.1f}</span>
      <span class="num-label">Life expectancy at birth in years, {y}{tp.est(cur)}</span>
      {_trend}""",
                    like="life-expectancy")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Life expectancy since {start}, Bulgaria and the EU</h2>
    {embed.block("life-expectancy", PATH, title, tp.legend(hint="Years a newborn can expect to live."),
                 le_chart, f"Eurostat, dataset {m_le['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format(m_le["dataset"]))}
    <p class="note">The dip in 2020 and 2021 shows the deaths from COVID-19, which hit Bulgaria harder than most EU countries.</p>
  </section>
{tp.ranking_block(by, LE, y, f"Life expectancy in {y} across the EU", "Countries are listed from the longest life expectancy to the shortest.", yrs, f"Life expectancy at birth, {y}.",
                  slug="life-expectancy-eu", path=PATH, title=f"Life expectancy across the EU, {y}",
                  source=f"Eurostat, dataset {m_le['dataset']}, retrieved {fmt_date(meta['retrieved'])}")}
{"".join(blocks)}

  <section class="block two">
    <div>
      <h2>What life expectancy means</h2>
      <p>Life expectancy at birth is the number of years a newborn would live if the death rates
      at each age in that year stayed the same for the rest of its life. It sums up the health of
      the whole population in one figure, and it falls quickly in a year with many early deaths,
      as in the pandemic.</p>
    </div>
    <div>
      <h2>Where the figures come from</h2>
      <p>Bulgaria's National Statistical Institute and the Ministry of Health send the data to
      Eurostat, which publishes it in the same way for every EU country. Health spending follows
      the international System of Health Accounts. The figures on care people could not get come
      from the EU survey on income and living conditions.</p>
    </div>
  </section>

  <section class="block">
    <h2>Life expectancy year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria, everyone</th><th scope="col">Women</th><th scope="col">Men</th><th scope="col">EU, everyone</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/health.csv" download>Download all health figures as CSV</a> (all EU countries where available)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data reported by Bulgaria's National Statistical Institute and Ministry of Health</dd>
      {tp.source_rows(meta, fmt_date, {LE: "Life expectancy", "life_expectancy_F": "Life expectancy, women", "life_expectancy_M": "Life expectancy, men", "health_spending_gdp": "Health spending", "out_of_pocket": "Paid by households", "infant_mortality": "Infant mortality", "hospital_stays": "Hospital stays", "hospital_days": "Days in hospital", "unmet_need": "Unmet need for care", "doctors": "Doctors"})}
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat; the
    differences, the rankings and the ten-year comparisons are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {m_le['dataset']}", "url": tp.BROWSER.format(m_le["dataset"]),
                          "retrieved": meta["retrieved"]}}
    return page(f"Health in Bulgaria: life expectancy {cur['value']:.1f} years in {y}", lead, PATH, body), summary
