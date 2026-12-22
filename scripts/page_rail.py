"""The rail safety page. build_site passes in its shared page() wrapper.

No figures are typed here; every number comes from data/rail/. Rates per million train-km are
calculated here from the Eurostat accident counts and train-km."""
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
from eurostat import COUNTRY, EU_MEMBERS

DATA_DIR = ROOT / "data" / "rail"
PATH = "/rail-safety/"
BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
NO_RAIL = {"CY", "MT"}
ACCIDENT_NAMES = {
    "RSTK_MOT": "People hit by a moving train",
    "LVLCROS": "Level crossing accidents",
    "COLLIS": "Collisions",
    "COLLIS_X_LVLCROS": "Collisions",
    "DERAIL": "Derailments",
    "RSTK_FIRE": "Fires on trains",
    "OTH": "Other accidents",
    "UNK": "Unknown",
}
PERSON_NAMES = {
    "UA_PER": "People on the tracks without permission",
    "LV_USR": "People using level crossings",
    "PAS": "Passengers",
    "EMP": "Railway staff",
    "OTH": "Others",
    "UNK": "Unknown",
}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def _read(name: str) -> list[dict]:
    p = DATA_DIR / name
    if not p.exists():
        return []
    with p.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("value", "accidents", "killed", "injured", "goods_train_km", "passenger_train_km"):
            if r.get(k) not in (None, ""):
                r[k] = float(r[k])
    return rows


def load():
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    acc = _read("rail_accidents.csv")
    vic = _read("rail_victims.csv")
    tkm = _read("train_km.csv")
    nsi = _read("nsi_rail_accidents.csv")
    return acc, vic, tkm, nsi, meta


def totals(acc, vic, tkm) -> dict:
    """geo -> period -> {acc, killed, injured, tkm, rate, death_rate}"""
    out: dict[str, dict] = {}
    for r in acc:
        if r["accident"] == "TOTAL":
            out.setdefault(r["geo"], {}).setdefault(r["period"], {})["acc"] = r["value"]
    for r in vic:
        if r["pers_cat"] == "TOTAL":
            k = "killed" if r["victim"] == "KIL" else "injured"
            out.setdefault(r["geo"], {}).setdefault(r["period"], {})[k] = r["value"]
    for r in tkm:
        out.setdefault(r["geo"], {}).setdefault(r["period"], {})["tkm"] = r["value"]
    for g in out.values():
        for d in g.values():
            if d.get("tkm") and "acc" in d:
                d["rate"] = d["acc"] / (d["tkm"] / 1000)
            if d.get("tkm") and "killed" in d:
                d["death_rate"] = d["killed"] / (d["tkm"] / 1000)
    return out


def r2(v: float) -> str:
    return f"{v:.2f}"


def latest_year(t: dict) -> str:
    return max(p for p, d in t["BG"].items() if "rate" in d)


def ranked(t: dict, y: str, key: str = "rate") -> list[tuple[str, float]]:
    vals = {g: t[g][y][key] for g in EU_MEMBERS if g in t and y in t[g] and key in t[g][y]}
    return ranks.order(vals, high_first=True)


def sentences(t: dict) -> tuple[str, list[str]]:
    y = latest_year(t)
    bg, eu = t["BG"][y], t.get("EU27_2020", {}).get(y, {})
    lead = (f"In {y}, Bulgaria's railways had {r2(bg['rate'])} significant accidents for every "
            f"million kilometers run by trains")
    if "rate" in eu:
        lead += f", against an EU average of {r2(eu['rate'])}"
    lead += "."
    rest = []
    ph = ranks.phrase(ranked(t, y), "highest")
    if ph:
        rest.append(f"Bulgaria's rate was {ph}.")
    s = f"There were {bg['acc']:.0f} such accidents in {y}"
    if "killed" in bg:
        s += f", in which {bg['killed']:.0f} people died"
        if "injured" in bg:
            s += f" and {bg['injured']:.0f} were seriously injured"
    rest.append(s + ".")
    if "death_rate" in bg and "death_rate" in eu:
        rest.append(f"Measured the same way, deaths came to {r2(bg['death_rate'])} per million "
                    f"train-kilometers, compared with {r2(eu['death_rate'])} across the EU.")
    return lead, rest


def build(page, fmt_date) -> tuple[str, dict]:
    acc, vic, tkm, nsi, meta = load()
    e = html.escape
    t = totals(acc, vic, tkm)
    y = latest_year(t)
    bg = t["BG"][y]
    lead, rest = sentences(t)

    years = sorted(p for p, d in t["BG"].items() if "rate" in d)
    bg_pts = [{"period": p, "value": t["BG"][p]["rate"], "status": ""} for p in years]
    eu_pts = [{"period": p, "value": t["EU27_2020"][p]["rate"], "status": ""}
              for p in years if "rate" in t.get("EU27_2020", {}).get(p, {})]
    # Eurostat's train-km table has an EU total only for recent years; draw the EU line only
    # when there are enough points to make a line.
    with_eu = len(eu_pts) >= 3
    series = [{"name": "Bulgaria", "key": "bg", "points": bg_pts}]
    if with_eu:
        series.append({"name": "EU", "key": "ea", "points": eu_pts})
    title = (f"Significant rail accidents per million train-km, Bulgaria{' and EU' if with_eu else ''}, "
             f"{years[0]} to {y}")
    eu_y = t.get("EU27_2020", {}).get(y, {})
    legend = ('<span class="key s-bg"></span>Bulgaria '
              + ('<span class="key s-ea"></span>EU ' + viz.GAP_KEYS if with_eu else '')
              + '<span class="hint">Significant accidents per million train-km.'
              + (f' EU average in {y}: {r2(eu_y["rate"])}.' if not with_eu and "rate" in eu_y else '')
              + '</span>')
    opts = dict(gap=("bg", "ea"), tick_fmt=lambda v: f"{v:g}", value_fmt=r2, hover_label=str,
                x_label=lambda p: p if int(p) % 2 == 0 else "")
    chart = (line_chart(series, title, 720, 360, "wide", **opts)
             + line_chart(series, title, 360, 300, "narrow",
                          **{**opts, "x_label": lambda p: p if int(p) % 4 == 0 else ""}))

    rate_ranked = ranked(t, y)
    no_tkm = [COUNTRY[g] for g in EU_MEMBERS if g not in NO_RAIL and g not in {x for x, _ in rate_ranked}]
    miss = ""
    if no_tkm:
        miss = (" Eurostat's train-kilometer table has no " + y + " figure for "
                + (", ".join(no_tkm[:-1]) + " and " + no_tkm[-1] if len(no_tkm) > 1 else no_tkm[0])
                + ", so they are left out.")
    miss = miss.replace(" Netherlands", " the Netherlands") + " Cyprus and Malta have no railways."

    types = sorted((r for r in acc if r["geo"] == "BG" and r["period"] == y
                    and r["accident"] in ACCIDENT_NAMES and r["accident"] != "COLLIS_X_LVLCROS" and r["value"] > 0),
                   key=lambda r: -r["value"])
    people = sorted((r for r in vic if r["geo"] == "BG" and r["period"] == y and r["victim"] == "KIL"
                     and r["pers_cat"] in PERSON_NAMES and r["value"] > 0), key=lambda r: -r["value"])
    detail = ""
    if types or people:
        trows = "".join(f'<tr><th scope="row">{e(ACCIDENT_NAMES[r["accident"]])}</th><td>{r["value"]:.0f}</td></tr>'
                        for r in types)
        prows = "".join(f'<tr><th scope="row">{e(PERSON_NAMES[r["pers_cat"]])}</th><td>{r["value"]:.0f}</td></tr>'
                        for r in people)
        first = ""
        if types:
            top = types[0]
            first = (f"<p>The most common kind of significant accident in {y} was "
                     f"{e(ACCIDENT_NAMES[top['accident']].lower())}, with {top['value']:.0f} of the "
                     f"{bg['acc']:.0f}.</p>")
        detail = f"""
  <section class="block two">
    <div>
      <h2>Accidents by kind, {y}</h2>
      {first}
      <div class="table-wrap"><table>
        <thead><tr><th scope="col">Kind of accident</th><th scope="col">Number</th></tr></thead>
        <tbody>{trows}</tbody>
      </table></div>
    </div>
    <div>
      <h2>Who died, {y}</h2>
      <p>Deaths in significant accidents, by the role of the person on the railway. Suicides
      are counted separately and are not included.</p>
      <div class="table-wrap"><table>
        <thead><tr><th scope="col">Person</th><th scope="col">Killed</th></tr></thead>
        <tbody>{prows}</tbody>
      </table></div>
    </div>
  </section>"""

    nsi_block, nsi_dd = "", ""
    if nsi:
        n = nsi[-1]
        same = next((x for x in nsi if x["period"] == y), None)
        cmp = ""
        if same and same["accidents"] != bg["acc"]:
            cmp = (f" The Eurostat table above shows {bg['acc']:.0f} significant accidents for {y}. "
                   f"Both counts are shown as published.")
        nrows = "".join(
            f'<tr><th scope="row">{x["period"]}</th><td>{x["accidents"]:.0f}</td><td>{x["killed"]:.0f}</td>'
            f'<td>{x["injured"]:.0f}</td></tr>' for x in reversed(nsi))
        nm = meta.get("nsi", {})
        nsi_block = f"""
  <section class="block">
    <h2>Accidents in the national statistics</h2>
    <p>The National Statistical Institute (NSI) publishes its own yearly count of railway
    accidents, with the people killed and injured. In {n['period']} it recorded
    {n['accidents']:.0f} accidents, {n['killed']:.0f} people killed and {n['injured']:.0f}
    injured.{cmp}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Accidents</th><th scope="col">Killed</th><th scope="col">Injured</th></tr></thead>
      <tbody>{nrows}</tbody>
    </table></div>
  </section>"""
        links = " and ".join(f'<a href="{e(u)}">{e(f)}</a>' for f, u in zip(nm.get("files", []), nm.get("urls", [])))
        nsi_dd = (f'<dt>National figures</dt><dd>National Statistical Institute (NSI), '
                  f'<a href="{e((nm.get("pages") or [""])[0])}">Railway accidents, persons killed and injured</a> '
                  f'and train-kilometres, files {links}. Retrieved {fmt_date(nm.get("retrieved", ""))}.</dd>')

    eu_t = t.get("EU27_2020", {})
    rows = "\n".join(
        f'<tr><th scope="row">{p}</th><td>{t["BG"][p]["acc"]:.0f}</td>'
        f'<td>{t["BG"][p].get("killed", 0):.0f}</td>'
        f'<td>{t["BG"][p]["tkm"] / 1000:.1f}</td><td>{r2(t["BG"][p]["rate"])}</td>'
        f'<td>{r2(eu_t[p]["rate"]) if "rate" in eu_t.get(p, {}) else "n/a"}</td></tr>'
        for p in reversed(years))
    am, vm, km = meta["accidents"], meta["victims"], meta["train_km"]

    _chips = []
    if len(bg_pts) > 1:
        _d = bg["rate"] - bg_pts[-2]["value"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d, 2)} on {bg_pts[-2]['period']}", 2))
    _eu = t.get("EU27_2020", {}).get(y, {})
    if "rate" in _eu:
        _d = bg["rate"] - _eu["rate"]
        _chips.append(viz.chip(_d, f"{viz.signed(_d, 2)} vs EU", 2))
    _trend = viz.trend(_chips, [r["value"] for r in bg_pts], caption=f"{bg_pts[0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("rail")}
  <h1>Rail safety in Bulgaria</h1>
  <section class="hero">
    {embed.headline("rail-safety-headline", PATH, "Rail accident rate in Bulgaria", f"""
      <span class="num">{r2(bg['rate'])}</span>
      <span class="num-label">Significant rail accidents per million train-kilometers, {y}</span>
      {_trend}""",
                    like="rail-safety")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Accident rate in Bulgaria since {years[0]}</h2>
    {embed.block("rail-safety", PATH, title, legend, chart, f"Eurostat, datasets {am['dataset']} and {km['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                 BROWSER.format(am["dataset"]))}
    <p class="note">Bulgaria has few accidents in absolute numbers, so one more or one fewer moves its rate visibly from year to year.</p>
  </section>

  <section class="block">
    <h2>Accident rates across the EU, {y}</h2>
    <p>Countries are listed from the highest rate to the lowest.</p>
    {embed.visual("rail-accidents-eu", PATH, f"Rail accident rates across the EU, {y}", f"""<ol class="ranking">
{ranks.bars(rate_ranked, r2)}
    </ol>""",
                  legend=f"Significant accidents per million train-kilometers, {y}.",
                  like="rail-safety")}
    <p class="note">Significant accidents per million train-km, {y}.{e(miss)}</p>
  </section>
{detail}
{nsi_block}

  <section class="block two">
    <div>
      <h2>What counts as a significant accident</h2>
      <p>Under EU railway safety rules, an accident is significant when a moving train or other
      rail vehicle is involved and at least one person is killed or seriously injured, or the
      damage to track, trains or the environment reaches €150,000, or traffic on a main line is
      stopped for six hours or more. Accidents in workshops and depots are not included.</p>
    </div>
    <div>
      <h2>Why accidents are compared with train-kilometers</h2>
      <p>Countries with more trains on the move have more chances for an accident. Dividing the
      number of accidents by the distance all trains traveled in the year, counted in millions
      of kilometers, makes small and large rail networks comparable. Eurostat uses the same
      measure in its railway safety reports.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Accidents</th><th scope="col">Killed</th><th scope="col">Train-km, millions</th><th scope="col">Rate, Bulgaria</th><th scope="col">Rate, EU</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/rail-accidents.csv" download>Download accidents as CSV</a> &middot; <a href="/data/rail-victims.csv" download>Download victims as CSV</a> &middot; <a href="/data/train-km.csv" download>Download train-km as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from reports by national safety authorities to the European Union Agency for Railways</dd>
      <dt>Accidents</dt><dd><a href="{BROWSER.format(am['dataset'])}">{e(am.get('dataset_label') or 'Rail accidents by type of accident')}</a>, code {e(am['dataset'])}, number (NR). Updated by Eurostat {fmt_date(am.get('eurostat_updated', ''))}. <a href="{e(am['query_url'])}">API query</a></dd>
      <dt>Victims</dt><dd><a href="{BROWSER.format(vm['dataset'])}">{e(vm.get('dataset_label') or 'Rail accident victims')}</a>, code {e(vm['dataset'])}, killed (KIL) and seriously injured (INJ_SRL), all accidents. Updated by Eurostat {fmt_date(vm.get('eurostat_updated', ''))}. <a href="{e(vm['query_url'])}">API query</a></dd>
      <dt>Train-kilometers</dt><dd><a href="{BROWSER.format(km['dataset'])}">{e(km.get('dataset_label') or 'Train traffic performance')}</a>, code {e(km['dataset'])}, goods and passenger trains (TOTAL), thousand train-km (THS_TRKM). Updated by Eurostat {fmt_date(km.get('eurostat_updated', ''))}. <a href="{e(km['query_url'])}">API query</a></dd>
      {nsi_dd}
      <dt>Latest period</dt><dd>{y}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Accident and victim counts are those published by
    Eurostat and NSI; the rates per million train-km and the rankings are our calculation.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>,
    and from the National Statistical Institute of Bulgaria.</p>
  </section>
</article>
"""
    summary = {"value": bg["rate"], "period": y, "status": "", "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, datasets {am['dataset']} and {km['dataset']}",
                          "url": BROWSER.format(am["dataset"]), "retrieved": meta["retrieved"]}}
    page_title = f"Rail safety in Bulgaria: {r2(bg['rate'])} accidents per million train-km in {y}"
    return page(page_title, lead, PATH, body), summary
