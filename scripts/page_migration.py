"""The migration page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/migration/ (NSI) and, for the EU
comparison, from data/population/ (Eurostat demo_gind)."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import protection
import viz
import ranks
from chart import line_chart
from common import ROOT
from eurostat import load_csv

DATA_DIR = ROOT / "data" / "migration"
POP_DIR = ROOT / "data" / "population"
PATH = "/migration/"
EU_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/demo_gind/default/table?lang=en"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def num(v: float) -> str:
    return f"{v:,.0f}".replace("-", "−")


def signed(v: float) -> str:
    return ("+" if v > 0 else "") + num(v)


def share(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%"


def rate(v: float) -> str:
    return f"{v:+.1f}".replace("-", "−")


def _read(name: str, ints: tuple[str, ...]) -> list[dict]:
    with (DATA_DIR / name).open(newline="") as f:
        return [{**r, "year": int(r["year"]), **{k: float(r[k]) for k in ints}} for r in csv.DictReader(f)]


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    totals = _read("international_migration.csv", ("immigrants", "emigrants", "net"))
    ages = _read("international_migration_by_age.csv", ("immigrants", "emigrants", "net"))
    cit = _read("international_migration_by_citizenship.csv", ("total", "bulgarian", "other", "eu", "non_eu"))
    pop, pop_meta = {}, {}
    if (POP_DIR / "population_change.csv").exists():
        for r in load_csv(POP_DIR / "population_change.csv"):
            pop.setdefault((r["geo"], r["indic_de"]), {})[r["period"]] = r
        pop_meta = json.loads((POP_DIR / "meta.json").read_text())
    return totals, ages, cit, pop, meta, pop_meta


def years(totals: list[dict], sex: str = "total") -> list[dict]:
    return sorted((r for r in totals if r["sex"] == sex), key=lambda r: r["year"])


def positive_since(series: list[dict]) -> int | None:
    """First year of the run of positive net migration that reaches the latest year."""
    start = None
    for r in reversed(series):
        if r["net"] <= 0:
            break
        start = r["year"]
    return start


def eu_ranked(pop: dict, year: int) -> list[tuple[str, float]]:
    vals = {g: s[str(year)]["value"] for (g, ind), s in pop.items()
            if ind == "CNMIGRATRT" and str(year) in s}
    return ranks.order(vals, high_first=True)


def sentences(totals: list[dict], cit: list[dict], pop: dict) -> tuple[str, list[str]]:
    s = years(totals)
    cur = s[-1]
    y = cur["year"]
    lead = (f"In {y}, {num(cur['immigrants'])} people moved to Bulgaria from abroad and "
            f"{num(cur['emigrants'])} moved away, according to the National Statistical Institute "
            f"(NSI). That made a net gain of {num(cur['net'])} people."
            if cur["net"] > 0 else
            f"In {y}, {num(cur['immigrants'])} people moved to Bulgaria from abroad and "
            f"{num(cur['emigrants'])} moved away, according to the National Statistical Institute "
            f"(NSI). That made a net loss of {num(abs(cur['net']))} people.")
    rest = []
    since = positive_since(s)
    if since and since < y:
        rest.append(f"More people have moved in than out every year since {since}.")
    imm = next((c for c in cit if c["year"] == y and c["flow"] == "immigrants"), None)
    if imm:
        rest.append(f"Of those who arrived, {share(imm['bulgarian'], imm['total'])} were Bulgarian "
                    f"citizens, {share(imm['eu'], imm['total'])} citizens of other EU countries and "
                    f"{share(imm['non_eu'], imm['total'])} citizens of countries outside the EU.")
    jan = pop.get(("BG", "JAN"), {})
    nat = pop.get(("BG", "NATGROW"), {}).get(str(y))
    a, b = jan.get(str(y)), jan.get(str(y + 1))
    if a and b and nat and b["value"] < a["value"] and nat["value"] < 0 and cur["net"] > 0:
        rest.append(f"The gain did not stop the population from shrinking: deaths outnumbered births by "
                    f"{num(abs(nat['value']))}, and Bulgaria had {num(a['value'] - b['value'])} fewer "
                    f"residents on January 1, {y + 1} than a year earlier.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    totals, ages, cit, pop, meta, pop_meta = load()
    e = html.escape
    s = years(totals)
    cur = s[-1]
    y = cur["year"]
    lead, rest = sentences(totals, cit, pop)

    pts = lambda k: [{"period": str(r["year"]), "value": r[k], "status": ""} for r in s]  # noqa: E731
    series = [{"name": "Moved to Bulgaria", "key": "bg", "points": pts("immigrants")},
              {"name": "Moved abroad", "key": "ea", "points": pts("emigrants")}]
    title = f"People who moved to and from Bulgaria, {s[0]['year']} to {y}"
    opts = dict(tick_fmt=lambda t: f"{t / 1000:g}k" if t else "0", value_fmt=num, hover_label=str)
    chart = (line_chart(series, title, 720, 360, "wide",
                        x_label=lambda p: p if int(p) % 5 == 0 else None, **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          x_label=lambda p: p if int(p) % 5 == 0 else None, **opts))

    # EU comparison: Eurostat's crude rate of net migration plus adjustment.
    eu_year = max((int(p) for p in pop.get(("BG", "CNMIGRATRT"), {})), default=None)
    ranked = eu_ranked(pop, eu_year) if eu_year else []
    eu_block = ""
    if ranked:
        bg_rate = pop[("BG", "CNMIGRATRT")][str(eu_year)]["value"]
        eu = pop.get(("EU27_2020", "CNMIGRATRT"), {}).get(str(eu_year))
        place = ranks.phrase(ranked, "highest")
        eu_txt = f" The EU figure was {rate(eu['value'])}." if eu else ""
        flagged = sorted({g for g, _v in ranked if pop[(g, "CNMIGRATRT")][str(eu_year)]["status"]})
        names = ["the Netherlands" if ranks.COUNTRY[g] == "Netherlands" else ranks.COUNTRY[g] for g in flagged]
        flag_note = (" Figures for " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0])
                     + " are estimated or provisional." if names else "")
        eu_block = f"""
  <section class="block">
    <h2>Net migration across the EU, {eu_year}</h2>
    <p>To compare countries of different sizes, Eurostat gives net migration per 1,000 residents.
    Bulgaria's figure for {eu_year} was {rate(bg_rate)}, {e(place)}.{eu_txt}</p>
    {embed.visual("migration-eu", PATH, f"Net migration across the EU, {eu_year}", f"""<ol class="ranking">
{ranks.bars(ranked, rate)}
    </ol>""",
                  legend=f"Net migration plus statistical adjustment, per 1,000 residents.{flag_note}",
                  source=f"Eurostat, dataset {pop_meta.get('dataset', 'demo_gind')}, retrieved {fmt_date(pop_meta.get('retrieved', ''))}", source_url=EU_BROWSER)}
    <p class="note">Net migration plus statistical adjustment, per 1,000 residents, from the highest
    to the lowest.{flag_note}{ranks.missing(ranked, str(eu_year))}</p>
  </section>"""

    # Who moves: citizenship, latest year.
    ci = {c["flow"]: c for c in cit if c["year"] == y}
    cit_block = ""
    if len(ci) == 2:
        i, o = ci["immigrants"], ci["emigrants"]
        rows = [("Bulgarian citizens", "bulgarian"), ("Citizens of other EU countries", "eu"),
                ("Citizens of countries outside the EU", "non_eu")]
        crow = "\n".join(
            f'<tr><th scope="row">{lab}</th><td>{num(i[k])}</td><td>{num(o[k])}</td>'
            f'<td>{signed(i[k] - o[k])}</td></tr>' for lab, k in rows)
        bg_hist = [(c["year"], c) for c in cit if c["flow"] == "immigrants"]
        bg_out = {c["year"]: c for c in cit if c["flow"] == "emigrants"}
        first = bg_hist[0][0] if bg_hist else y
        cit_block = f"""
  <section class="block">
    <h2>Who moved in and who moved out, {y}</h2>
    <p>{num(i['bulgarian'])} Bulgarian citizens moved to Bulgaria from abroad in {y} and
    {num(o['bulgarian'])} moved away, so for Bulgarians alone the balance was {signed(i['bulgarian'] - o['bulgarian'])}.
    Among people who moved abroad, {share(o['bulgarian'], o['total'])} were Bulgarian citizens.
    NSI counts as non-EU citizens also stateless people and people whose citizenship is unknown.</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Citizenship</th><th scope="col">Moved to Bulgaria</th><th scope="col">Moved abroad</th><th scope="col">Balance</th></tr></thead>
      <tbody>
{crow}
        <tr class="total"><th scope="row">All</th><td>{num(i['total'])}</td><td>{num(o['total'])}</td><td>{signed(i['total'] - o['total'])}</td></tr>
      </tbody>
    </table>
    </div>
    <p class="note">NSI has published migration by citizenship since {first}.</p>
  </section>"""
        hist_rows = "\n".join(
            f'<tr><th scope="row">{yr}</th><td>{num(c["bulgarian"])}</td>'
            f'<td>{num(bg_out[yr]["bulgarian"]) if yr in bg_out else "n/a"}</td>'
            f'<td>{num(c["eu"])}</td><td>{num(c["non_eu"])}</td></tr>'
            for yr, c in reversed(bg_hist))
        cit_block += f"""
  <section class="block">
    <h2>Arrivals by citizenship since {first}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgarians arriving</th><th scope="col">Bulgarians leaving</th><th scope="col">Other EU citizens arriving</th><th scope="col">Non-EU citizens arriving</th></tr></thead>
      <tbody>
{hist_rows}
      </tbody>
    </table>
    </div>
  </section>"""

    # Ages, latest year.
    ag = [a for a in ages if a["year"] == y]
    age_block = ""
    if ag:
        neg = [a["age"] for a in ag if a["net"] < 0]
        top = max(ag, key=lambda a: a["immigrants"])
        neg_txt = (f" More people left than arrived only in the age group"
                   f"{'s ' + ', '.join(neg[:-1]) + ' and ' + neg[-1] if len(neg) > 1 else ' ' + neg[0]}."
                   if neg else " In every age group more people arrived than left.")
        arow = "\n".join(f'<tr><th scope="row">{e(a["age"])}</th><td>{num(a["immigrants"])}</td>'
                         f'<td>{num(a["emigrants"])}</td><td>{signed(a["net"])}</td></tr>' for a in ag)
        age_block = f"""
  <section class="block">
    <h2>Migrants by age, {y}</h2>
    <p>The largest group of people moving to Bulgaria was aged {e(top['age'])}, with
    {num(top['immigrants'])} arrivals.{neg_txt}</p>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Age</th><th scope="col">Moved to Bulgaria</th><th scope="col">Moved abroad</th><th scope="col">Balance</th></tr></thead>
      <tbody>
{arow}
      </tbody>
    </table>
    </div>
  </section>"""

    eu_rate = pop.get(("BG", "CNMIGRATRT"), {})
    trows = "\n".join(
        f'<tr><th scope="row">{r["year"]}</th><td>{num(r["immigrants"])}</td><td>{num(r["emigrants"])}</td>'
        f'<td>{signed(r["net"])}</td>'
        f'<td>{rate(eu_rate[str(r["year"])]["value"]) if str(r["year"]) in eu_rate else "n/a"}</td></tr>'
        for r in reversed(s))

    am, cm = meta["age"], meta["citizenship"]
    pop_dd = ""
    if pop_meta:
        pop_dd = (f'<dt>EU comparison</dt><dd>Eurostat, <a href="{EU_BROWSER}">{e(pop_meta.get("dataset_label", ""))}</a>, '
                  f'code {e(pop_meta.get("dataset", "demo_gind"))}, crude rate of net migration plus statistical '
                  f'adjustment (CNMIGRATRT). Updated by Eurostat {fmt_date(pop_meta.get("eurostat_updated", ""))}, '
                  f'retrieved {fmt_date(pop_meta.get("retrieved", ""))}.</dd>')

    _trend = viz.trend([], [r["net"] for r in s], mode="bars",
                       caption=f"Net migration, {s[0]['year']} to {y}: red more arrivals, green more departures")
    body = f"""
<article class="indicator">
  {nav.kicker("migration")}
  <h1>Migration to and from Bulgaria</h1>
  <section class="hero">
    {embed.headline("migration-headline", PATH, "Net migration to Bulgaria", f"""
      <span class="num">{signed(cur['net'])}</span>
      <span class="num-label">Net migration, {y}: people who moved to Bulgaria minus people who moved abroad</span>
      {_trend}""",
                    like="migration")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Arrivals and departures since {s[0]['year']}</h2>
    {embed.block("migration", PATH, title,
                 '<span class="key s-bg"></span>Moved to Bulgaria <span class="key s-ea"></span>Moved abroad '
                 '<span class="hint">People who declared a move of their address, per year.</span>',
                 chart, f"National Statistical Institute (NSI), {am['file']}, retrieved {fmt_date(meta['retrieved'])}",
                 am["page"])}
  </section>
{eu_block}
{cit_block}
{age_block}
{protection.section(PATH, fmt_date) if protection.available() else ""}

  <section class="block two">
    <div>
      <h2>How NSI counts migrants</h2>
      <p>NSI counts a person as a migrant when they declare that their present address has moved
      from Bulgaria to another country, or from abroad to Bulgaria. Many people who go to work or
      study abroad never declare it, so the number of people leaving is lower than the real one,
      and the yearly count can rise or fall with how many people report their move.</p>
    </div>
    <div>
      <h2>Why Eurostat's figure looks different</h2>
      <p>Eurostat's comparison uses net migration plus statistical adjustment: the change in
      population that births and deaths do not explain. From 2022 on it equals NSI's net figure.
      For 2013 to 2021 the two differ, in some years by tens of thousands, because Eurostat's
      figure also takes in NSI's revision of the population for 2012 to 2021 after the 2021
      census. See the <a href="/population/">population page</a> for births, deaths
      and the total number of residents.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Moved to Bulgaria</th><th scope="col">Moved abroad</th><th scope="col">Net migration</th><th scope="col">Eurostat, per 1,000 residents</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/migration-international.csv" download>Download yearly totals as CSV</a> &middot; <a href="/data/migration-by-citizenship.csv" download>by citizenship</a> &middot; <a href="/data/migration-by-age.csv" download>by age</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>National Statistical Institute (NSI), <a href="{e(meta['page'])}">Migration</a></dd>
      <dt>Arrivals, departures and ages</dt><dd><a href="{e(am['page'])}">{e(am['title'])}</a>, file <a href="{e(am['url'])}">{e(am['file'])}</a>, both sexes.</dd>
      <dt>Citizenship</dt><dd><a href="{e(cm['page'])}">{e(cm['title'])}</a>, file <a href="{e(cm['url'])}">{e(cm['file'])}</a>, "Total" row of each year.</dd>
      {pop_dd}
      {protection.source_row(fmt_date) if protection.available() else ""}
      <dt>Latest year</dt><dd>{y}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Counts are those published by NSI; the shares,
    the balances by citizenship and the EU ranking are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The data is from the National Statistical
    Institute of Bulgaria and from Eurostat (&copy; European Union, reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>).</p>
  </section>
</article>
"""
    summary = {"value": cur["net"], "period": str(y), "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"National Statistical Institute (NSI), {am['file']}", "url": am["page"],
                          "retrieved": meta["retrieved"]}}
    page_title = f"Migration in Bulgaria: net {signed(cur['net'])} people in {y}"
    return page(page_title, lead, PATH, body), summary
