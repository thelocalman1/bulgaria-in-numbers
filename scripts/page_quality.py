"""The quality of life page: satisfaction with life, healthy years, trust, courts and corruption.
build_site passes in its shared page() wrapper. No figures are typed here; every number comes from
data/quality/ (Eurostat)."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "quality"
PATH = "/quality-of-life/"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def score(v: float) -> str:
    return f"{v:.1f}"


def pct(v: float) -> str:
    return f"{v:.0f}%"


def pair(by: dict, key: str) -> tuple[dict, dict | None]:
    c = by[(key, "BG")][-1]
    return c, tp.at(by.get((key, tp.EU), []), c["period"])


def sentences(by: dict) -> tuple[str, list[str]]:
    c, u = pair(by, "life")
    lead = f"People in Bulgaria rated their satisfaction with life at {score(c['value'])} out of 10 in {c['period']}"
    lead += f", against an EU average of {score(u['value'])}." if u else "."
    rest = []
    ph = tp.rank_phrase(by, "life", c["period"], "lowest")
    if ph:
        rest.append(f"That was {ph}.")
    first = by[("life", "BG")][0]
    d = round(c["value"] - first["value"], 1)
    if d:
        u0 = tp.at(by.get(("life", tp.EU), []), first["period"])
        rest.append(f"The score has {'risen' if d > 0 else 'fallen'} from {score(first['value'])} in {first['period']}"
                    + (f", when the EU average was {score(u0['value'])}" if u0 else "") + ".")
    l, lu = pair(by, "life_low")
    rest.append(f"In {l['period']}, {l['value']:.1f}% of people in Bulgaria reported low satisfaction with life"
                + (f", compared with {lu['value']:.1f}% in the EU." if lu else "."))
    return lead, rest


def age_text(by: dict) -> str:
    y, yu = pair(by, "life_young")
    o, ou = pair(by, "life_old")
    out = (f"The gap with the EU is widest among older people. In {o['period']}, people aged 65 and over in Bulgaria gave their lives "
           if ou and yu and ou["value"] - o["value"] > yu["value"] - y["value"] else
           f"In {o['period']}, people aged 65 and over in Bulgaria gave their lives ")
    out += f"{score(o['value'])} out of 10" + (f", against {score(ou['value'])} across the EU" if ou else "") + "."
    out += f" People aged 16 to 29 gave {score(y['value'])}" + (f", against {score(yu['value'])} across the EU." if yu else ".")
    return out


def money_text(by: dict) -> str:
    c, u = pair(by, "money")
    ph = tp.rank_phrase(by, "money", c["period"], "lowest")
    return (f"Satisfaction with the household's finances was last asked about in {c['period']}. Bulgaria's average was "
            f"{score(c['value'])} out of 10" + (f", against {score(u['value'])} in the EU{tp.est(u)}" if u else "")
            + (f", {ph}." if ph else "."))


def trust_text(by: dict) -> str:
    c, u = pair(by, "trust")
    s = by[("trust", "BG")]
    first = next((r for r in reversed(s) if "b" in r["status"]), s[0])   # not across a break in the series
    out = f"Asked how far most people can be trusted, people in Bulgaria answered {score(c['value'])} out of 10 on average in {c['period']}"
    out += f", against {score(u['value'])} across the EU." if u else "."
    d = round(c["value"] - first["value"], 1)
    if d:
        out += f" In {first['period']} the average was {score(first['value'])}."
    return out


def healthy_text(by: dict) -> str:
    c, u = pair(by, "healthy_years")
    out = f"A baby born in Bulgaria in {c['period']} could expect to live {c['value']:.1f} years without a health problem that limits daily life"
    out += f", against {u['value']:.1f} years in the EU." if u else "."
    ph = tp.rank_phrase(by, "healthy_years", c["period"], "highest")
    if ph:
        out += f" That was {ph}."
    return out


def courts_text(by: dict) -> str:
    g, gu = pair(by, "courts_good")
    b, bu = pair(by, "courts_bad")
    out = f"In {g['period']}, {pct(g['value'])} of people in Bulgaria said the independence of courts and judges was good and {pct(b['value'])} said it was bad."
    if gu and bu:
        out += f" Across the EU it was {pct(gu['value'])} good and {pct(bu['value'])} bad."
    ph = tp.rank_phrase(by, "courts_good", g["period"], "lowest")
    if ph:
        out += f" Bulgaria's share of good answers was {ph}."
    return out


def corruption_text(by: dict) -> str:
    c, u = pair(by, "corruption")
    s = by[("corruption", "BG")]
    out = (f"Bulgaria scored {c['value']:.0f} out of 100 in the Corruption Perceptions Index for {c['period']}, where 100 means very "
           f"clean" + (f". The EU average was {u['value']:.0f}." if u else "."))
    ph = tp.rank_phrase(by, "corruption", c["period"], "lowest")
    if ph:
        out += f" The score was {ph}."
    if c["value"] < min(r["value"] for r in s[:-1]):
        out += f" It is also Bulgaria's lowest since at least {s[0]['period']}."
    return out


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    c, u = pair(by, "life")
    p = c["period"]
    lead, rest = sentences(by)
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])
    eu = {r["period"]: r["value"] for r in by.get(("life", tp.EU), [])}
    cols = [{r["period"]: r["value"] for r in by.get((k, "BG"), [])} for k in ("life", "life_young", "life_old", "life_low", "trust")]
    cols.insert(1, eu)

    def cells(y):
        return "".join(f'<td>{d[y]:.1f}{"%" if d is cols[4] else ""}</td>' if y in d else "<td>n/a</td>" for d in cols)
    rows = "\n".join(f'<tr><th scope="row">{r["period"]}</th>{cells(r["period"])}</tr>' for r in reversed(by[("life", "BG")]))
    cg, cb = by[("courts_good", "BG")], by[("corruption", "BG")]
    jtitle = f"People who rate the independence of courts and judges as good, Bulgaria and EU, {cg[0]['period']} to {cg[-1]['period']}"
    ctitle = f"Corruption Perceptions Index, Bulgaria and EU, {cb[0]['period']} to {cb[-1]['period']}"
    hy = by[("healthy_years", "BG")][-1]["period"]
    chips = [viz.chip(c["value"] - u["value"], f"{viz.signed(c['value'] - u['value'])} vs the EU average")] if u else []
    prev = by[("life", "BG")][-2]
    chips.append(viz.chip(c["value"] - prev["value"], f"{viz.signed(c['value'] - prev['value'])} on {prev['period']}"))
    body = f"""
<article class="indicator">
  {nav.kicker("quality")}
  <h1>Quality of life and trust in Bulgaria</h1>
  <section class="hero">
    {embed.headline("quality-of-life-headline", PATH, "Quality of life and trust in Bulgaria", f"""
      <span class="num">{score(c['value'])}</span>
      <span class="num-label">Satisfaction with life, average from 0 to 10, {p}{tp.est(c)}</span>
      {viz.trend(chips)}""", source=src("life"), source_url=url("life"))}
    <div class="explain">
      <p>{e(lead)} {e(rest[0]) if rest else ""}</p>
      <p>{e(" ".join(rest[1:]))}</p>
    </div>
  </section>
{tp.ranking_block(by, "life", p, f"Satisfaction with life across the EU, {p}", "Countries are listed from the highest average to the lowest.", score, "Average answer from 0 (not satisfied at all) to 10 (fully satisfied), people aged 16 and over.",
                  slug="life-satisfaction-eu", path=PATH, title=f"Satisfaction with life across the EU, {p}", source=src("life"))}

  <section class="block">
    <h2>Young and old, and money</h2>
    <p>{e(age_text(by))}</p>
    <p>{e(money_text(by))} More on incomes is on the <a href="/poverty-and-inequality/">poverty and inequality</a> page.</p>
    <p>{e(trust_text(by))}</p>
  </section>

  <section class="block">
    <h2>Healthy years</h2>
    <p>{e(healthy_text(by))} Total life expectancy, where Bulgaria ranks near the bottom, is on the
    <a href="/health/">health</a> page.</p>
    <p class="note">The figure for healthy years combines death rates with a survey in which people say whether a health problem limits
    them. People in different countries can judge the same problem differently, so a high rank does not prove better health.</p>
  </section>

  <section class="block">
    <h2>Are courts seen as independent?</h2>
    <p>{e(courts_text(by))}</p>
    {embed.block("courts-independence", PATH, jtitle, tp.legend(hint="Very good or fairly good, % of people asked."),
                 tp.bg_eu_chart(by, "courts_good", jtitle, pct, tick_fmt=lambda v: f"{v:g}%", every=1, floor_zero=True),
                 src("courts_good"), url("courts_good"))}
    <p class="note">The answers come from Eurobarometer, the European Commission's opinion survey. The rest were unsure.</p>
  </section>

  <section class="block">
    <h2>How corrupt the public sector is seen to be</h2>
    <p>{e(corruption_text(by))}</p>
    {embed.block("corruption-perceptions", PATH, ctitle, tp.legend(hint="0 is highly corrupt, 100 is very clean."),
                 tp.bg_eu_chart(by, "corruption", ctitle, lambda v: f"{v:.0f}", every=2, floor_zero=True),
                 src("corruption"), url("corruption"))}
    <p class="note">The index is made by Transparency International, a non-governmental organization, from surveys and assessments by
    experts and business people. It measures opinions, not corruption itself. Eurostat publishes it to track the EU's progress on the
    UN development goals.</p>
  </section>

  <section class="block two">
    <div>
      <h2>How satisfaction is measured</h2>
      <p>The question is part of the yearly EU survey on income and living conditions, run in Bulgaria by the National
      Statistical Institute. People are asked how satisfied they are with their life these days, on a scale from 0 to 10.</p>
    </div>
    <div>
      <h2>What it does not show</h2>
      <p>The score is a personal judgment. Culture, age and recent events can shape it as well as income
      or health, so small differences between countries mean little.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Satisfaction with life</th><th scope="col">EU average</th><th scope="col">Ages 16 to 29</th><th scope="col">Ages 65 and over</th><th scope="col">Low satisfaction</th><th scope="col">Trust in other people</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">The question was not asked in the years that are missing. All columns except the EU average are for Bulgaria.</p>
    <p class="download"><a href="/data/quality-of-life.csv" download>Download all figures as CSV</a> (all EU countries)</p>
  </section>
{tp.ranking_block(by, "healthy_years", hy, f"Healthy life years across the EU, {hy}", "Countries are listed from the most years to the fewest.", lambda v: f"{v:.1f}", f"Years a newborn can expect to live without a limiting health problem, {hy}.",
                  slug="healthy-years-eu", path=PATH, title=f"Healthy life years at birth across the EU, {hy}", source=src("healthy_years"))}

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union</dd>
      {tp.source_rows(meta, fmt_date, {"life": "Satisfaction with life", "life_low": "Low satisfaction", "money": "Satisfaction with finances", "trust": "Trust in others", "healthy_years": "Healthy years", "courts_good": "Courts", "corruption": "Corruption index"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. No figure on this page is our own estimate.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": c["value"], "period": p, "status": c["status"], "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series']['life']['dataset']}", "url": url("life"),
                          "retrieved": meta["retrieved"]}}
    return page(f"Quality of life in Bulgaria: satisfaction {score(c['value'])} out of 10 in {p}", lead, PATH, body), summary
