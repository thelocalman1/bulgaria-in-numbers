"""The education page. build_site passes in its shared page() wrapper.

Figures come from data/education/. The two EU targets for 2030 are typed below with their
source, the Council Resolution on the European Education Area (OJ C 66, 26 February 2021)."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "education"
PATH = "/education/"
EL, TER = "early_leavers", "tertiary_25_34"
# EU-level targets for 2030, Council Resolution 2021/C 66/01, Annex I.
TARGET_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32021G0226(01)"
EL_TARGET = 9.0      # early leavers from education and training: less than 9%
TER_TARGET = 45.0    # tertiary attainment, aged 25 to 34: at least 45%
PISA_TARGET = 15.0   # low-achieving 15-year-olds in reading, mathematics and science: less than 15%
PISA = {"pisa_READ": "Reading", "pisa_EF461": "Mathematics", "pisa_SCI": "Science"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(EL, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    eu = tp.at(by.get((EL, tp.EU), []), y)
    lead = (f"In {y}, {pct(cur['value'])} of young people aged 18 to 24 in Bulgaria had left school "
            f"with no more than a basic education and were not in any education or training{tp.est(cur)}")
    lead += f", compared with {pct(eu['value'])} across the EU." if eu else "."
    rest = []
    ph = tp.rank_phrase(by, EL, y, "highest")
    if ph:
        rest.append(f"Bulgaria's share was {ph}.")
    rest.append(f"The EU aims to bring the share below {EL_TARGET:g}% by 2030, and Bulgaria is "
                f"{'already below' if cur['value'] < EL_TARGET else 'still above'} that level.")
    t = by.get((TER, "BG"))
    if t:
        tc = t[-1]
        teu = tp.at(by.get((TER, tp.EU), []), tc["period"])
        s = f"At the other end, {pct(tc['value'])} of people aged 25 to 34 had a university or college degree in {tc['period']}"
        s += f", against {pct(teu['value'])} in the EU and an EU goal of {TER_TARGET:g}%." if teu else "."
        rest.append(s)
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(EL, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    title = f"Early leavers from education and training, aged 18 to 24, Bulgaria and EU, {start} to {y}"
    m_el = meta["series"][EL]
    blocks = []

    t = by.get((TER, "BG"))
    if t:
        tt = f"People aged 25 to 34 with a university or college degree, Bulgaria and EU, {t[0]['period']} to {t[-1]['period']}"
        blocks.append(f"""
  <section class="block">
    <h2>Young adults with a degree, Bulgaria and the EU</h2>
    {embed.block("degree-holders", PATH, tt, tp.legend(hint="Share of people aged 25 to 34, %."),
                 tp.bg_eu_chart(by, TER, tt, pct, tick_fmt=lambda v: f"{v:g}%", floor_zero=True),
                 f"Eurostat, dataset edat_lfse_03, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format("edat_lfse_03"))}
  </section>""")

    pr = by.get(("pisa_READ", "BG"))
    if pr:
        py = pr[-1]["period"]
        prow = []
        for k, nm in PISA.items():
            b, u = tp.at(by.get((k, "BG"), []), py), tp.at(by.get((k, tp.EU), []), py)
            if b:
                prev = by[(k, "BG")][-2] if len(by[(k, "BG")]) > 1 else None
                prow.append(f'<tr><th scope="row">{nm}</th><td>{pct(b["value"])}</td>'
                            f'<td>{pct(u["value"]) if u else "n/a"}</td>'
                            f'<td>{pct(prev["value"]) + " in " + prev["period"] if prev else "n/a"}</td></tr>')
        rb, ru = pr[-1], tp.at(by.get(("pisa_READ", tp.EU), []), py)
        s = (f"In the OECD's PISA test of {py}, {pct(rb['value'])} of Bulgarian 15-year-olds did not reach the basic "
             f"level in reading")
        s += f", against {pct(ru['value'])} across the EU." if ru else "."
        ph = tp.rank_phrase(by, "pisa_READ", py, "highest")
        if ph:
            s += f" The share was {ph}."
        s += f" The EU aims to bring the share below {PISA_TARGET:g}% in each subject by 2030."
        blocks.append(f"""
  <section class="block">
    <h2>How 15-year-olds do in the PISA test</h2>
    <p>{e(s)}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Subject, {py}</th><th scope="col">Bulgaria, below basic level</th><th scope="col">EU</th><th scope="col">Bulgaria, previous test</th></tr></thead>
      <tbody>{"".join(prow)}</tbody>
    </table></div>
    <p class="note">Share of pupils tested who scored below level 2, which the OECD treats as the basic level needed to take part fully in society.</p>
  </section>""")
        blocks.append(tp.ranking_block(
            by, "pisa_READ", py, f"Weak readers across the EU, PISA {py}",
            "Countries are listed from the highest share of 15-year-olds below the basic level to the lowest.", pct,
            f"15-year-olds below the basic level in reading, PISA {py}, %.", slug="pisa-reading-eu", path=PATH,
            title=f"15-year-olds below the basic level in reading across the EU, PISA {py}",
            source=f"Eurostat, dataset sdg_04_40, retrieved {fmt_date(meta['retrieved'])}"))

    side = []
    sp = by.get(("education_spending_gdp", "BG"))
    if sp:
        sc = sp[-1]
        seu = tp.at(by.get(("education_spending_gdp", tp.EU), []), sc["period"])
        s = (f"The Bulgarian state, including municipalities, spent the equivalent of {pct(sc['value'])} of GDP "
             f"on education in {sc['period']}{tp.est(sc)}")
        s += f", against {pct(seu['value'])} across the EU." if seu else "."
        ph = tp.rank_phrase(by, "education_spending_gdp", sc["period"], "lowest")
        if ph:
            s += f" That was {ph}."
        side.append(f"<div>\n      <h2>What the state spends on schools and universities</h2>\n      <p>{e(s)}</p>\n    </div>")
    al = by.get(("adult_learning", "BG"))
    if al:
        ac = al[-1]
        aeu = tp.at(by.get(("adult_learning", tp.EU), []), ac["period"])
        s = (f"In {ac['period']}, {pct(ac['value'])} of adults aged 25 to 64 in Bulgaria said they had taken part "
             f"in a course or other training in the previous four weeks{tp.est(ac)}")
        s += f", compared with {pct(aeu['value'])} across the EU." if aeu else "."
        ph = tp.rank_phrase(by, "adult_learning", ac["period"], "lowest")
        if ph:
            s += f" That was {ph}."
        side.append(f"<div>\n      <h2>Learning after school</h2>\n      <p>{e(s)}</p>\n    </div>")
    if side:
        blocks.append('\n  <section class="block two">\n    ' + "\n    ".join(side) + "\n  </section>")

    eu_by = {r["period"]: r for r in by.get((EL, tp.EU), [])}
    tby = {r["period"]: r for r in by.get((TER, "BG"), [])}
    teu = {r["period"]: r for r in by.get((TER, tp.EU), [])}

    def cell(d, p):
        return pct(d[p]["value"]) if p in d else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{pct(r["value"])}</td><td>{cell(eu_by, r["period"])}</td>'
        f'<td>{cell(tby, r["period"])}</td><td>{cell(teu, r["period"])}</td></tr>' for r in reversed(bg))

    _trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("education")}
  <h1>Education in Bulgaria</h1>
  <section class="hero">
    {embed.headline("education-headline", PATH, "Early school leavers in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Young people aged 18 to 24 who left school early, {y}{tp.est(cur)}</span>
      {_trend}""",
                    like="early-school-leavers")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Early school leavers since {start}, Bulgaria and the EU</h2>
    {embed.block("early-school-leavers", PATH, title, tp.legend(hint="Share of people aged 18 to 24, %."),
                 tp.bg_eu_chart(by, EL, title, pct, tick_fmt=lambda v: f"{v:g}%", floor_zero=True),
                 f"Eurostat, dataset {m_el['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 tp.BROWSER.format(m_el["dataset"]))}
  </section>
{tp.ranking_block(by, EL, y, f"Early school leavers in {y} across the EU", "Countries are listed from the highest share to the lowest.", pct, f"People aged 18 to 24 with at most lower secondary education who are not in education or training, {y}.",
                  slug="early-school-leavers-eu", path=PATH, title=f"Early school leavers across the EU, {y}",
                  source=f"Eurostat, dataset {m_el['dataset']}, retrieved {fmt_date(meta['retrieved'])}")}
{"".join(blocks)}

  <section class="block two">
    <div>
      <h2>Who counts as an early leaver</h2>
      <p>Eurostat counts people aged 18 to 24 whose highest completed level is lower secondary
      school, which in Bulgaria means the seventh grade, and who were not in any education or
      training in the four weeks before the survey. The figures come from the labor force survey
      that Bulgaria's National Statistical Institute runs every quarter.</p>
    </div>
    <div>
      <h2>The EU's goals for 2030</h2>
      <p>EU governments agreed in 2021 to bring the share of early leavers below {EL_TARGET:g}% and to
      raise the share of people aged 25 to 34 with a degree to at least {TER_TARGET:g}% by 2030, and to bring the
      share of 15-year-olds below the basic level in PISA under {PISA_TARGET:g}%, as
      averages for the whole EU. <a href="{TARGET_URL}">Council Resolution on the European Education Area</a>.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Early leavers, Bulgaria</th><th scope="col">Early leavers, EU</th><th scope="col">Degree holders aged 25 to 34, Bulgaria</th><th scope="col">Degree holders, EU</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/education.csv" download>Download all education figures as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from the labor force survey and government finance data of Bulgaria's National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {EL: "Early leavers", TER: "Degree holders", "pisa_READ": "PISA, reading", "pisa_EF461": "PISA, mathematics", "pisa_SCI": "PISA, science", "adult_learning": "Adult learning", "education_spending_gdp": "Education spending"})}
      <dt>EU targets</dt><dd><a href="{TARGET_URL}">Council Resolution on a strategic framework for European cooperation in education and training towards the European Education Area and beyond (2021-2030)</a>, Official Journal C 66, 26 February 2021, Annex I</dd>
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
               "source": {"label": f"Eurostat, dataset {m_el['dataset']}", "url": tp.BROWSER.format(m_el["dataset"]),
                          "retrieved": meta["retrieved"]}}
    return page(f"Education in Bulgaria: {pct(cur['value'])} left school early in {y}", lead, PATH, body), summary
