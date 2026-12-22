"""The innovation and AI page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/innovation/."""
from __future__ import annotations

import html
import json

import nav
import viz
from common import ROOT
from chart import line_chart
import embed
from eurostat import COUNTRY, EU_MEMBERS, load_csv

DATA_DIR = ROOT / "data" / "innovation"
PATH = "/innovation-and-ai/"
AI_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/isoc_e_aits/default/table?lang=en"
CIS_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
ORDINAL = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def pct(v: float) -> str:
    return f"{v:.1f}%"


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for name, f in (("ai", "ai_use.csv"), ("inn", "innovation_active.csv")):
        for r in load_csv(DATA_DIR / f):
            by.setdefault((name, r["geo"]), []).append(r)
    for s in by.values():
        s.sort(key=lambda r: r["period"])
    return by, meta


def ranking(by: dict, kind: str, period: str) -> list[dict]:
    out = [r for g in EU_MEMBERS for r in by.get((kind, g), []) if r["period"] == period]
    return sorted(out, key=lambda r: (r["value"], r["geo"] != "BG", COUNTRY[r["geo"]]))


def rank_phrase(ranked: list[dict]) -> str:
    """'the second lowest of the 27 EU countries, after Romania'"""
    bg = next((r for r in ranked if r["geo"] == "BG"), None)
    if not bg:
        return ""
    lower = [COUNTRY[r["geo"]] for r in ranked if r["value"] < bg["value"]]
    n = len(ranked)
    if not lower:
        return f"the lowest of the {n} EU countries"
    pos = len(lower) + 1
    s = f"the {ORDINAL.get(pos, f'number {pos}')} lowest of the {n} EU countries"
    if len(lower) == 1:
        s += f", after {lower[0]}"
    return s


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def ai_sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[("ai", "BG")]
    eu = by.get(("ai", "EU27_2020"), [])
    cur, y = bg[-1], bg[-1]["period"]
    eu_cur = at(eu, y)
    lead = (f"In {y}, {pct(cur['value'])} of Bulgarian companies with 10 or more employees "
            f"used at least one kind of artificial intelligence (AI), such as software that "
            f"writes text, reads documents or recognizes speech.")
    rest = []
    phrase = rank_phrase(ranking(by, "ai", y))
    if eu_cur and phrase:
        rest.append(f"The EU average was {pct(eu_cur['value'])}, and Bulgaria's share was {phrase}.")
    prev = bg[-2] if len(bg) > 1 else None
    if prev:
        ratio = cur["value"] / prev["value"] if prev["value"] else 0
        s = f"It was {pct(prev['value'])} in {prev['period']} and {pct(bg[0]['value'])} in {bg[0]['period']}"
        if 1.8 <= ratio <= 2.2 and int(y) - int(prev["period"]) == 1:
            s += ", so the share roughly doubled in the past year"
        rest.append(s + ".")
    if eu_cur and eu:
        first_eu = eu[0]
        gap_then = first_eu["value"] - bg[0]["value"]
        gap_now = eu_cur["value"] - cur["value"]
        if gap_now > gap_then:
            rest.append(f"Use is growing across the EU too, so the gap to the EU average widened "
                        f"from {gap_then:.1f} percentage points in {bg[0]['period']} to "
                        f"{gap_now:.1f} points in {y}.")
        else:
            rest.append(f"The gap to the EU average narrowed from {gap_then:.1f} percentage points "
                        f"in {bg[0]['period']} to {gap_now:.1f} points in {y}.")
    return lead, rest


def innovation_sentences(by: dict, meta: dict) -> list[str]:
    bg = by.get(("inn", "BG"), [])
    if not bg:
        return []
    cur, y = bg[-1], bg[-1]["period"]
    eu = at(by.get(("inn", "EU27_2020"), []), y)
    first = int(y) - 2
    s = (f"Between {first} and {y}, {pct(cur['value'])} of Bulgarian companies with 10 or more "
         f"employees were innovation-active: they brought in a new or improved product or way "
         f"of working, or were trying to.")
    out = [s]
    phrase = rank_phrase(ranking(by, "inn", y))
    if eu and phrase:
        out.append(f"Across the EU the share was {pct(eu['value'])}. Bulgaria's figure was {phrase}.")
    prev = bg[-2] if len(bg) > 1 else None
    if prev:
        p0 = int(prev["period"]) - 2
        diff = cur["value"] - prev["value"]
        how = ("almost the same as" if abs(diff) < 1 else ("up from" if diff > 0 else "down from"))
        out.append(f"That is {how} {pct(prev['value'])} in the previous survey, for {p0} to {prev['period']}.")
    return out


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    ai_bg = by[("ai", "BG")]
    ai_eu = by.get(("ai", "EU27_2020"), [])
    cur, y = ai_bg[-1], ai_bg[-1]["period"]
    lead, ai_rest = ai_sentences(by)
    inn_paras = innovation_sentences(by, meta)

    series = [{"name": "Bulgaria", "key": "bg", "points": ai_bg},
              {"name": "EU average", "key": "ea", "points": ai_eu}]
    title = (f"Share of companies using artificial intelligence, Bulgaria and EU, "
             f"{ai_bg[0]['period']} to {y}")
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda t: f"{t:g}%", value_fmt=pct, hover_label=str, x_label=str)
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow", **opts))

    def bars(ranked):
        top = max(r["value"] for r in ranked)
        return "\n".join(
            f'<li class="{"me" if r["geo"] == "BG" else ""}"><span class="c">{COUNTRY[r["geo"]]}</span>'
            f'<span class="bar"><i style="width:{100 * r["value"] / top:.1f}%"></i></span>'
            f'<span class="v">{pct(r["value"])}</span></li>' for r in ranked)

    def missing(ranked, period):
        m = [COUNTRY[g] for g in EU_MEMBERS if g not in {r["geo"] for r in ranked}]
        return f" Eurostat has no figure for {period} for " + ", ".join(m) + "." if m else ""

    ai_ranked = ranking(by, "ai", y)
    inn_y = by[("inn", "BG")][-1]["period"] if by.get(("inn", "BG")) else None
    inn_ranked = ranking(by, "inn", inn_y) if inn_y else []
    eu_idx = {r["period"]: r for r in ai_eu}
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}</th><td>{pct(r["value"])}</td>'
        f'<td>{pct(eu_idx[r["period"]]["value"]) if r["period"] in eu_idx else "n/a"}</td></tr>'
        for r in reversed(ai_bg))
    am = meta["ai"]
    waves = meta.get("innovation", [])
    cis_dd = "".join(
        f'<dt>{"Innovation" if i == 0 else "Earlier survey"}</dt><dd><a href="{CIS_BROWSER.format(e(w["dataset"]))}">{e(w.get("dataset_label") or w["dataset"])}</a>, '
        f'code {e(w["dataset"])}, reference years {int(w["period"]) - 2} to {e(w["period"])}, innovation-active '
        f'enterprises (INN), share of enterprises (PC), all size classes from 10 employees (TOTAL), activities '
        f'covered by the survey (B-M73_INN). Updated by Eurostat {fmt_date(w.get("eurostat_updated", ""))}. '
        f'<a href="{e(w["query_url"])}">API query</a></dd>' for i, w in enumerate(waves))

    inn_block = ""
    if inn_ranked:
        inn_block = f"""
  <section class="block">
    <h2>Companies that innovate, {int(inn_y) - 2} to {inn_y}</h2>
    {''.join(f'<p>{e(x)}</p>' for x in inn_paras)}
    {embed.visual("innovative-companies-eu", PATH, f"Companies that innovate across the EU, {int(inn_y) - 2} to {inn_y}", f"""<ol class="ranking">
{bars(inn_ranked)}
    </ol>""",
                  legend="Share of companies with 10 or more employees that were innovation-active.",
                  source=f"Eurostat, dataset {waves[0]['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=CIS_BROWSER.format(waves[0]["dataset"]))}
    <p class="note">Share of companies with 10 or more employees that were innovation-active,
    {int(inn_y) - 2} to {inn_y}, Community Innovation Survey.{missing(inn_ranked, inn_y)}</p>
  </section>"""

    _chips = []
    if len(ai_bg) > 1:
        _d = cur["value"] - ai_bg[-2]["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts on {ai_bg[-2]['period']}"))
    _eu = next((r for r in ai_eu if r["period"] == y), None)
    if _eu:
        _d = cur["value"] - _eu["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts vs EU average"))
    _trend = viz.trend(_chips, [r["value"] for r in ai_bg], caption=f"Survey years {ai_bg[0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("innovation")}
  <h1>Innovation and AI use in Bulgarian companies</h1>
  <section class="hero">
    {embed.headline("ai-use-headline", PATH, "AI use in Bulgarian companies", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">Companies with 10 or more employees using AI, {y}</span>
      {_trend}""",
                    like="ai-use")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(ai_rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>How AI use has grown since {ai_bg[0]['period']}</h2>
    {embed.block("ai-use", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU average ' + viz.GAP_KEYS +
                 '<span class="hint">Share of companies with 10 or more employees.</span>',
                 chart, f"Eurostat, dataset {am['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 AI_BROWSER)}
    <p class="note">Eurostat publishes no AI figure for 2022, so the chart goes from 2021 straight to 2023.</p>
  </section>

  <section class="block">
    <h2>AI use across the EU in {y}</h2>
    <p>Countries are listed from the lowest share to the highest.</p>
    {embed.visual("ai-use-eu", PATH, f"AI use by companies across the EU, {y}", f"""<ol class="ranking">
{bars(ai_ranked)}
    </ol>""",
                  legend="Share of companies with 10 or more employees using at least one AI technology.",
                  like="ai-use")}
    <p class="note">Share of companies with 10 or more employees using at least one AI technology, {y}.{missing(ai_ranked, y)}</p>
  </section>
{inn_block}

  <section class="block two">
    <div>
      <h2>What counts as using AI</h2>
      <p>Eurostat asks companies each year whether they use any of several AI technologies:
      analysis of written text, speech recognition, software that writes text or speech, tools
      that make pictures, video or sound, image recognition, machine learning on data, software
      that automates workflows or helps with decisions, and machines that move on their own,
      such as robots or drones. A company that uses one of them counts. Banks, insurers, farms and
      mines are left out, as are companies with fewer than 10 employees.</p>
    </div>
    <div>
      <h2>What innovation-active means</h2>
      <p>The Community Innovation Survey runs every two years and looks back over three years. A
      company counts as innovation-active if in that time it brought in a new or improved product
      or service, or a new or improved way of producing, selling or organizing its work, or if it
      was working on one, even without success yet. The innovation only has to be new to the
      company, not new to the market.</p>
    </div>
  </section>

  <section class="block">
    <h2>AI use year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria</th><th scope="col">EU average</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/ai-use-enterprises.csv" download>Download AI use as CSV</a> (all EU countries) &middot; <a href="/data/innovation-active-enterprises.csv" download>Download innovation as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, with survey data collected in Bulgaria by the National Statistical Institute</dd>
      <dt>AI use</dt><dd><a href="{AI_BROWSER}">{e(am.get('dataset_label') or 'Enterprises using AI technologies')}</a>, code {e(am['dataset'])}, any of the AI technologies (ANY), 10 employees or more (GE10), percentage of enterprises (PC_ENT). Updated by Eurostat {fmt_date(am.get('eurostat_updated', ''))}. <a href="{e(am['query_url'])}">API query</a></dd>
      {cis_dd}
      <dt>Latest period</dt><dd>AI use {y}{f"; innovation {int(inn_y) - 2} to {inn_y}" if inn_y else ""}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Shares are those published by Eurostat; the
    rankings and the gaps in percentage points are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(ai_rest)],
               "source": {"label": f"Eurostat, dataset {am['dataset']}", "url": AI_BROWSER,
                          "retrieved": meta["retrieved"]}}
    page_title = f"AI use in Bulgarian companies: {pct(cur['value'])} in {y}"
    return page(page_title, lead, PATH, body), summary
