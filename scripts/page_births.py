"""The births and families page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/births/."""
from __future__ import annotations

import html

import embed
import nav
import ranks
import topic_page as tp
import viz
from common import ROOT
from fetch_births import WOMEN_GROUPS

DATA_DIR = ROOT / "data" / "births"
PATH = "/births-and-families/"
RATE = "fertility"
TEEN = "teen_births"     # worked out here: births to mothers under 20, % of all births
WOMEN = "women_15_49"    # worked out here: women aged 15 to 49 on January 1


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def derive(by: dict) -> dict:
    """Add the two series that we work out from the stored ones."""
    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}
    geos = {g for k, g in by if k == "births_all"}
    for g in geos:
        a, b, c = (idx.get((k, g), {}) for k in ("births_all", "births_10_14", "births_15_19"))
        out = [{"series": TEEN, "geo": g, "period": p, "status": a[p]["status"],
                "value": 100 * (b[p]["value"] + c[p]["value"]) / a[p]["value"]}
               for p in sorted(set(a) & set(b) & set(c)) if a[p]["value"]]
        if out:
            by[(TEEN, g)] = out
    groups = [idx.get((f"women_{a}", "BG"), {}) for a in WOMEN_GROUPS]
    full = sorted(set.intersection(*(set(g) for g in groups)))
    if full:
        by[(WOMEN, "BG")] = [{"series": WOMEN, "geo": "BG", "period": p, "status": "",
                              "value": sum(g[p]["value"] for g in groups)} for p in full]
    return by


def load():
    by, meta = tp.read(DATA_DIR)
    return derive(by), meta


def rate(v: float) -> str:
    return f"{v:.2f}"


def pct(v: float) -> str:
    return f"{v:.1f}%"


def age(v: float) -> str:
    return f"{v:.1f} years"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(RATE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead = (f"At {y} birth rates, a woman in Bulgaria would have {rate(cur['value'])} children on average "
            f"over her life{tp.est(cur)}")
    ph = tp.rank_phrase(by, RATE, y, "highest")
    lead += f", {ph}." if ph else "."
    rest = []
    b = by.get(("births", "BG"))
    if b:
        last = b[-1]
        low = min(b, key=lambda r: r["value"])
        s = f"In {last['period']}, {last['value']:,.0f} babies were born in the country{tp.est(last)}"
        if low is last:
            s += f", the fewest in Eurostat's records, which go back to {b[0]['period']}"
        rest.append(s + ".")
    rest.append("A rate of about 2.1 children per woman is needed to keep a population the same size without "
                "migration.")
    return lead, rest


def fewer_births_text(by: dict) -> str:
    """Why births fall while the rate per woman is among the highest: fewer women of that age."""
    b, w = by.get(("births", "BG")), by.get((WOMEN, "BG"))
    if not b or not w:
        return ""
    y = min(b[-1]["period"], w[-1]["period"])
    old = str(int(y) - 15)
    b1, b0, w1, w0 = tp.at(b, y), tp.at(b, old), tp.at(w, y), tp.at(w, old)
    if not all((b1, b0, w1, w0)):
        return ""
    db, dw = 100 * (b1["value"] / b0["value"] - 1), 100 * (w1["value"] / w0["value"] - 1)
    if db >= 0 or dw >= 0:
        return ""
    return (f"Bulgaria had {abs(db):.0f}% fewer births in {y} than in {old}. The number of women aged 15 to 49 "
            f"fell by {abs(dw):.0f}% over the same years, from {w0['value'] / 1e6:.2f} million to "
            f"{w1['value'] / 1e6:.2f} million, so there are fewer possible mothers even though each of them has "
            f"more children than in most of the EU.")


def eu_part(by: dict, key: str, y: str, fmt) -> str:
    eu = tp.at(by.get((key, tp.EU), []), y)
    return f", against {fmt(eu['value'])} across the EU" if eu else ""


def outside_text(by: dict) -> str:
    s = by[("outside_marriage", "BG")]
    cur, y = s[-1], s[-1]["period"]
    out = (f"In {y}, {pct(cur['value'])} of babies in Bulgaria were born to parents who were not married "
           f"to each other{eu_part(by, 'outside_marriage', y, pct)}.")
    ph = tp.rank_phrase(by, "outside_marriage", y, "highest")
    if ph:
        out += f" That is {ph}."
    old = next((r for r in s if r["period"] == "1990"), None)
    if old:
        out += f" In 1990 the share was {pct(old['value'])}."
    m = by.get(("marriages", "BG"))
    if m:
        out += (f" There were {m[-1]['value']:.1f} marriages for every 1,000 people in {m[-1]['period']}"
                f"{eu_part(by, 'marriages', m[-1]['period'], lambda v: f'{v:.1f}')}.")
    return out


def first_text(by: dict) -> str:
    s = by[("first_birth_age", "BG")]
    cur, y = s[-1], s[-1]["period"]
    out = (f"Women in Bulgaria who had their first child in {y} were {age(cur['value'])} old on average"
           f"{eu_part(by, 'first_birth_age', y, age)}.")
    r = tp.ranked(by, "first_birth_age", y)
    ph = ranks.phrase(r, "youngest average")
    if ph and not ph.startswith("number"):
        out += f" That is {ph}."
    if s[0]["period"] < y:
        out += f" In {s[0]['period']} the average was {age(s[0]['value'])}."
    return out


def teen_text(by: dict) -> str:
    s = by.get((TEEN, "BG"))
    if not s:
        return ""
    cur, y = s[-1], s[-1]["period"]
    out = (f"Mothers under 20 had {pct(cur['value'])} of all babies born in Bulgaria in {y}"
           f"{eu_part(by, TEEN, y, pct)}.")
    ph = tp.rank_phrase(by, TEEN, y, "highest")
    if ph:
        out += f" That share is {ph}."
    ten = tp.at(s, str(int(y) - 10))
    if ten:
        out += f" Ten years earlier it was {pct(ten['value'])}."
    return out


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(RATE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])

    title = f"Children per woman, Bulgaria and EU, {start} to {y}"
    eu = by.get((RATE, tp.EU), [])
    eu_note = ""
    if eu and eu[-1]["period"] < y:
        eu_note = (f'<p class="note">The EU line covers {eu[0]["period"]} to {eu[-1]["period"]}, the years for which '
                   f'Eurostat gives an EU rate in this table.</p>')
    b = by[("births", "BG")]
    btitle = f"Babies born in Bulgaria each year, {b[0]['period']} to {b[-1]['period']}"

    fy = by[("first_birth_age", "BG")][-1]["period"]
    oy = by[("outside_marriage", "BG")][-1]["period"]
    first = tp.ranking_block(
        by, "first_birth_age", fy, "How old mothers are when they have their first child",
        first_text(by) + " Countries are listed from the youngest mothers to the oldest.", lambda v: f"{v:.1f}",
        f"Average age of women at the birth of their first child, in years, {fy}.", high_first=False,
        slug="first-birth-age-eu", path=PATH, title=f"Average age at first birth across the EU, {fy}",
        source=src("first_birth_age"))
    outside = tp.ranking_block(
        by, "outside_marriage", oy, "Most babies are born outside marriage",
        outside_text(by) + " Countries are listed from the highest share to the lowest.", pct,
        f"Share of babies born outside marriage, {oy}.", slug="births-outside-marriage-eu", path=PATH,
        title=f"Babies born outside marriage across the EU, {oy}", source=src("outside_marriage")) \
        if by[("outside_marriage", "BG")][-1]["value"] > 50 else ""
    teen = ""
    if (TEEN, "BG") in by:
        ty = by[(TEEN, "BG")][-1]["period"]
        teen = tp.ranking_block(
            by, TEEN, ty, "Babies born to mothers under 20",
            teen_text(by) + " Countries are listed from the highest share to the lowest.", pct,
            f"Births to mothers aged 10 to 19 as a share of all births, {ty}.", slug="teen-births-eu", path=PATH,
            title=f"Babies born to mothers under 20 across the EU, {ty}", source=src("births_15_19"))

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, p, fmt, geo="BG"):
        r = idx.get((key, geo), {}).get(p)
        return fmt(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{r["value"]:,.0f}</td>'
        f'<td>{cell(RATE, r["period"], rate)}</td>'
        f'<td>{cell("first_birth_age", r["period"], lambda v: f"{v:.1f}")}</td>'
        f'<td>{cell("outside_marriage", r["period"], pct)}</td>'
        f'<td>{cell("marriages", r["period"], lambda v: f"{v:.1f}")}</td></tr>'
        for r in reversed(b) if r["period"] >= "1990")
    trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("births")}
  <h1>Births and families in Bulgaria</h1>
  <section class="hero">
    {embed.headline("births-headline", PATH, "Children per woman in Bulgaria", f"""
      <span class="num">{rate(cur['value'])}</span>
      <span class="num-label">Children per woman, {y}{tp.est(cur)}</span>
      {trend}""",
                    like="fertility")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Children per woman since {start}, Bulgaria and the EU</h2>
    {embed.block("fertility", PATH, title, tp.legend(eu=bool(eu), hint="Total fertility rate, live births per woman."),
                 tp.bg_eu_chart(by, RATE, title, rate, tick_fmt=lambda v: f"{v:g}", every=10), src(RATE), url(RATE))}
    {eu_note}
  </section>
{tp.ranking_block(by, RATE, y, f"Children per woman across the EU, {y}", "Countries are listed from the highest rate to the lowest.", rate, f"Total fertility rate, live births per woman, {y}.",
                  slug="fertility-eu", path=PATH, title=f"Children per woman across the EU, {y}", source=src(RATE))}

  <section class="block">
    <h2>Fewer babies each year</h2>
    <p>{e(fewer_births_text(by))}</p>
    {embed.block("births", PATH, btitle, tp.legend(eu=False, hint="Babies born alive in Bulgaria."),
                 tp.bg_eu_chart(by, "births", btitle, lambda v: f"{v:,.0f}", tick_fmt=lambda v: f"{v / 1000:g}k",
                                floor_zero=True, every=10), src("births"), url("births"))}
  </section>
{first}
{teen}
{outside}

  <section class="block two">
    <div>
      <h2>What children per woman means</h2>
      <p>The figure, which statisticians call the total fertility rate, adds up the birth rates of women
      at every age from 15 to 49 in one year. It shows how many children a woman would have if those
      rates never changed. When women have children later than before, the figure drops for a while even
      if they end up with as many children.</p>
    </div>
    <div>
      <h2>Births and the size of the population</h2>
      <p>The number of births depends on how many children women have and on how many women there are.
      The generations born in Bulgaria in the 1990s are small and many people have moved abroad. The
      whole balance of births, deaths and migration is on the
      <a href="/population/">population</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year in Bulgaria</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Births</th><th scope="col">Children per woman</th><th scope="col">Mother's age at first birth</th><th scope="col">Born outside marriage</th><th scope="col">Marriages per 1,000 people</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/births-and-families.csv" download>Download as CSV</a> (all EU countries where available)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from data sent by the National Statistical Institute for Bulgaria</dd>
      {tp.source_rows(meta, fmt_date, {RATE: "Children per woman", "births": "Births", "first_birth_age": "Age at first birth", "outside_marriage": "Births outside marriage", "marriages": "Marriages", "births_15_19": "Births by the mother's age", "women_15": "Women by age"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat. The rankings, the
    share of births to mothers under 20, the total of women aged 15 to 49 and the changes over time are our
    calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series'][RATE]['dataset']}", "url": url(RATE),
                          "retrieved": meta["retrieved"]}}
    return page(f"Births in Bulgaria: {rate(cur['value'])} children per woman in {y}", lead, PATH, body), summary
