"""The prices since the euro page (/prices-since-euro/). build_site passes in its shared page() wrapper.

All changes are computed from Eurostat HICP index levels (data/euro-prices/hicp_index.csv)
against the month before each changeover: December 2025 for Bulgaria, December 2022 for
Croatia. The one figure not computed here, the ECB's estimate of the changeover effect, comes
from data/euro-prices/studies.csv with its source link.
"""
from __future__ import annotations

import nav

import csv
import html

import viz
import json

from common import ROOT, month_name, month_short
from chart import line_chart
import embed
from text_templates import fmt_pct
import text_euro as te

DATA_DIR = ROOT / "data" / "euro-prices"
PATH = "/prices-since-euro/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"


def available() -> bool:
    return (DATA_DIR / "hicp_index.csv").exists() and (DATA_DIR / "meta.json").exists()


def load():
    with (DATA_DIR / "hicp_index.csv").open(newline="") as f:
        rows = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    idx = {}
    for r in rows:
        idx.setdefault((r["geo"], r["coicop"]), {})[r["period"]] = r
    spath = DATA_DIR / "studies.csv"
    studies = list(csv.DictReader(spath.open(newline=""))) if spath.exists() else []
    return idx, meta, studies


def since(series: dict, base: str, period: str) -> float | None:
    a, b = series.get(base), series.get(period)
    if not a or not b:
        return None
    return te.change(a["value"], b["value"])


def compute(idx: dict, meta: dict) -> dict:
    """Everything the page, the homepage and the social card need, from the index levels."""
    bg_base = meta["changeover"]["BG"]["base"]
    hr_base = meta["changeover"]["HR"]["base"]
    bg = idx[("BG", "TOTAL")]
    ea = idx.get(("EA", "TOTAL"), {})
    hr = idx.get(("HR", "TOTAL"), {})
    cur = max(bg)
    n = te.months_between(bg_base, cur)
    total = since(bg, bg_base, cur)
    ea_total = since(ea, bg_base, cur) if cur in ea else None
    hr_cur = te.add_months(hr_base, n)
    hr_total = since(hr, hr_base, hr_cur) if hr_base in hr else None
    ea_then = since(ea, hr_base, hr_cur) if hr_total is not None else None

    # Categories: the latest month where Bulgaria has every category (flash estimates often
    # cover only all items).
    cats = [c for c in meta["categories"] if c != "TOTAL"]
    months = sorted(p for p in bg if all(p in idx.get(("BG", c), {}) for c in cats))
    cat_cur = months[-1] if months else None
    cat_rows = []
    if cat_cur and cat_cur > bg_base:
        k = te.months_between(bg_base, cat_cur)
        hr_k = te.add_months(hr_base, k)
        for c in ["TOTAL"] + cats:
            cat_rows.append({
                "code": c,
                "name": te.label(c, meta["categories"].get(c, c)),
                "bg": since(idx.get(("BG", c), {}), bg_base, cat_cur),
                "ea": since(idx.get(("EA", c), {}), bg_base, cat_cur),
                "hr": since(idx.get(("HR", c), {}), hr_base, hr_k),
            })
    return {"bg_base": bg_base, "hr_base": hr_base, "cur": cur, "n": n, "flash": bg[cur]["status"] == "e",
            "total": total, "ea_total": ea_total, "hr_total": hr_total, "hr_cur": hr_cur if hr_total is not None else None,
            "ea_then": ea_then, "cat_cur": cat_cur, "cat_rows": cat_rows}


def study_for(studies: list[dict]) -> dict | None:
    return next((s for s in studies if s.get("country") == "BG"), None)


def paragraphs(c: dict, study: dict | None) -> list[str]:
    lead = te.headline_sentence(c["total"], c["bg_base"], c["cur"])
    paras = [lead + " " + te.cost_sentence(c["total"], c["bg_base"], c["cur"]),
             te.euro_area_sentence(c["ea_total"]) + " " + te.croatia_sentence(c["n"], c["hr_total"], c["ea_then"], c["hr_cur"]),
             te.caveat_sentence() + " " + te.study_sentence(study)]
    return [p.strip() for p in paras if p.strip()]


def chart_series(idx: dict, c: dict) -> list[dict]:
    """Cumulative % change by months after the switch. Periods are '00', '01', ... so the
    three lines share one axis even though Croatia's months are in 2023."""
    def run(series: dict, base: str, months: int) -> list[dict]:
        pts = []
        for i in range(months + 1):
            p = te.add_months(base, i)
            v = since(series, base, p)
            if v is None:
                break
            pts.append({"period": f"{i:02d}", "value": round(v, 2), "status": series[p]["status"]})
        return pts
    out = [{"name": "Bulgaria, 2026", "key": "bg", "points": run(idx[("BG", "TOTAL")], c["bg_base"], c["n"])},
           {"name": "Euro area, 2026", "key": "ea", "points": run(idx.get(("EA", "TOTAL"), {}), c["bg_base"], c["n"])}]
    if c["hr_total"] is not None:
        out.append({"name": "Croatia, 2023", "key": "hr",
                    "points": run(idx[("HR", "TOTAL")], c["hr_base"], c["n"])})
    return [s for s in out if len(s["points"]) >= 2]


def x_label(p: str) -> str | None:
    i = int(p)
    return str(i) if i % 3 == 0 else None


def hover_label(p: str) -> str:
    i = int(p)
    return "Month before the switch" if i == 0 else f"Month {i} with the euro"


def build(page, fmt_date) -> tuple[str, dict]:
    idx, meta, studies = load()
    c = compute(idx, meta)
    study = study_for(studies)
    e = html.escape
    paras = paragraphs(c, study)
    lead = te.headline_sentence(c["total"], c["bg_base"], c["cur"])

    series = chart_series(idx, c)
    title = (f"Change in consumer prices since the month before the switch to the euro, "
             f"Bulgaria from {month_name(c['bg_base'])}, Croatia from {month_name(c['hr_base'])}")
    opts = dict(gap=("bg", "ea"), x_label=x_label, hover_label=hover_label)
    chart = line_chart(series, title, 720, 360, "wide", **opts) + line_chart(series, title, 360, 300, "narrow", **opts)
    legend = "".join(f'<span class="key s-{s["key"]}"></span>{e(s["name"])}\n       ' for s in series) + viz.GAP_KEYS.replace("higher", "higher than the euro area")

    # Category table.
    has_hr = any(r["hr"] is not None for r in c["cat_rows"])
    k = te.months_between(c["bg_base"], c["cat_cur"]) if c["cat_cur"] else 0

    def cell(v):
        return f"<td>{te.signed(v)}</td>" if v is not None else '<td class="na">n/a</td>'
    cats = sorted([r for r in c["cat_rows"] if r["code"] != "TOTAL"],
                  key=lambda r: (r["bg"] is None, -(r["bg"] or 0)))
    tot = next((r for r in c["cat_rows"] if r["code"] == "TOTAL"), None)
    cat_html = ""
    if cats and tot:
        crow = lambda r, tag="td": (  # noqa: E731
            f'<tr><th scope="row">{e(r["name"])}</th>{cell(r["bg"])}{cell(r["ea"])}'
            f'{cell(r["hr"]) if has_hr else ""}</tr>')
        hr_head = (f'<th scope="col">Croatia, first {k} months with the euro (2023)</th>' if has_hr else "")
        cat_html = f"""
  <section class="block">
    <h2>Which prices rose most from {month_name(c['bg_base'])} to {month_name(c['cat_cur'])}</h2>
    <p>{e(te.category_sentence(cats, c['cat_cur']))}</p>
    {embed.visual("prices-since-euro-categories", PATH,
                  f"Which prices rose most in Bulgaria, {month_name(c['bg_base'])} to {month_name(c['cat_cur'])}",
                  viz.diverging([(r["name"], r["bg"]) for r in cats if r["bg"] is not None], total=("All items", tot["bg"]) if tot["bg"] is not None else None),
                  legend="Change in consumer prices, %.", like="prices-since-euro")}
    <p class="note">Bulgaria. Red bars rose, green bars fell. The table below adds the euro area{" and Croatia" if has_hr else ""}.</p>
    <div class="table-wrap">
    <table class="euro-cats">
      <thead><tr><th scope="col">Spending category</th><th scope="col">Bulgaria</th><th scope="col">Euro area</th>{hr_head}</tr></thead>
      <tbody>
{chr(10).join(crow(r) for r in cats)}
      </tbody>
      <tfoot>{crow(tot)}</tfoot>
    </table>
    </div>
    <p class="note">Change in the price index for each category since {month_name(c['bg_base'])}{f", and for Croatia from {month_name(c['hr_base'])} over the same number of months" if has_hr else ""}.
    {f"Category figures run to {month_name(c['cat_cur'])} because the flash estimate for {month_name(c['cur'])} covers only the overall index." if c['cat_cur'] != c['cur'] else ""}</p>
  </section>"""

    # Month by month.
    bg, ea = idx[("BG", "TOTAL")], idx.get(("EA", "TOTAL"), {})
    mrows = []
    for p in sorted(bg, reverse=True):
        if p <= c["bg_base"]:
            break
        prev = te.add_months(p, -1)
        star = '<span class="flag" title="Flash estimate">*</span>' if bg[p]["status"] == "e" else ""
        mrows.append(f'<tr><th scope="row">{month_short(p)}</th>'
                     f'<td>{te.signed(since(bg, c["bg_base"], p))}{star}</td>'
                     f'{cell(since(bg, prev, p))}'
                     f'{cell(since(ea, c["bg_base"], p))}</tr>')

    flash_note = ('<p class="badge">Flash estimate. Eurostat publishes the final figure '
                  'around the middle of the following month.</p>') if c["flash"] else ""
    study_src = (f'<dt>Changeover estimate</dt><dd>{e(study["publisher"])}, '
                 f'<a href="{e(study["url"])}">{e(study["title"])}</a>, {fmt_date(study["published"])}. '
                 f'Entered by hand from the post; it is the only figure on this page not calculated by our code.</dd>') if study else ""
    hr_src = (" Croatia (HR) is compared with December 2022, the month before it adopted the euro on "
              "January 1, 2023.") if c["hr_total"] is not None else ""

    _chips = []
    _prev = te.add_months(c["cur"], -1)
    _m = since(bg, _prev, c["cur"])
    if _m is not None:
        _chips.append(viz.chip(_m, f"{viz.signed(_m)}% in {month_short(c['cur'])} alone"))
    if c["ea_total"] is not None:
        _d = c["total"] - c["ea_total"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d)} pts vs euro area"))
    _trend = viz.trend(_chips, [bg[p]["value"] for p in sorted(bg) if p >= c["bg_base"]],
                       caption=f"Price level, {month_short(c['bg_base'])} to {month_short(c['cur'])}")
    body = f"""
<article class="indicator">
  {nav.kicker("euro")}
  <h1>Prices since the euro</h1>
  <section class="hero">
    {embed.headline("prices-since-euro-headline", PATH, "Prices in Bulgaria since the euro", f"""
      <span class="num">{e(te.signed(c['total']))}</span>
      <span class="num-label">Change in consumer prices from {month_name(c['bg_base'])} to {month_name(c['cur'])}</span>
      {_trend}
      {flash_note}""",
                    like="prices-since-euro")}
    <div class="explain">
      {''.join(f'<p>{e(x)}</p>' for x in paras)}
    </div>
  </section>

  <section class="block">
    <h2>Bulgaria's first months with the euro next to Croatia's</h2>
    {embed.block("prices-since-euro", PATH, title,
                 legend + '<span class="hint">Change in consumer prices since the month before the switch, %. Month 1 is January 2026 for Bulgaria and the euro area, January 2023 for Croatia. A hollow dot marks a flash estimate.</span>',
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}", BROWSER)}
  </section>
{cat_html}
  <section class="block two">
    <div>
      <h2>What this page compares</h2>
      <p>Bulgaria replaced the lev with the euro on January 1, 2026, at a fixed rate of 1.95583
      leva to the euro. Every figure here starts from December 2025, the last month of the lev,
      and shows how far the price index has moved since. It uses the Harmonised Index of
      Consumer Prices (HICP), which every EU country calculates the same way, so the euro area
      and Croatia can be measured on the same scale. Croatia is the most recent country to have
      switched before Bulgaria, on January 1, 2023.</p>
    </div>
    <div>
      <h2>Why a price rise is not the same as a euro effect</h2>
      <p>Prices go up every year, with or without a new currency, so a rise after the switch
      does not show the switch caused it. Economists estimate the changeover effect by comparing
      what happened with what past patterns would have predicted. The euro area line gives a
      rough sense of what prices did over the same months in countries that already used the
      euro.</p>
    </div>
  </section>

  <section class="block">
    <h2>Month by month since the switch</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria, since {month_short(c['bg_base'])}</th><th scope="col">Bulgaria, from previous month</th><th scope="col">Euro area, since {month_short(c['bg_base'])}</th></tr></thead>
      <tbody>
{chr(10).join(mrows)}
      </tbody>
    </table>
    </div>
    {'<p class="note"><span class="flag">*</span> Flash estimate, subject to revision.</p>' if c['flash'] else ''}
    <p class="download"><a href="/data/hicp-index-since-euro.csv" download>Download the index levels as CSV</a> (Bulgaria, euro area and Croatia, all categories, from {month_name(min(bg))})</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union</dd>
      <dt>Dataset</dt><dd><a href="{BROWSER}">{e(meta.get('dataset_label') or 'HICP, monthly data')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>{e(meta.get('unit_label') or 'Index')} (unit {e(meta['unit'])}), all items and the {len(meta['categories']) - 1} top-level spending categories of ECOICOP version 2. Euro area is the changing composition aggregate (EA).{hr_src}</dd>
      <dt>Latest period</dt><dd>{month_name(c['cur'])}{' (flash estimate)' if c['flash'] else ''}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
      {study_src}
    </dl>
    <p>Each change is the index level in a month divided by the level in the month before the
    switch, minus one. Eurostat publishes the index to two decimal places and we round the
    result to one. Text is generated from the data by code.</p>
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
    source = {"label": f"Eurostat, dataset {meta['dataset']}", "url": BROWSER, "retrieved": meta["retrieved"]}
    summary = {"value": c["total"], "period": c["cur"], "base": c["bg_base"], "flash": c["flash"],
               "lead": lead, "paras": paras, "source": source, "calc": c}
    page_title = f"Prices since the euro: {te.signed(c['total'])} in Bulgaria from {month_short(c['bg_base'])} to {month_short(c['cur'])}"
    return page(page_title, lead, PATH, body), summary
