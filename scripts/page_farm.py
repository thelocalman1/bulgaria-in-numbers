"""The farm productivity page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/farm/."""
from __future__ import annotations

import csv
import html
import json

import embed
import nav
import viz
import ranks
from chart import line_chart
from common import ROOT
from eurostat import EU_MEMBERS

DATA_DIR = ROOT / "data" / "farm"
PATH = "/farm-productivity/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by = {}
    for r in _read("farm_income_per_worker.csv"):
        by.setdefault((r["geo"], r["unit"]), []).append(r)
    vals = {}
    for r in _read("farm_accounts_values.csv"):
        vals.setdefault((r["geo"], r["item"]), []).append(r)
    for s in list(by.values()) + list(vals.values()):
        s.sort(key=lambda r: r["period"])
    return by, vals, meta


def change(v: float) -> str:
    """Index with previous year = 100 -> '+17.1%'."""
    d = v - 100
    return f"{'+' if d > 0 else '−' if d < 0 else ''}{abs(d):.1f}%"


def bn(v: float) -> str:
    return f"€{v / 1000:.2f} billion"


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def estimate_note(r: dict, y: str) -> str:
    return " (first estimate)" if "e" in r.get("status", "") else ""


def ranked(by: dict, y: str) -> list[tuple[str, float]]:
    vals = {g: r["value"] for g in EU_MEMBERS for r in by.get((g, "I_N_1"), []) if r["period"] == y}
    return ranks.order(vals, high_first=True)


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[("BG", "I_N_1")]
    cur, y = bg[-1], bg[-1]["period"]
    d = cur["value"] - 100
    verb = "rose" if d > 0 else "fell" if d < 0 else "was unchanged"
    amount = f" by {abs(d):.1f}%" if d else ""
    est = ", according to Eurostat's first estimate," if "e" in cur["status"] else ""
    lead = (f"In {y}{est} the real income earned from farming in Bulgaria per full-time worker "
            f"{verb}{amount} compared with {int(y) - 1}, after taking inflation into account.")
    rest = []
    eu = at(by.get(("EU27_2020", "I_N_1"), []), y)
    if eu:
        ed = eu["value"] - 100
        rest.append(f"Across the EU it {'rose' if ed > 0 else 'fell' if ed < 0 else 'was unchanged'}"
                    f"{f' by {abs(ed):.1f}%' if ed else ''}.")
    r = ranked(by, y)
    if d > 0:
        up = [x for x in r if x[1] > 100]
        pos = next((i for i, x in enumerate(up) if x[0] == "BG"), None)
        if pos == 0:
            rest.append(f"Bulgaria had the largest increase of the {len(up)} EU countries where it went up."
                        if len(up) > 1 else "Bulgaria was the only EU country where it went up.")
        elif pos is not None:
            rest.append(f"It went up in {len(up)} EU countries, and Bulgaria's rise was {ranks.phrase(r, 'highest')}.")
    else:
        ph = ranks.phrase(list(reversed(r)), "lowest")
        if ph:
            rest.append(f"Bulgaria's change was {ph}.")
    i15 = by.get(("BG", "I15"), [])
    last = at(i15, y)
    if last:
        diff = last["value"] - 100
        rest.append(f"Compared with 2015, the figure is {abs(diff):.0f}% "
                    f"{'higher' if diff >= 0 else 'lower'}.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    by, vals, meta = load()
    e = html.escape
    bg = by[("BG", "I_N_1")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)

    bg15 = by[("BG", "I15")]
    eu15 = by.get(("EU27_2020", "I15"), [])
    start = bg15[0]["period"]
    series = [{"name": "Bulgaria", "key": "bg", "points": bg15},
              {"name": "EU", "key": "ea", "points": [r for r in eu15 if r["period"] >= start]}]
    title = f"Real farm income per full-time worker, index 2015 = 100, Bulgaria and EU, {start} to {y}"
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda v: f"{v:g}", value_fmt=lambda v: f"{v:.1f}", hover_label=str,
                x_label=lambda p: p if int(p) % 5 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 10 == 0 else ""}))

    r = ranked(by, y)
    est = estimate_note(cur, y)

    out = vals.get(("BG", "output"), [])
    gva = {x["period"]: x for x in vals.get(("BG", "gva"), [])}
    money_block = ""
    if out:
        o = out[-1]
        prev = at(out, str(int(o["period"]) - 1))
        g = gva.get(o["period"])
        s = (f"Bulgarian farms produced crops, livestock and farm services worth {bn(o['value'])} in "
             f"{o['period']}{estimate_note(o, o['period'])}, at current prices")
        if prev:
            dd = (o["value"] / prev["value"] - 1) * 100
            s += f", {'up' if dd > 0 else 'down'} {abs(dd):.1f}% on {prev['period']}"
        s += "."
        if g:
            s += (f" After the cost of seed, fertilizer, feed, fuel and other inputs, the value "
                  f"added by farming came to {bn(g['value'])}.")
        mrows = "".join(
            f'<tr><th scope="row">{x["period"]}</th><td>{bn(x["value"])}</td>'
            f'<td>{bn(gva[x["period"]]["value"]) if x["period"] in gva else "n/a"}</td></tr>'
            for x in reversed(out[-12:]))
        money_block = f"""
  <section class="block">
    <h2>What Bulgarian farms produce, in euros</h2>
    <p>{e(s)}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Output of agriculture</th><th scope="col">Gross value added</th></tr></thead>
      <tbody>{mrows}</tbody>
    </table></div>
    <p class="note">Values at current prices, so they also move with prices.</p>
  </section>"""

    eu_by = {x["period"]: x for x in eu15}
    nby = {x["period"]: x for x in bg}
    trows = "\n".join(
        f'<tr><th scope="row">{x["period"]}{" (first estimate)" if "e" in x["status"] else ""}</th>'
        f'<td>{x["value"]:.1f}</td><td>{change(nby[x["period"]]["value"]) if x["period"] in nby else "n/a"}</td>'
        f'<td>{eu_by[x["period"]]["value"]:.1f}</td></tr>' if x["period"] in eu_by else
        f'<tr><th scope="row">{x["period"]}</th><td>{x["value"]:.1f}</td>'
        f'<td>{change(nby[x["period"]]["value"]) if x["period"] in nby else "n/a"}</td><td>n/a</td></tr>'
        for x in reversed(bg15))
    im, vm = meta["index"], meta["values"]

    _trend = viz.trend([], [r["value"] - 100 for r in bg[-12:]], mode="bars",
                       caption=f"Yearly change, {bg[-12:][0]['period']} to {y}: red up, green down")
    body = f"""
<article class="indicator">
  {nav.kicker("farm")}
  <h1>Farm productivity in Bulgaria</h1>
  <section class="hero">
    {embed.headline("farm-productivity-headline", PATH, "Farm income per worker in Bulgaria", f"""
      <span class="num">{change(cur['value'])}</span>
      <span class="num-label">Change in real farm income per full-time worker, {y}{est}</span>
      {_trend}""",
                    like="farm-productivity")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Farm income per worker since {start}, Bulgaria and the EU</h2>
    {embed.block("farm-productivity", PATH, title,
                 '<span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>EU ' + viz.GAP_KEYS +
                 '<span class="hint">Index, 2015 = 100, after inflation.</span>',
                 chart, f"Eurostat, dataset {im['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(im["dataset"]))}
    <p class="note">Farm income depends heavily on weather and harvests, so it swings much more from year to year than most economic figures.</p>
  </section>

  <section class="block">
    <h2>Change in {y} across the EU</h2>
    <p>Countries are listed from the largest rise to the largest fall. Bar length shows the size of the change.</p>
    {embed.visual("farm-income-eu", PATH, f"Change in farm income across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(r, change, base=100.0)}
    </ol>""",
                  legend=f"Real farm income per full-time worker, {y} compared with {int(y) - 1}{est}.",
                  like="farm-productivity")}
    <p class="note">Change in real farm income per full-time worker, {y} compared with {int(y) - 1}{est}.{ranks.missing(r, y)}</p>
  </section>
{money_block}

  <section class="block two">
    <div>
      <h2>What this figure measures</h2>
      <p>Eurostat starts from the income that farming generates: the value of everything farms
      produce, minus what they spend on inputs and the wear on their machines and buildings,
      plus subsidies and minus taxes on production. It removes the effect of inflation and
      divides the result by the amount of work done in farming, counted in full-time
      equivalents, so that two half-time workers count as one. Eurostat calls this indicator
      A, and its news releases call it agricultural labor productivity.</p>
    </div>
    <div>
      <h2>Why it can jump</h2>
      <p>A good or bad harvest, a change in crop prices or in subsidies can move farm income by
      double digits in a single year. Fewer people working in farming also raises the figure,
      because the same income is shared by fewer workers. The first estimate each December is
      revised in the spring and again in the autumn of the next year.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria, index 2015 = 100</th><th scope="col">Bulgaria, change on previous year</th><th scope="col">EU, index 2015 = 100</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/farm-income-per-worker.csv" download>Download the index as CSV</a> (all EU countries) &middot; <a href="/data/farm-output-values.csv" download>Download output values as CSV</a></p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from economic accounts for agriculture compiled in Bulgaria by the National Statistical Institute</dd>
      <dt>Farm income per worker</dt><dd><a href="{BROWSER.format(im['dataset'])}">{e(im.get('dataset_label') or 'Agricultural income indicators')}</a>, code {e(im['dataset'])}, indicator A (IND_A), index of the real income of factors in agriculture per annual work unit, 2015 = 100 (I15) and previous year = 100 (I_N_1). Updated by Eurostat {fmt_date(im.get('eurostat_updated', ''))}. <a href="{e(im['query_url'])}">API query</a></dd>
      <dt>Output and value added</dt><dd><a href="{BROWSER.format(vm['dataset'])}">{e(vm.get('dataset_label') or 'Economic accounts for agriculture')}</a>, code {e(vm['dataset'])}, production value at basic price (PRD_BP), million euro, output of the agricultural industry (AM180000) and gross value added at basic prices (AM260000). Updated by Eurostat {fmt_date(vm.get('eurostat_updated', ''))}. <a href="{e(vm['query_url'])}">API query</a></dd>
      <dt>Latest period</dt><dd>{y}{est}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Index values are those published by Eurostat;
    the percentage changes, the rankings and the conversion to billions are our calculation.</p>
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
    summary = {"value": cur["value"] - 100, "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {im['dataset']}", "url": BROWSER.format(im["dataset"]),
                          "retrieved": meta["retrieved"]}}
    page_title = f"Farm productivity in Bulgaria: {change(cur['value'])} in {y}"
    return page(page_title, lead, PATH, body), summary
