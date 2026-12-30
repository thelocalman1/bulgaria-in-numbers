"""Export 1080x1350 PNG social cards (Instagram and Facebook portrait) for every indicator.

Run after build_site.py. Each card is built as a small HTML page from the same data and
text helpers as the site, then photographed by headless Chrome (installed on GitHub's
runners, so nothing extra is needed). Output goes to site/social/: one PNG per indicator,
a caption text file beside each one, and an index page for downloading them.

No figure is typed here. Every number comes from the files in data/.
"""
from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SITE_DIR, month_name, month_short  # noqa: E402
from eurostat import COUNTRY  # noqa: E402
import text_templates as tt  # noqa: E402

ASSETS = ROOT / "social"
OUT_DIR = SITE_DIR / "social"
W, H = 1080, 1350
SITE = "bulgariainnumbers.eu"

# Style F palette (see site_static/assets/style.css).
BG, FIELD, INK, INK2 = "#FAFAF7", "#EEEEE8", "#111111", "#5C5C56"
ACCENT, OTHER, GRID = "#2338D4", "#8E8E86", "#D6D6CE"
RED = "#C0392B"  # Croatia on the prices since the euro card

BAR_LABEL_W = 250

COUNTRY_NAMES = {**COUNTRY, "EU27_2020": "EU", "EA": "Euro area", "EA20": "Euro area",
                 "EA21": "Euro area"}


# ---------------------------------------------------------------------------
# Small SVG charts drawn for the card size. Bulgaria is always the accent color.

def _ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    from chart import nice_ticks
    return nice_ticks(lo, hi, n)


def svg_lines(series: list[dict], x_label, fmt, tick_fmt, w: int = 840, h: int = 300,
              floor_zero: bool = True) -> str:
    """series: [{name, color, points:[(period, value)]}], first is Bulgaria (drawn on top)."""
    pl, pr, pt, pb = 64, 150, 14, 40
    periods = sorted({p for s in series for p, _ in s["points"]})
    xi = {p: i for i, p in enumerate(periods)}
    vals = [v for s in series for _, v in s["points"]]
    lo = min(0, min(vals)) if floor_zero else min(vals)
    ticks = _ticks(lo, max(vals))
    while ticks[-1] < max(vals):  # nice_ticks can stop just under the top value
        ticks.append(round(ticks[-1] + ticks[1] - ticks[0], 6))
    lo, hi = ticks[0], ticks[-1]
    pw, ph = w - pl - pr, h - pt - pb

    def x(p):
        return pl + pw * xi[p] / max(1, len(periods) - 1)

    def y(v):
        return pt + ph * (hi - v) / (hi - lo)

    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    for t in ticks:
        out.append(f'<line x1="{pl}" x2="{w - pr}" y1="{y(t):.1f}" y2="{y(t):.1f}" '
                   f'stroke="{INK if t == 0 and lo < 0 else GRID}" stroke-width="{2 if t == 0 and lo < 0 else 1.5}"/>')
        out.append(f'<text x="{pl - 12}" y="{y(t) + 8:.1f}" text-anchor="end" class="tick">{tick_fmt(t)}</text>')
    for p in periods:
        lab = x_label(p)
        if lab:
            out.append(f'<text x="{x(p):.1f}" y="{h - 6}" text-anchor="middle" class="tick">{lab}</text>')
    labels = []
    for s in reversed(series):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(p):.1f},{y(v):.1f}" for i, (p, v) in enumerate(s["points"]))
        width = 5 if s is series[0] else 3.5
        out.append(f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="{width}" '
                   f'stroke-linejoin="round" stroke-linecap="round"/>')
        p, v = s["points"][-1]
        out.append(f'<circle cx="{x(p):.1f}" cy="{y(v):.1f}" r="8" fill="{s["color"]}"/>')
        labels.append([y(v), x(p), s["name"], fmt(v), s["color"]])
    labels.sort()
    for i in range(1, len(labels)):
        if labels[i][0] - labels[i - 1][0] < 58:
            labels[i][0] = labels[i - 1][0] + 58
    for ly, lx, name, val, color in labels:
        out.append(f'<text x="{lx + 18:.1f}" y="{ly - 4:.1f}" class="endname">{html.escape(name)}</text>')
        out.append(f'<text x="{lx + 18:.1f}" y="{ly + 26:.1f}" class="endval" fill="{color}">{html.escape(val)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def svg_bars(rows: list[dict], fmt, w: int = 840, row_h: int = 50, gap: int = 18) -> str:
    """Horizontal bars from zero. rows: [{name, value, accent}] in display order."""
    label_w, value_w = BAR_LABEL_W, 150
    h = len(rows) * (row_h + gap) - gap
    top = max(r["value"] for r in rows)
    bw = w - label_w - value_w
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    for i, r in enumerate(rows):
        y0 = i * (row_h + gap)
        length = max(4, bw * r["value"] / top)
        color = ACCENT if r.get("accent") else OTHER
        weight = ' font-weight="600"' if r.get("accent") else ""
        out.append(f'<text x="0" y="{y0 + row_h / 2 + 11:.1f}" class="barname"{weight}>{html.escape(r["name"])}</text>')
        out.append(f'<rect x="{label_w}" y="{y0}" width="{length:.1f}" height="{row_h}" fill="{color}"/>')
        out.append(f'<text x="{label_w + length + 16:.1f}" y="{y0 + row_h / 2 + 11:.1f}" class="barval"'
                   f'{weight}>{html.escape(fmt(r["value"]))}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# One function per indicator. Each returns a card dict, or None if its data is missing.

def _pts(series: list[dict], key: str = "value") -> list[tuple[str, float]]:
    return [(r["period"], r[key]) for r in series]


def card_inflation() -> dict:
    import build_site
    by_geo, meta = build_site.load()
    bg, ea, eu = by_geo["BG"], by_geo.get("EA", []), by_geo.get("EU27_2020", [])
    cur = bg[-1]
    ya = build_site.year_before(cur["period"])
    ea_cur = next((r for r in ea if r["period"] == cur["period"]), None)
    cost = 100 * (1 + cur["value"] / 100)
    sentence = (f"A shopping trip that cost €100 in {month_name(ya)} cost about €{cost:.2f} "
                f"in {month_name(cur['period'])}.")
    if ea_cur:
        sentence += f" Across the euro area, prices rose {tt.fmt_pct(ea_cur['value'])}."
    start = bg[-36]["period"] if len(bg) >= 36 else bg[0]["period"]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts([r for r in bg if r["period"] >= start])},
              {"name": "Euro area", "color": OTHER, "points": _pts([r for r in ea if r["period"] >= start])}]
    flash = cur["status"] == "e"
    lead = build_site.tt.headline_sentence(cur, ya)
    return {
        "slug": "inflation", "path": "/inflation/", "kicker": "Prices",
        "question": "How fast are prices rising in Bulgaria?",
        "figure": tt.fmt_pct(cur["value"]),
        "label": f"Annual inflation, {month_name(cur['period'])}" + (", flash estimate" if flash else ""),
        "sentence": sentence,
        "visual": svg_lines(series, lambda p: p[:4] if p.endswith("-01") else None,
                            lambda v: tt.fmt_pct(v), lambda t: f"{t:g}%"),
        "caption": f"Annual inflation, %, {month_short(start)} to {month_short(cur['period'])}",
        "source": f"Eurostat, HICP annual rate of change ({meta['dataset']})",
        "post": [lead, sentence],
    }


def card_wages() -> dict:
    import page_wages
    import text_wages as tw
    with (page_wages.DATA_DIR / "average_wage_quarterly.csv").open(newline="") as f:
        rows = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
    cur = rows[-1]
    prev = next((r for r in rows if r["period"] == tw.year_before(cur["period"])), None)
    g = tw.growth(cur, prev)
    sentence = ""
    if g is not None:
        sentence = (f"That is {tw.pct(abs(g))} {'more' if g >= 0 else 'less'} than in the same months "
                    f"of {prev['period'][:4]}, when the average was {tw.eur(prev['value'])}.")
    last = rows[-12:]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts(last)}]
    prov = "p" in cur["status"]
    return {
        "slug": "average-wage", "path": "/wages/", "kicker": "Work and pay",
        "question": "How much do employees in Bulgaria earn?",
        "figure": tw.eur(cur["value"]),
        "label": f"Average monthly wage before tax, {tw.quarter_months(cur['period'])}"
                 + (", provisional" if prov else ""),
        "sentence": sentence,
        "visual": svg_lines(series, lambda p: p[:4] if p.endswith("Q1") else None,
                            tw.eur, lambda t: f"€{t:,.0f}"),
        "caption": f"Average monthly wage, euros, by quarter, {tw.quarter_short(last[0]['period'])} "
                   f"to {tw.quarter_short(cur['period'])}",
        "source": "National Statistical Institute (NSI), average monthly wages and salaries",
        "post": [tw.headline_sentence(cur, prev)],
    }


def card_minimum_wage() -> dict:
    import page_minwage
    import text_minwage as tm
    data, decrees, meta = page_minwage.load()
    cur, nxt = page_minwage.in_force(decrees, date.today())
    sentence = f"That works out to {tm.eur(cur['hourly_eur'], True)} an hour."
    if nxt:
        sentence += (f" From {tm.long_date(nxt['effective_from'])}, the minimum rises to "
                     f"{tm.eur(nxt['monthly_eur'])} a month.")
    period = max(r["period"] for r in data if r["geo"] == "BG" and r["currency"] == "EUR")
    by = {r["geo"]: r for r in data if r["period"] == period and r["currency"] == "EUR"}
    bars = [{"name": COUNTRY_NAMES[g], "value": by[g]["value"], "accent": g == "BG"}
            for g in ("BG", "RO", "HU", "HR", "EL") if g in by]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "minimum-wage", "path": "/wages/", "kicker": "Work and pay",
        "question": "What is the lowest legal wage in Bulgaria?",
        "figure": tm.eur(cur["monthly_eur"]),
        "label": f"Monthly minimum wage before tax, since {tm.long_date(cur['effective_from'])}",
        "sentence": sentence,
        "visual": svg_bars(bars, lambda v: tm.eur(v)),
        "caption": f"Monthly minimum wage in euros, {tm.half_name(period)}, Bulgaria and nearby EU countries",
        "source": (f"{cur['act']}; Eurostat ({meta['dataset']})" if not nxt else
                   "Council of Ministers decrees in force now and from "
                   f"{tm.long_date(nxt['effective_from'])}; Eurostat ({meta['dataset']})"),
        "post": [tm.headline_sentence(cur, date.today()), sentence.split(". ", 1)[-1] if nxt else ""],
    }


def card_unemployment() -> dict:
    import page_unemployment as pu
    import text_unemployment as tu
    by, meta = pu.load()
    bg = by[("BG", "TOTAL")]
    eu = by.get(("EU27_2020", "TOTAL"), [])
    cur = bg[-1]
    eu_cur = next((r for r in eu if r["period"] == cur["period"]), None)
    lead = tu.headline_sentence(cur)
    n = round(cur["value"])
    share = f"about {tu.WORDS.get(n, str(n))} in every 100" if n >= 1 else "fewer than one in every 100"
    sentence = f"That is {share} people who were working or looking for work."
    if eu_cur:
        sentence += f" The rate for the whole EU was {tt.fmt_pct(eu_cur['value'])}."
    start = bg[-60]["period"] if len(bg) >= 60 else bg[0]["period"]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts([r for r in bg if r["period"] >= start])},
              {"name": "EU", "color": OTHER, "points": _pts([r for r in eu if r["period"] >= start])}]
    return {
        "slug": "unemployment", "path": "/unemployment/", "kicker": "Work and pay",
        "question": "How many people in Bulgaria are out of work?",
        "figure": tt.fmt_pct(cur["value"]),
        "label": f"Unemployment rate, {month_name(cur['period'])}, seasonally adjusted",
        "sentence": sentence,
        "visual": svg_lines(series, lambda p: p[:4] if p.endswith("-01") else None,
                            tt.fmt_pct, lambda t: f"{t:g}%"),
        "caption": f"Unemployment rate, % of the labor force aged 15 to 74, {month_short(start)} "
                   f"to {month_short(cur['period'])}",
        "source": f"Eurostat, unemployment by sex and age, monthly ({meta['dataset']})",
        "post": [lead, sentence.split(". ", 1)[1] if eu_cur else ""],
    }


def card_population() -> dict:
    import page_population as pp
    import text_population as tp
    by, meta = pp.load()
    pop = by[("BG", "JAN")]
    cur = pop[-1]
    prev = next((r for r in pop if int(r["period"]) == int(cur["period"]) - 1), None)
    sentence = ""
    if prev:
        diff = cur["value"] - prev["value"]
        if diff == 0:
            sentence = "That was the same as a year earlier."
        else:
            sentence = (f"That was {tp.num(abs(diff))} {'fewer' if diff < 0 else 'more'} than a year "
                        f"earlier, a {'fall' if diff < 0 else 'rise'} of "
                        f"{tp.pct(abs(100 * diff / prev['value']))}.")
    peak = max(pop, key=lambda r: r["value"])
    if peak is not cur:
        sentence += (f" The population was largest at the start of {peak['period']}, at "
                     f"{tp.millions(peak['value'])}.")
    first = max(pop[0]["period"], "1980")
    pts = [(r["period"], r["value"] / 1e6) for r in pop if r["period"] >= first]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": pts}]
    return {
        "slug": "population", "path": "/population/", "kicker": "People",
        "question": "How many people live in Bulgaria?",
        "figure": f"{cur['value'] / 1e6:.2f}", "unit": "million",
        "label": f"Residents on January 1, {cur['period']}",
        "sentence": sentence,
        "visual": svg_lines(series, lambda p: p if p.endswith("0") else None,
                            lambda v: f"{v:.2f}M", lambda t: f"{t:g}M", floor_zero=False),
        "caption": f"Residents on January 1, millions, {first} to {cur['period']}",
        "source": f"Eurostat ({meta['dataset']}), from National Statistical Institute data",
        "post": [tp.headline_sentence(cur, prev), tp.peak_sentence(pop)],
    }


def card_gdp() -> dict:
    import page_gdp as pg
    import text_gdp as tg
    by, meta = pg.load()
    gdp = by[("BG", "GDP")]
    cur = gdp[-1]
    then = next((r for r in gdp if r["period"] == tg.ACCESSION), None)
    sentence = f"If the EU average is 100, Bulgaria scores {cur['value']:.0f}."
    if then:
        sentence += f" In {tg.ACCESSION}, the year it joined the EU, it scored {then['value']:.0f}."
    y = cur["period"]
    bars = [{"name": COUNTRY_NAMES[g], "value": r["value"], "accent": g == "BG"}
            for g in ("BG", "RO", "HR", "EL", "EU27_2020")
            for r in by.get((g, "GDP"), []) if r["period"] == y]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "gdp-per-person", "path": "/gdp-per-person/", "kicker": "Economy",
        "question": "How rich is Bulgaria compared with the EU?",
        "figure": tg.idx(cur["value"]),
        "label": f"GDP per person as a share of the EU average, adjusted for prices, {y}"
                 + (", provisional" if "p" in cur["status"] else ""),
        "sentence": sentence,
        "visual": svg_bars(bars, lambda v: f"{v:.0f}"),
        "caption": f"GDP per person in purchasing power standards, EU = 100, {y}",
        "source": f"Eurostat, price level indices and real expenditures ({meta['index']['dataset']})",
        "post": [tg.headline_sentence(cur), sentence],
    }


def card_ai() -> dict | None:
    import page_innovation as pi
    if not pi.available():
        return None
    by, meta = pi.load()
    cur = by[("ai", "BG")][-1]
    y = cur["period"]
    lead, rest = pi.ai_sentences(by)
    bars = [{"name": COUNTRY_NAMES[g], "value": r["value"], "accent": g == "BG"}
            for g in ("BG", "RO", "HR", "EL", "EU27_2020")
            for r in by.get(("ai", g), []) if r["period"] == y]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "ai-use", "path": pi.PATH, "kicker": "Economy",
        "question": "How many Bulgarian companies use AI?",
        "figure": pi.pct(cur["value"]),
        "label": f"Companies with 10 or more employees using AI, {y}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pi.pct),
        "caption": f"Companies with 10 or more employees using AI, {y}",
        "source": f"Eurostat, ICT usage in enterprises ({meta['ai']['dataset']})",
        "post": [lead] + rest[:1],
    }


def card_industry() -> dict | None:
    import page_industry as pi
    from text_euro import signed
    if not pi.available():
        return None
    by, meta = pi.load()
    idx = by[("BG", "I21")]
    ea = by.get(("EA", "I21"), [])
    cur = by[("BG", "PCH_PRE")][-1]
    lead, paras = pi.sentences(by)
    start = idx[-36]["period"] if len(idx) >= 36 else idx[0]["period"]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts([r for r in idx if r["period"] >= start])},
              {"name": "Euro area", "color": OTHER, "points": _pts([r for r in ea if r["period"] >= start])}]
    return {
        "slug": "industrial-production", "path": pi.PATH, "kicker": "Economy",
        "question": "Is Bulgarian industry producing more?",
        "figure": signed(cur["value"]),
        "label": f"Change in industrial output on the previous month, {month_name(cur['period'])}",
        "sentence": (paras[-1].split(". ")[-1] if paras else lead),
        "visual": svg_lines(series, lambda p: p[:4] if p.endswith("-01") else None,
                            lambda v: f"{v:.1f}", lambda t: f"{t:g}", floor_zero=False),
        "caption": f"Industrial production index, 2021 = 100, seasonally and calendar adjusted, "
                   f"{month_short(start)} to {month_short(idx[-1]['period'])}",
        "source": f"Eurostat, production in industry, monthly ({meta['dataset']})",
        "post": [lead] + paras[-1:],
    }


def card_vacancies() -> dict | None:
    import page_vacancies as pv
    if not pv.available():
        return None
    by, _sectors, _nsi, meta = pv.load()
    cur = by["BG"][-1]
    p = cur["period"]
    lead, rest = pv.sentences(by, meta)
    ea = meta.get("euro_area_code", "EA21")
    bars = [{"name": COUNTRY_NAMES.get(g, "Euro area" if g == ea else g), "value": r["value"],
             "accent": g == "BG"}
            for g in ("BG", "RO", "HR", "EL", ea, "EU27_2020")
            for r in by.get(g, []) if r["period"] == p]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "job-vacancies", "path": pv.PATH, "kicker": "Work and pay",
        "question": "How many jobs in Bulgaria are waiting to be filled?",
        "figure": pv.pct(cur["value"]),
        "label": f"Job vacancy rate, {pv.q_long(p)}" + (", provisional" if "p" in cur["status"] else ""),
        "sentence": rest[1] if len(rest) > 1 else (rest[0] if rest else lead),
        "visual": svg_bars(bars, pv.pct),
        "caption": f"Vacant posts as a share of all posts, {pv.q_long(p)}",
        "source": f"Eurostat, job vacancy statistics ({meta['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_public_finances() -> dict | None:
    import page_public_finances as pf
    if not pf.available():
        return None
    by, _cofog, _imf, meta = pf.load()
    cur = by[("Q", "BG", "GD")][-1]
    p = cur["period"]
    lead, rest = pf.sentences(by, meta)
    ea = meta.get("euro_area_code", "EA21")
    bars = [{"name": COUNTRY_NAMES.get(g, "Euro area" if g == ea else g), "value": r["value"],
             "accent": g == "BG"}
            for g in ("BG", "RO", "HR", "EL", ea, "EU27_2020")
            for r in by.get(("Q", g, "GD"), []) if r["period"] == p]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "government-debt", "path": pf.PATH, "kicker": "Public money",
        "question": "How much does Bulgaria's government owe?",
        "figure": pf.pct(cur["value"]),
        "label": f"Government debt as a share of GDP, {pf.q_short(p)}" + (", provisional" if "p" in cur["status"] else ""),
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pf.pct),
        "caption": f"Government debt, % of GDP, {pf.q_short(p)}",
        "source": f"Eurostat, quarterly government debt ({meta['debt_quarterly']['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_electricity() -> dict | None:
    import page_electricity as pe
    if not pe.available():
        return None
    ember, daily, _h, _b, _meta = pe.load()
    bg, src = pe.wholesale(ember, daily)
    m = list(bg)[-1]
    lead, rest = pe.sentences(bg)
    names = {"BG": "Bulgaria", **dict(pe.NEIGHBORS)}
    bars = [{"name": names[g], "value": (bg[m] if g == "BG" else ember.get(g, {}).get(m)), "accent": g == "BG"}
            for g in ("BG", "RO", "EL", "HU", "RS", "DE")]
    bars = sorted([b for b in bars if b["value"] is not None], key=lambda b: b["value"])
    fmt = lambda v: f"€{v:,.0f}"  # noqa: E731
    return {
        "slug": "electricity-prices", "path": pe.PATH, "kicker": "Energy",
        "question": "How much does electricity cost on Bulgaria's power exchange?",
        "figure": fmt(bg[m]),
        "label": f"Average wholesale price per megawatt-hour, {month_name(m)}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, fmt),
        "caption": f"Day-ahead price, EUR per MWh, {month_name(m)}",
        "source": ("IBEX day-ahead market" if src[m] == "IBEX" else "Ember, from ENTSO-E data")
                  + "; neighbors: Ember, from ENTSO-E data",
        "post": [lead] + rest[:2],
    }


def card_power_mix() -> dict | None:
    import page_electricity as pe
    import power_mix as pm
    from eurostat import COUNTRY
    if not pm.available():
        return None
    q = pm.load()
    p = pm.latest(q)
    lead, rest = pm.sentences(q)
    bars = [{"name": "EU" if g == pm.EU else COUNTRY[g], "value": pm.share(q, "renewables", g, p), "accent": g == "BG"}
            for g in ("BG", pm.EU, "RO", "EL", "HU", "HR") if ("renewables", g, p) in q and ("total", g, p) in q]
    return {
        "slug": "renewable-electricity", "path": pe.PATH, "kicker": "Energy",
        "question": "How much of Bulgaria's electricity is renewable?",
        "figure": pm.pct(pm.share(q, "renewables", "BG", p)),
        "label": f"Renewable share of electricity generation, {pm.q_short(p)}",
        "sentence": rest[-1] if rest else lead,
        "visual": svg_bars(sorted(bars, key=lambda b: -b["value"]), lambda v: f"{v:.0f}%"),
        "caption": f"Renewable share of electricity generation, {pm.q_short(p)}",
        "source": f"Eurostat, electricity generation by source ({pm.DATASET})",
        "post": [lead] + rest[:2],
    }


def card_household_energy() -> dict | None:
    import page_household_energy as m
    from build_site import fmt_date
    if not m.available():
        return None
    c = m.current()
    lead, rest = m.sentences(c, fmt_date)
    shown = ("sofia", "varna", "plovdiv", "ruse", "burgas")
    bars = sorted([{"name": m.COMPANIES[k][0], "value": m.heat_price(c["heat"][k]), "accent": k == "sofia"}
                   for k in shown if k in c["heat"]], key=lambda b: b["value"])
    r = c["power"][m.MAIN]
    return {
        "slug": "household-energy", "path": m.PATH, "kicker": "Prices and energy",
        "question": "What do homes in Bulgaria pay for energy?",
        "figure": m.cents(m.with_vat(m.total(r))),
        "label": f"Day rate per kWh with VAT, Sofia and the west, from {fmt_date(c['start'])}",
        "sentence": rest[-1],
        "visual": svg_bars(bars, lambda v: f"€{v:.0f}"),
        "caption": "District heating, EUR per MWh before VAT",
        "source": f"Regulator KEVR, {c['heat']['sofia']['decision']} and {r['decision']}",
        "post": [lead, rest[-1]],
    }


def card_pensions() -> dict | None:
    import page_pensions as pp
    if not pp.available():
        return None
    monthly, types, _spending, meta = pp.load()
    cur = monthly[-1]
    lead, rest = pp.sentences(monthly, meta)
    names = {"old_age": "Old-age", "disability": "Disability", "social_old_age": "Social old-age",
             "social_disability": "Social disability", "work_accident": "Work accident"}
    bars = sorted([{"name": names[t["key"]], "value": t["avg_eur"], "accent": t["key"] == "old_age"}
                   for t in types if t["key"] in names], key=lambda b: b["value"])
    fmt = lambda v: f"€{v:,.0f}"  # noqa: E731
    return {
        "slug": "pensions", "path": pp.PATH, "kicker": "Public money",
        "question": "How big is the average pension in Bulgaria?",
        "figure": pp.eur(cur["avg_eur"], 0),
        "label": f"Average monthly pension per pensioner, {month_name(cur['period'])}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, fmt),
        "caption": f"Average pension by kind, EUR a month, {meta['period_so_far']}",
        "source": "National Social Security Institute (NOI), statistical bulletin Pensions",
        "post": [lead] + rest[:2],
    }


def card_loans() -> dict | None:
    import page_loans as pl
    if not pl.available():
        return None
    rates, loans, _meta = pl.load()
    r = rates[-1]
    lead, rest = pl.sentences(rates, loans)
    bars = sorted([{"name": n, "value": r[k], "accent": k == "housing"}
                   for k, n in (("consumer", "Consumer"), ("business", "Companies"),
                                ("housing", "Home loans"), ("deposits", "Deposits")) if r[k] != ""],
                  key=lambda b: b["value"])
    fmt = lambda v: f"{v:.2f}%"  # noqa: E731
    return {
        "slug": "interest-rates", "path": pl.PATH, "kicker": "Economy",
        "question": "What do banks in Bulgaria charge for a home loan?",
        "figure": fmt(r["housing"]),
        "label": f"Interest rate on new home loans, {month_name(r['period'])}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, fmt),
        "caption": f"Annual effective rate on new business, %, {month_name(r['period'])}",
        "source": "Bulgarian National Bank, interest rate statistics",
        "post": [lead] + rest[:2],
    }


def card_extdebt() -> dict | None:
    import page_extdebt as pe
    if not pe.available():
        return None
    debt, gdp, _res, _meta = pe.load()
    d = debt[-1]
    lead, rest = pe.sentences(debt, gdp)
    names = {"government": "Government", "central_bank": "Central bank", "banks": "Banks",
             "other_sectors": "Companies", "intercompany": "Group loans"}
    bars = sorted([{"name": n, "value": d[k] / 1000, "accent": k == "government"} for k, n in names.items()
                   if d.get(k) not in ("", None)], key=lambda b: b["value"])
    fmt = lambda v: f"€{v:,.1f}bn"  # noqa: E731
    return {
        "slug": "external-debt", "path": pe.PATH, "kicker": "Economy",
        "question": "How much does Bulgaria owe abroad?",
        "figure": fmt(d["total"] / 1000),
        "label": f"Gross external debt, end of {month_name(d['period'])}",
        "sentence": (f"Without the euro area's technical payment balances, it is "
                     f"{pe.bn(pe.without_eurosystem(d))}." if d["eurosystem"] else lead),
        "visual": svg_bars(bars, fmt),
        "caption": f"External debt by who owes it, EUR billion, {month_name(d['period'])}",
        "source": "Bulgarian National Bank, gross external debt",
        "post": [lead] + rest[:2],
    }


def card_state_budget() -> dict | None:
    import page_public_finances as pf
    mf = pf.load_minfin()
    if not mf:
        return None
    r = mf[-1]
    text = pf.minfin_text(r)
    bal = float(r["balance"])
    months = "January" if r["period"].endswith("-01") else f"January to {month_name(r['period']).split()[0]}"
    bars = [{"name": "Revenue", "value": float(r["revenue"]) / 1000, "accent": False},
            {"name": "Spending", "value": float(r["expenditure"]) / 1000, "accent": True}]
    return {
        "slug": "state-budget", "path": pf.PATH + "#this-year", "kicker": "Public money",
        "question": "Is the budget in surplus or deficit this year?",
        "figure": ("−" if bal < 0 else "+") + f"€{abs(bal) / 1000:.1f}bn",
        "label": f"Consolidated budget balance, {months} {r['period'][:4]}",
        "sentence": text[1],
        "visual": svg_bars(bars, lambda v: f"€{v:,.1f}bn"),
        "caption": f"Revenue and spending, {months} {r['period'][:4]}, EUR billion",
        "source": "Ministry of Finance, monthly budget execution bulletin",
        "post": text[:3],
    }


def card_rail() -> dict | None:
    import page_rail as pr
    if not pr.available():
        return None
    acc, vic, tkm, _nsi, meta = pr.load()
    t = pr.totals(acc, vic, tkm)
    y = pr.latest_year(t)
    lead, rest = pr.sentences(t)
    top = pr.ranked(t, y)[:4]
    if "BG" not in {g for g, _v in top}:
        top = top[:3] + [("BG", t["BG"][y]["rate"])]
    bars = [{"name": COUNTRY_NAMES[g], "value": v, "accent": g == "BG"} for g, v in top]
    if "rate" in t.get("EU27_2020", {}).get(y, {}):
        bars.append({"name": "EU", "value": t["EU27_2020"][y]["rate"], "accent": False})
    return {
        "slug": "rail-safety", "path": pr.PATH, "kicker": "People",
        "question": "How safe are Bulgaria's railways?",
        "figure": pr.r2(t["BG"][y]["rate"]),
        "label": f"Significant rail accidents per million train-kilometers, {y}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pr.r2),
        "caption": f"Significant rail accidents per million train-km, highest in the EU and EU average, {y}",
        "source": f"Eurostat ({meta['accidents']['dataset']}, {meta['train_km']['dataset']}), our calculation",
        "post": [lead] + rest[:2],
    }


def card_road() -> dict | None:
    import page_road as pr
    if not pr.available():
        return None
    deaths, _people, ytd, _monthly, meta = pr.load()
    killed, year, _src = pr.headline(deaths, ytd)
    lead, rest = pr.sentences(deaths, ytd)
    y = pr.latest(deaths)
    top = pr.ranked(deaths, y)[:4]
    if "BG" not in {g for g, _v in top}:
        top = top[:3] + [("BG", pr.series(deaths, "BG", "RT")[y]["value"])]
    bars = [{"name": COUNTRY_NAMES[g], "value": v, "accent": g == "BG"} for g, v in top]
    eu = pr.series(deaths, "EU27_2020", "RT").get(y)
    if eu:
        bars.append({"name": "EU", "value": eu["value"], "accent": False})
    return {
        "slug": "road-safety", "path": pr.PATH, "kicker": "Safety",
        "question": "How many people die on Bulgaria's roads?",
        "figure": pr.whole(killed),
        "label": f"People killed in road accidents in Bulgaria, {year}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pr.r1),
        "caption": f"Road deaths per 100,000 people, highest in the EU and EU average, {y}",
        "source": f"Ministry of Interior; Eurostat ({meta['deaths']['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_crime() -> dict | None:
    import page_crime as pc
    if not pc.available():
        return None
    years, kinds, _prov, monthly, eu, _meta = pc.load()
    lead, rest = pc.sentences(years, kinds, monthly, eu)
    y = int(years[-1]["year"])
    series = [{"name": "Registered", "color": ACCENT,
               "points": [(str(int(r["year"])), r["registered"]) for r in years]},
              {"name": "Solved", "color": OTHER,
               "points": [(str(int(r["year"])), r["solved"]) for r in years]}]
    return {
        "slug": "crime", "path": pc.PATH, "kicker": "Safety",
        "question": "Is crime in Bulgaria going up or down?",
        "figure": pc.whole(years[-1]["registered"]),
        "label": f"Crimes against people and property registered by the police, {y}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda p: p if int(p) % 5 == 0 else "", pc.whole,
                            lambda t: f"{t / 1000:g}k"),
        "caption": f"Crimes registered and solved in the same year, {years[0]['year']:.0f} to {y}",
        "source": "Ministry of Interior, police statistics",
        "post": [lead] + rest[:2],
    }


def card_migration() -> dict | None:
    import page_migration as pm
    if not pm.available():
        return None
    totals, _ages, cit, pop, meta, _pm = pm.load()
    s = pm.years(totals)
    y = s[-1]["year"]
    lead, rest = pm.sentences(totals, cit, pop)
    pts = lambda k: [(str(r["year"]), r[k]) for r in s]  # noqa: E731
    series = [{"name": "Arrived", "color": ACCENT, "points": pts("immigrants")},
              {"name": "Left", "color": OTHER, "points": pts("emigrants")}]
    return {
        "slug": "migration", "path": pm.PATH, "kicker": "People",
        "question": "Do more people move to Bulgaria than leave it?",
        "figure": pm.signed(s[-1]["net"]),
        "label": f"Net migration, {y}: people who moved to Bulgaria minus people who moved abroad",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda p: p if int(p) % 5 == 0 else None,
                            pm.num, lambda t: f"{t / 1000:g}k" if t else "0"),
        "caption": f"People who moved to and from Bulgaria, {s[0]['year']} to {y}",
        "source": f"National Statistical Institute (NSI), international migration ({meta['age']['file']})",
        "post": [lead] + rest[:2],
    }


def card_protection() -> dict | None:
    import page_migration as pm
    import protection as m
    if not pm.available() or not m.available():
        return None
    by, _meta = m.load()
    p = m.latest(by)
    lead, rest = m.sentences(by)
    rows = [r for r in by[("people", "BG")] if r["period"] <= p]
    return {
        "slug": "temporary-protection", "path": pm.PATH, "kicker": "People",
        "question": "How many people from Ukraine have protection in Bulgaria?",
        "figure": m.num(rows[-1]["value"]),
        "label": f"People under temporary protection in Bulgaria, {month_name(p)}",
        "sentence": rest[1],
        "visual": svg_lines([{"name": "Bulgaria", "color": ACCENT, "points": [(r["period"], r["value"]) for r in rows]}],
                            lambda q: q[:4] if q.endswith("-01") else None, m.num, lambda t: f"{t / 1000:g}k" if t else "0"),
        "caption": f"People under temporary protection, {month_name(rows[0]['period'])} to {month_name(p)}",
        "source": "Eurostat, temporary protection (migr_asytpsm)",
        "post": [lead] + rest[1:2],
    }


def card_bnb_forecast() -> dict | None:
    import page_forecasts as pf
    if not pf.available():
        return None
    by, meta = pf.load()
    # The year after the edition's own, so the turn of the year does not make an old edition look new.
    y = str(int(meta["sources"].get("bnb", {}).get("edition", "0000")[:4]) + 1)
    g, i = (by.get(("bnb", "BG", k), {}) for k in ("gdp_growth", "inflation"))
    if y not in g or y not in i:
        return None
    lead = (f"The Bulgarian National Bank expects the economy to grow {g[y]['value']:.1f}% in {y} and inflation to "
            f"average {pf.pct(i[y]['value'])}, according to its {pf.vintage(meta, 'bnb')} forecast.")
    return {
        "slug": "bnb-forecast", "path": pf.PATH, "kicker": "Economy",
        "question": f"What does Bulgaria's central bank expect for {y}?",
        "figure": pf.signed(g[y]["value"]),
        "label": f"Bulgarian National Bank growth forecast for {y}, {pf.vintage(meta, 'bnb')} edition",
        "sentence": lead,
        "visual": svg_bars([{"name": k, "value": v["value"], "accent": k == y} for k, v in sorted(g.items())], pf.signed),
        "caption": "Real GDP growth, with the central bank's forecasts",
        "source": f"Bulgarian National Bank, Macroeconomic Forecast, {pf.vintage(meta, 'bnb')}",
        "post": [lead],
    }


def card_trade() -> dict | None:
    import page_trade as pt
    if not pt.available():
        return None
    bop, fdi, _years, _countries, _trade, meta = pt.load()
    cur = bop[-1]["period"]
    lead, rest = pt.sentences(bop, fdi)
    start = f"{int(cur[:4]) - 6}-01"
    pts = lambda k: [(p["period"], p["value"]) for p in pt.rolling(bop, k, start)]  # noqa: E731
    series = [{"name": "Exports", "color": ACCENT, "points": pts("goods_exports")},
              {"name": "Imports", "color": OTHER, "points": pts("goods_imports")}]
    return {
        "slug": "trade", "path": pt.PATH, "kicker": "Economy",
        "question": "Does Bulgaria earn more abroad than it spends?",
        "figure": pt.bn_signed(pt.twelve(bop, cur, "current_account")),
        "label": f"Current account balance, 12 months to {month_name(cur)}",
        "sentence": (rest[1].split(". ")[0] + ".") if len(rest) > 1 else lead,
        "visual": svg_lines(series, lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else None,
                            lambda v: f"€{v:,.1f}bn", lambda t: f"€{t:g}bn"),
        "caption": f"Exports and imports of goods, 12-month totals, EUR billion, to {month_short(cur)}",
        "source": f"Bulgarian National Bank (BNB), balance of payments ({meta['bop']['file']})",
        "post": [lead] + rest[:2],
    }


def card_farm() -> dict | None:
    import page_farm as pf
    if not pf.available():
        return None
    by, _vals, meta = pf.load()
    cur = by[("BG", "I_N_1")][-1]
    y = cur["period"]
    lead, rest = pf.sentences(by)
    bg15 = by[("BG", "I15")]
    eu15 = by.get(("EU27_2020", "I15"), [])
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts(bg15)},
              {"name": "EU", "color": OTHER, "points": _pts([r for r in eu15 if r["period"] >= bg15[0]["period"]])}]
    return {
        "slug": "farm-productivity", "path": pf.PATH, "kicker": "Economy",
        "question": "Are Bulgarian farms earning more per worker?",
        "figure": pf.change(cur["value"]),
        "label": f"Change in real farm income per full-time worker, {y}"
                 + (", first estimate" if "e" in cur["status"] else ""),
        "sentence": rest[1] if len(rest) > 1 else (rest[0] if rest else lead),
        "visual": svg_lines(series, lambda p: p if int(p) % 5 == 0 else None,
                            lambda v: f"{v:.0f}", lambda t: f"{t:g}", floor_zero=False),
        "caption": f"Real farm income per full-time worker, index 2015 = 100, {bg15[0]['period']} to {y}",
        "source": f"Eurostat, economic accounts for agriculture ({meta['index']['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_fuel() -> dict | None:
    import page_fuel as pf
    import text_fuel as tf
    if not (pf.DATA_DIR / "meta.json").exists():
        return None
    by, _snap, meta = pf.load()
    petrol = by[("BG", "petrol")][-1]
    diesel = next((r for r in by.get(("BG", "diesel"), []) if r["period"] == petrol["period"]), None)
    sentence = ""
    if diesel:
        sentence = f"A liter of diesel cost {tf.eur(diesel['value'])}. "
    sentence += tf.tank_sentence(petrol)
    p = petrol["period"]
    bars = [{"name": COUNTRY_NAMES[g], "value": r["value"], "accent": g == "BG"}
            for g in ("BG", "RO", "EL", "EU27_2020")
            for r in by.get((g, "petrol"), []) if r["period"] == p]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "fuel-prices", "path": "/fuel-prices/", "kicker": "Prices",
        "question": "How much does fuel cost in Bulgaria?",
        "figure": tf.eur(petrol["value"]),
        "label": f"Average price of a liter of Euro-super 95 petrol, week of {tf.day(p)}",
        "sentence": sentence,
        "visual": svg_bars(bars, tf.eur),
        "caption": f"Euro-super 95 petrol, euros per liter including taxes, week of {tf.day(p)}",
        "source": "European Commission, Weekly Oil Bulletin",
        "post": [tf.headline_sentence(petrol, diesel), tf.tank_sentence(petrol)],
    }


def card_fuel_change() -> dict | None:
    import page_fuel as pf
    if not pf.hicp_available():
        return None
    by, _meta_ = pf.load_hicp()
    cur = by[("fuels", "BG")][-1]
    lead, rest = pf.hicp_sentences(by)
    top = [g for g, _v in pf.tp.ranked(by, "fuels", cur["period"], high_first=True)][:4]
    geos = top + [g for g in ("BG", "RO", "EL", pf.tp.EU) if g not in top]
    bars = [{"name": "EU" if g == pf.tp.EU else COUNTRY_NAMES[g], "value": r["value"], "accent": g == "BG"}
            for g in geos for r in by.get(("fuels", g), []) if r["period"] == cur["period"]]
    if any(b["value"] < 0 for b in bars):  # the bar drawing starts at zero
        bars = [b for b in bars if b["value"] >= 0]
    bars.sort(key=lambda r: -r["value"])
    if not bars:
        return None
    when = pf.month_name(cur["period"])
    return {
        "slug": "fuel-price-change", "path": "/fuel-prices/", "kicker": "Prices",
        "question": "How fast are fuel prices changing in Bulgaria?",
        "figure": pf.signed(cur["value"]),
        "label": f"Change in car fuel prices from a year earlier, {when}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pf.signed),
        "caption": f"Car fuel prices, change from a year earlier, {when}",
        "source": "Eurostat (prc_hicp_minr)",
        "post": [lead] + rest[:1],
    }


def card_basket() -> dict | None:
    import page_basket as pb
    import text_basket as tb
    if not pb.available():
        return None
    days, daily, meta, _by, _fmeta = pb.load()
    cur = days[-1]
    d = cur["date"]
    items = pb.items_on(daily, d)
    names = {b["id"]: (b["name"], b["unit"]) for b in meta["basket"]}
    n = len(meta["basket"])
    sentence = tb.change_sentence(days)
    top = sorted(((k, float(r["value"])) for k, r in items.items() if k in names),
                 key=lambda t: -t[1])[:5]
    bars = [{"name": SHORT.get(k, names[k][0]), "value": v, "accent": True} for k, v in top]
    return {
        "slug": "shopping-basket", "path": "/shopping-basket/", "kicker": "Prices",
        "question": "What does a basket of everyday food cost?",
        "figure": tb.eur(cur["total"]),
        "label": f"{n} staple foods at typical shop prices, {tb.day(d)}",
        "sentence": ("One of each, from a kilo of bread to a liter of milk and ten eggs. " + sentence).strip(),
        "visual": svg_bars(bars, tb.eur),
        "caption": "The five most expensive items in the basket, typical price per kilo, liter or 10 eggs",
        "source": f"{meta['institution']}, {meta['portal']} open data",
        "post": [tb.headline_sentence(cur["total"], n, d, below=False), sentence],
    }


def card_euro() -> dict | None:
    import page_euro as pe
    import text_euro as te
    if not pe.available():
        return None
    idx, meta, _studies = pe.load()
    c = pe.compute(idx, meta)
    sentence = te.cost_sentence(c["total"], c["bg_base"], c["cur"])
    if c["ea_total"] is not None:
        sentence += " " + te.euro_area_sentence(c["ea_total"])
    colors = {"bg": ACCENT, "ea": OTHER, "hr": RED}
    names = {"bg": "Bulgaria", "ea": "Euro area", "hr": "Croatia 2023"}
    series = [{"name": names[s["key"]], "color": colors[s["key"]],
               "points": [(p["period"], p["value"]) for p in s["points"]]} for s in pe.chart_series(idx, c)]
    return {
        "slug": "prices-since-euro", "path": pe.PATH, "kicker": "Prices",
        "question": "How have prices changed since Bulgaria adopted the euro?",
        "figure": te.signed(c["total"]),
        "label": f"Change in consumer prices, {month_name(c['bg_base'])} to {month_name(c['cur'])}"
                 + (", flash estimate" if c["flash"] else ""),
        "sentence": sentence,
        "visual": svg_lines(series, pe.x_label, te.signed, lambda t: f"{t:g}%"),
        "caption": "Change since the month before the switch, %, by months with the euro",
        "source": f"Eurostat, HICP index ({meta['dataset']})",
        "post": [te.headline_sentence(c["total"], c["bg_base"], c["cur"]), sentence],
    }


def _change_card(mod, key: str, slug: str, kicker: str, question: str, label: str, line_key: str,
                 line_fmt, line_tick, line_caption: str, when, when_short, since: str, first: str) -> dict | None:
    """Growth, labor costs and construction: change from a year earlier as the figure, and a
    Bulgaria and EU line (line_key) below it."""
    import topic_page as tp
    from page_house_prices import signed
    if not mod.available():
        return None
    by, meta = mod.load()
    cur = by[(key, "BG")][-1]
    p = cur["period"]
    lead, rest = mod.sentences(by)
    bg = [r for r in by[(line_key, "BG")] if r["period"] >= since]
    eu = [r for r in by.get((line_key, tp.EU), []) if r["period"] >= bg[0]["period"]]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts(bg)},
              {"name": "EU", "color": OTHER, "points": _pts(eu)}]
    return {
        "slug": slug, "path": mod.PATH, "kicker": kicker, "question": question,
        "figure": signed(cur["value"]),
        "label": f"{label}, {when(p)}" + (", provisional" if "p" in cur["status"] else ""),
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda q: q[:4] if q.endswith(first) and int(q[:4]) % 2 == 0 else None,
                            line_fmt, line_tick),
        "caption": f"{line_caption}, {when_short(bg[0]['period'])} to {when_short(bg[-1]['period'])}",
        "source": f"Eurostat ({meta['series'][key]['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_growth() -> dict | None:
    import page_growth as m
    from page_house_prices import q_short
    return _change_card(m, m.YOY, "economic-growth", "Economy", "How fast is Bulgaria's economy growing?",
                        "Change in GDP from a year earlier", m.YOY, lambda v: f"{v:.1f}%", lambda t: f"{t:g}%",
                        "Change in GDP from a year earlier", q_short, q_short, "2016-Q1", "Q1")


def card_labor_costs() -> dict | None:
    import page_labor_costs as m
    from page_house_prices import q_short
    return _change_card(m, m.TOTAL, "labor-costs", "Work and pay", "How fast is work getting more expensive for employers?",
                        "Change in hourly labor costs from a year earlier", m.TOTAL, lambda v: f"{v:.1f}%",
                        lambda t: f"{t:g}%", "Hourly labor costs, change from a year earlier", q_short, q_short,
                        "2016-Q1", "Q1")


def card_construction() -> dict | None:
    import page_construction as m
    from common import month_name, month_short
    return _change_card(m, m.YOY, "construction", "Business", "Is Bulgaria building more?",
                        "Change in construction output from a year earlier", m.INDEX, lambda v: f"{v:.0f}",
                        lambda t: f"{t:g}", "Construction output, 2021 = 100", month_name, month_short,
                        "2016-01", "-01")


def card_house_prices() -> dict | None:
    import page_house_prices as ph
    if not ph.available():
        return None
    by, meta = ph.load()
    bg = by[("BG", "TOTAL", "RCH_A")]
    cur, p = bg[-1], bg[-1]["period"]
    lead, rest = ph.sentences(by)
    eu = by.get(("EU27_2020", "TOTAL", "RCH_A"), [])
    start = bg[-20]["period"] if len(bg) >= 20 else bg[0]["period"]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts([r for r in bg if r["period"] >= start])},
              {"name": "EU", "color": OTHER, "points": _pts([r for r in eu if r["period"] >= start])}]
    return {
        "slug": "house-prices", "path": ph.PATH, "kicker": "Prices",
        "question": "How fast are home prices rising in Bulgaria?",
        "figure": ph.signed(cur["value"]),
        "label": f"Change in house prices from a year earlier, {ph.q_short(p)}" + (", provisional" if ph.prov(cur) else ""),
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda q: q[:4] if q.endswith("Q1") else None, ph.pct,
                            lambda t: f"{t:g}%"),
        "caption": f"House prices, change from a year earlier, {ph.q_short(start)} to {ph.q_short(p)}",
        "source": f"Eurostat, house price index ({meta['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_poverty() -> dict | None:
    import page_poverty as pp
    if not pp.available():
        return None
    by, meta = pp.load()
    cur = by[("poverty", "BG")][-1]
    y = cur["period"]
    lead, rest = pp.sentences(by)
    bars = [{"name": COUNTRY_NAMES[g], "value": r["value"], "accent": g == "BG"}
            for g in ("BG", "RO", "EL", "HR", "EU27_2020") for r in by.get(("poverty", g), []) if r["period"] == y]
    bars.sort(key=lambda r: r["value"])
    return {
        "slug": "poverty", "path": pp.PATH, "kicker": "People",
        "question": "How many people in Bulgaria live below the poverty line?",
        "figure": pp.pct(cur["value"]),
        "label": f"Share of people at risk of poverty, {y} survey",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pp.pct),
        "caption": f"Share of people with income below 60% of the national median, {y} survey",
        "source": f"Eurostat, EU-SILC ({meta['datasets']['poverty']['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_forecasts() -> dict | None:
    import page_forecasts as pf
    if not pf.available():
        return None
    by, meta = pf.load()
    y = pf.headline_year(by)
    lead, rest = pf.sentences(by, meta, y)
    bars = [{"name": {"ec": "EU Commission", "bnb": "BNB (Bulgaria)"}.get(s, pf.SOURCES[s]), "value": by[(s, "BG", "gdp_growth")][y]["value"], "accent": s == "ec"}
            for s in pf.SOURCES if y in by.get((s, "BG", "gdp_growth"), {})]
    return {
        "slug": "economic-forecasts", "path": pf.PATH, "kicker": "Economy",
        "question": f"How fast will Bulgaria's economy grow in {y}?",
        "figure": pf.signed(by[("ec", "BG", "gdp_growth")][y]["value"]),
        "label": f"European Commission growth forecast for {y}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, pf.signed),
        "caption": f"Forecasts for Bulgaria's real GDP growth in {y}",
        "source": "European Commission (AMECO), Bulgarian National Bank, IMF, World Bank",
        "post": [lead] + rest[:2],
    }

def _status(r: dict) -> str:
    s = r.get("status", "")
    return ", estimate" if "e" in s else ", provisional" if "p" in s else ""


def _bg_eu_card(mod, key: str, slug: str, question: str, figure_fmt, label: str, caption: str, source: str,
                tick_fmt, kicker: str = "Society") -> dict | None:
    import topic_page as tp
    if not mod.available():
        return None
    by, meta = mod.load()
    bg = by[(key, "BG")]
    cur = bg[-1]
    lead, rest = mod.sentences(by)
    eu = [r for r in by.get((key, tp.EU), []) if r["period"] >= bg[0]["period"]]
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts(bg)}]
    if eu:
        series.append({"name": "EU", "color": OTHER, "points": _pts(eu)})
    step = 5 if int(cur["period"][:4]) - int(bg[0]["period"][:4]) <= 40 else 10
    return {
        "slug": slug, "path": mod.PATH, "kicker": kicker, "question": question,
        "figure": figure_fmt(cur["value"]), "label": f"{label}, {cur['period']}{_status(cur)}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda p: p if int(p) % step == 0 else None, figure_fmt, tick_fmt,
                            floor_zero=False),
        "caption": f"{caption}, {bg[0]['period']} to {cur['period']}",
        "source": f"Eurostat, {source} ({meta['series'][key]['dataset']})",
        "post": [lead] + rest[:2],
    }


def _year_axis(points: list[dict], step: int = 1):
    first = {q["period"] for q in points if q["period"].endswith("-01") and int(q["period"][:4]) % step == 0}
    return lambda p: p[:4] if p in first else None


def card_climate() -> dict | None:
    import page_climate as m
    if not m.available():
        return None
    by, _meta, _eu, _em = m.load()
    bg = by[(m.TOTAL, "BG")]
    lead, rest = m.sentences(by)
    fmt = lambda v: m.num(v) + "%"  # noqa: E731
    return {
        "slug": "business-climate", "path": m.PATH, "kicker": "Business", "question": "How do managers in Bulgaria see business?",
        "figure": fmt(bg[-1]["value"]), "label": f"Business climate indicator, {month_name(bg[-1]['period'])}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines([{"name": "Bulgaria", "color": ACCENT, "points": _pts(bg)}], _year_axis(bg), fmt,
                            lambda t: f"{t:g}%", floor_zero=False),
        "caption": f"Business climate, {month_name(bg[0]['period'])} to {month_name(bg[-1]['period'])}",
        "source": "NSI, business surveys", "post": [lead] + rest[:2]}


def card_producer_prices() -> dict | None:
    import page_producer_prices as m
    if not m.available():
        return None
    nsi, *_ = m.load()
    tot = nsi[m.TOTAL]
    ys = [{"period": r["period"], "value": v, "status": ""} for r in tot
          if r["period"] >= "2018" and (v := m.change(tot, r["period"])) is not None]
    lead, rest = m.sentences(nsi)
    return {
        "slug": "producer-prices", "path": m.PATH, "kicker": "Prices", "question": "Are factories raising their prices?",
        "figure": m.signed(ys[-1]["value"]), "label": f"Change in producer prices in a year, {month_name(ys[-1]['period'])}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines([{"name": "Bulgaria", "color": ACCENT, "points": _pts(ys)}], _year_axis(ys, 2), m.signed,
                            lambda t: f"{t:g}%", floor_zero=True),
        "caption": f"Producer prices in industry, change in a year, {month_name(ys[0]['period'])} to {month_name(ys[-1]['period'])}",
        "source": "NSI, producer price indices in industry", "post": [lead] + rest[:2]}


def card_births() -> dict | None:
    import page_births as m
    return _bg_eu_card(m, m.RATE, "births-and-families", "How many children do women in Bulgaria have?", m.rate,
                       "Children per woman", "Children per woman, Bulgaria and EU", "fertility indicators",
                       lambda t: f"{t:g}", kicker="People")


def card_online() -> dict | None:
    import page_online as m
    return _bg_eu_card(m, m.USE, "life-online", "How many Bulgarians use the internet?", m.pct,
                       "People aged 16 to 74 who use the internet", "People who use the internet, Bulgaria and EU",
                       "internet use survey", lambda t: f"{t:g}%")


def card_health() -> dict | None:
    import page_health as m
    return _bg_eu_card(m, m.LE, "health", "How long do people live in Bulgaria?", lambda v: f"{v:.1f}",
                       "Life expectancy at birth in years", "Life expectancy at birth, Bulgaria and EU, years",
                       "life expectancy", lambda t: f"{t:g}")


def card_education() -> dict | None:
    import page_education as m
    return _bg_eu_card(m, m.EL, "education", "How many young Bulgarians leave school early?",
                       lambda v: f"{v:.1f}%", "Young people aged 18 to 24 who left school early",
                       "Early leavers from education and training, aged 18 to 24, Bulgaria and EU",
                       "education statistics", lambda t: f"{t:g}%")


def card_taxes() -> dict | None:
    import page_taxes as m
    return _bg_eu_card(m, m.TOTAL, "taxes", "How much of Bulgaria's economy goes to taxes?", m.pct,
                       "Taxes and social contributions as a share of GDP",
                       "Taxes and social contributions, % of GDP, Bulgaria and EU", "tax statistics",
                       lambda t: f"{t:g}%", kicker="Money and debt")


def card_eu_money() -> dict | None:
    import page_eu_money as m
    if not m.available():
        return None
    v, years, _meta = m.load()
    t = m.totals(v, years)
    lead, rest = m.sentences(v, years)
    series = [{"name": "Received", "color": ACCENT, "points": [(y, m.received(v, y)) for y in years]},
              {"name": "Paid in", "color": OTHER, "points": [(y, v[("BG", y, "paid")]) for y in years]}]
    return {
        "slug": "eu-money", "path": m.PATH, "kicker": "Money and debt",
        "question": "How much money has Bulgaria received from the EU?",
        "figure": f"€{t['received'] / 1000:.1f}bn", "label": f"Received from the EU, {years[0]} to {years[-1]}",
        "sentence": rest[0],
        "visual": svg_lines(series, lambda p: p if int(p) % 5 == 0 else None, m.short, lambda x: f"€{x / 1000:g}bn"),
        "caption": f"Received from the EU and paid in, per year, {years[0]} to {years[-1]}",
        "source": "European Commission, EU spending and revenue",
        "post": [lead] + rest[:1],
    }


def card_emissions() -> dict | None:
    import page_emissions as m
    if not m.available():
        return None
    by, _meta = m.load()
    bg, eu = by[("index", "BG")], by.get(("index", "EU27_2020"), [])
    cur, first = by[("total", "BG")][-1], bg[0]["period"]
    lead, rest = m.sentences(by)
    series = [{"name": "Bulgaria", "color": ACCENT, "points": _pts(bg)}]
    if eu:
        series.append({"name": "EU", "color": OTHER, "points": _pts(eu)})
    return {
        "slug": "climate-and-emissions", "path": m.PATH, "kicker": "Society", "question": "Is Bulgaria cutting its greenhouse gases?",
        "figure": f"{cur['value']:.1f}", "label": f"Million metric tons of greenhouse gases, {cur['period']}{_status(cur)}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda p: p if int(p) % 10 == 0 else None, lambda v: f"{v:.0f}", lambda t: f"{t:g}",
                            floor_zero=True),
        "caption": f"Emissions, Bulgaria and EU, {first} = 100", "source": "Eurostat, greenhouse gas emissions (env_air_gge)",
        "post": [lead] + rest[:2]}


def card_quality() -> dict | None:
    import page_quality as m
    import topic_page as tp
    if not m.available():
        return None
    by, _meta = m.load()
    cur = by[("life", "BG")][-1]
    r = tp.ranked(by, "life", cur["period"], high_first=True)
    pick = [r[0], next(x for x in r if x[0] == "BG"), *[x for x in r if x[0] in ("RO", "EL", "DE")]]
    eu = tp.at(by.get(("life", tp.EU), []), cur["period"])
    bars = [{"name": COUNTRY_NAMES[g], "value": v, "accent": g == "BG"} for g, v in dict(pick).items()]
    if eu:
        bars.append({"name": COUNTRY_NAMES[tp.EU], "value": eu["value"], "accent": False})
    bars.sort(key=lambda b: -b["value"])
    lead, rest = m.sentences(by)
    return {
        "slug": "quality-of-life", "path": m.PATH, "kicker": "Society", "question": "How satisfied are people in Bulgaria with life?",
        "figure": m.score(cur["value"]), "label": f"Satisfaction with life, from 0 to 10, {cur['period']}{_status(cur)}",
        "sentence": rest[0] if rest else lead, "visual": svg_bars(bars, m.score),
        "caption": f"Average answer from 0 to 10, people aged 16 and over, {cur['period']}",
        "source": "Eurostat, EU-SILC (ilc_pw01)", "post": [lead] + rest[:2]}


def card_waste() -> dict | None:
    import page_waste as m
    return _bg_eu_card(m, m.RATE, "waste-and-recycling", "How much of its waste does Bulgaria recycle?", m.pct,
                       "Municipal waste recycled or composted", "Municipal waste recycled, Bulgaria and EU",
                       "waste statistics", lambda t: f"{t:g}%")


def card_tourism() -> dict | None:
    import page_tourism as m
    from common import month_name, month_short
    if not m.available():
        return None
    by, meta = m.load()
    tot = by[("nights_TOTAL", "BG")]
    cur, p = tot[-1], tot[-1]["period"]
    lead, rest = m.sentences(by)
    start = tot[-37]["period"] if len(tot) > 37 else tot[0]["period"]
    series = [{"name": "Nights", "color": ACCENT, "points": _pts([r for r in tot if r["period"] >= start])}]
    return {
        "slug": "tourism", "path": m.PATH, "kicker": "Economy",
        "question": "How many tourists stay in Bulgaria?",
        "figure": m.big(cur["value"]), "label": f"Nights spent at tourist accommodation, {month_name(p)}{_status(cur)}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_lines(series, lambda q: q[:4] if q.endswith("-01") else None,
                            lambda v: f"{v / 1e6:.1f}m", lambda t: f"{t / 1e6:g}m"),
        "caption": f"Nights spent at tourist accommodation per month, {month_short(start)} to {month_short(p)}",
        "source": f"Eurostat, tourism statistics ({meta['series']['nights_TOTAL']['dataset']})",
        "post": [lead] + rest[:2],
    }


def card_elections() -> dict | None:
    import page_elections as m
    if not m.available():
        return None
    turnout, results, _meta = m.load()
    last = turnout[-1]
    lead, rest = m.sentences(turnout, results)
    parl = [t for t in turnout if t["kind"] == "parliament"][-6:]
    bars = [{"name": m.day(t["date"]), "value": t["turnout"], "accent": t is parl[-1]} for t in parl]
    return {
        "slug": "elections", "path": m.PATH, "kicker": "Society",
        "question": "How many Bulgarians vote?",
        "figure": f"{last['turnout']:.1f}%", "label": f"Turnout, {m.label(last)}",
        "sentence": rest[0] if rest else lead,
        "visual": svg_bars(bars, lambda v: f"{v:.1f}%"),
        "caption": "Turnout in the latest National Assembly elections, % of voters on the lists",
        "source": "Central Election Commission (CIK), our calculation",
        "post": [lead] + rest[:2],
    }


# Short display names for the basket bars (labels only; prices come from the data).
SHORT = {"cheese": "White cheese", "mince": "Minced meat", "chicken": "Whole chicken",
         "oil": "Sunflower oil", "flour": "Flour", "eggs": "Eggs (10)"}

CARDS = [card_inflation, card_wages, card_minimum_wage, card_unemployment, card_vacancies,
         card_population, card_migration, card_protection, card_road, card_crime, card_rail, card_gdp, card_industry, card_ai, card_farm, card_trade, card_public_finances, card_state_budget, card_pensions, card_loans, card_extdebt, card_electricity, card_power_mix, card_household_energy, card_fuel, card_fuel_change,
         card_basket, card_euro, card_growth, card_labor_costs, card_construction, card_house_prices, card_poverty, card_forecasts, card_bnb_forecast,
         card_taxes, card_eu_money, card_waste, card_emissions, card_quality, card_climate, card_producer_prices, card_births, card_online, card_health, card_education, card_tourism, card_elections]


# ---------------------------------------------------------------------------
# HTML and rendering

FIT_CHECK = """<script>
// Layout check read by social_cards.py: flags text that runs off the card or into the bars.
document.fonts.ready.then(function () {
  var bad = [], card = document.querySelector('.card'), foot = document.querySelector('.foot');
  if (card.scrollHeight > %(H)d + 1 || foot.getBoundingClientRect().bottom > %(H)d - 24) bad.push('height');
  var panel = document.querySelector('.panel').getBoundingClientRect();
  document.querySelectorAll('.panel svg text').forEach(function (t) {
    if (t.getBoundingClientRect().right > panel.right - 8) bad.push('right:' + t.textContent);
  });
  document.querySelectorAll('text.barname').forEach(function (t) {
    var b = t.getBBox(); if (b.x + b.width > %(LW)d - 14) bad.push('label:' + t.textContent);
  });
  document.body.setAttribute('data-fit', bad.length ? bad.join('|') : 'ok');
});
</script>
""".replace("%(H)d", str(H)).replace("%(LW)d", str(BAR_LABEL_W))


def card_html(c: dict) -> str:
    e = html.escape
    fonts = (ASSETS / "fonts").as_uri()
    logo = (ASSETS / "logo-horizontal.svg").as_uri()
    faces = "\n".join(
        f"@font-face{{font-family:'{fam}';font-weight:{wt};src:url('{fonts}/{f}-latin-{wt}-normal.woff2') format('woff2')}}"
        for fam, f, weights in (("Merriweather", "merriweather", (400, 700, 900)),
                                ("IBM Plex Sans", "ibm-plex-sans", (400, 500, 600)))
        for wt in weights)
    keep = lambda t: re.sub(r"(\w+) (\d{1,2}), (\d{4})", "\\1\u00a0\\2,\u00a0\\3", e(t))
    unit = f'<span class="unit">{e(c["unit"])}</span>' if c.get("unit") else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<style>
{faces}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:{BG}}}
body{{color:{INK};font-family:'IBM Plex Sans',sans-serif;-webkit-font-smoothing:antialiased}}
.card{{width:{W}px;height:{H}px;padding:76px 80px 64px;display:flex;flex-direction:column}}
.top{{display:flex;justify-content:space-between;align-items:center}}
.top img{{height:54px;width:auto;display:block}}
.kicker{{font-weight:500;font-size:24px;letter-spacing:.14em;text-transform:uppercase;color:{INK2}}}
h1{{font-family:'Merriweather',serif;font-weight:700;font-size:54px;line-height:1.22;margin-top:64px;letter-spacing:-.005em}}
.figure{{margin-top:34px;font-weight:600;font-size:184px;line-height:.95;color:{ACCENT};
  font-variant-numeric:tabular-nums;letter-spacing:-.02em}}
.unit{{font-size:64px;letter-spacing:0;margin-left:18px;font-weight:500}}
.label{{margin-top:18px;font-size:29px;line-height:1.35;color:{INK2};font-weight:500;max-width:880px}}
.sentence{{font-family:'Merriweather',serif;font-size:31px;line-height:1.55;margin-top:30px;max-width:900px}}
.panel{{margin-top:auto;background:{FIELD};padding:34px 40px 30px}}
.panel .cap{{font-size:22px;color:{INK2};margin-bottom:20px;font-weight:500}}
.panel svg{{display:block;overflow:visible}}
.tick{{font-size:22px;fill:{INK2};font-family:'IBM Plex Sans';font-variant-numeric:tabular-nums}}
.endname{{font-size:23px;fill:{INK};font-weight:500}}
.endval{{font-size:28px;font-weight:600;font-variant-numeric:tabular-nums}}
.barname,.barval{{font-size:27px;fill:{INK};font-variant-numeric:tabular-nums}}
.foot{{display:flex;justify-content:space-between;gap:40px;margin-top:30px;font-size:21px;line-height:1.4;color:{INK2}}}
.foot .src{{max-width:640px}}
.foot .url{{font-weight:600;color:{INK};white-space:nowrap}}
</style></head>
<body><div class="card">
  <div class="top"><img src="{logo}" alt="Bulgaria in Numbers"><span class="kicker">{e(c['kicker'])}</span></div>
  <h1>{e(c['question'])}</h1>
  <div class="figure">{e(c['figure'])}{unit}</div>
  <p class="label">{keep(c['label'])}</p>
  <p class="sentence">{keep(c['sentence'])}</p>
  <div class="panel"><p class="cap">{e(c['caption'])}</p>{c['visual']}</div>
  <div class="foot"><span class="src">Source: {e(c['source'])}</span><span class="url">{SITE}{c['path'].rstrip('/')}</span></div>
</div>
{FIT_CHECK}</body></html>
"""


def find_chrome() -> str:
    for cand in (os.environ.get("CHROME_BIN"), "google-chrome", "google-chrome-stable", "chromium",
                 "chromium-browser", "/opt/pw-browsers/chromium/chrome-linux64/chrome"):
        if cand and (shutil.which(cand) or Path(cand).exists()):
            return shutil.which(cand) or cand
    raise SystemExit("No Chrome or Chromium found. Set CHROME_BIN to its path.")


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{path} is not a PNG")
    return struct.unpack(">II", head[16:24])


def render(chrome: str, src: Path, out: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--allow-file-access-from-files", f"--user-data-dir={profile}",
               "--force-device-scale-factor=1", f"--window-size={W},{H}",
               "--virtual-time-budget=4000", "--default-background-color=FAFAF7FF",
               f"--screenshot={out}", src.as_uri()]
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    if png_size(out) != (W, H):
        raise RuntimeError(f"{out.name} came out {png_size(out)}, expected {(W, H)}")


def check_fit(chrome: str, src: Path) -> str:
    """Load the card again and read the layout check its script writes into the page."""
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--allow-file-access-from-files", f"--user-data-dir={profile}",
               "--force-device-scale-factor=1", f"--window-size={W},{H}",
               "--virtual-time-budget=4000", "--dump-dom", src.as_uri()]
        dom = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120).stdout
    m = re.search(r'data-fit="([^"]*)"', dom)
    return html.unescape(m.group(1)) if m else "no layout check result"


def post_text(c: dict) -> str:
    body = " ".join(p for p in c["post"] if p)
    return (f"{body}\n\nSource: {c['source']}.\n"
            f"Figures, chart and method: https://{SITE}{c['path']}\n")


def alt_text(c: dict) -> str:
    unit = f" {c['unit']}" if c.get("unit") else ""
    return f"{c['question']} {c['figure']}{unit}, {c['label']}."


def manifest_entry(c: dict) -> dict:
    """What scripts/social_post.py needs to post a card: the same words as the caption file."""
    return {"slug": c["slug"], "path": c["path"], "label": c["label"], "alt": alt_text(c),
            "post": [p for p in c["post"] if p], "source": c["source"],
            "image": f"/social/{c['slug']}.png", "text": post_text(c),
            "figure": c["figure"] + (" " + c["unit"] if c.get("unit") else "")}


def index_html(cards: list[dict]) -> str:
    import build_site
    e = html.escape
    items = "\n".join(f"""  <figure class="social-card">
    <a href="/social/{c['slug']}.png" download><img src="/social/{c['slug']}.png" width="540" height="675" loading="lazy" alt="{e(alt_text(c))}"></a>
    <figcaption><a href="/social/{c['slug']}.png" download>Download {e(c['slug'].replace('-', ' '))} card (PNG)</a>
    &middot; <a href="/social/{c['slug']}.txt">Caption text</a></figcaption>
  </figure>""" for c in cards)
    body = f"""
<article class="indicator">
  <h1>Social cards</h1>
  <p class="lead">Each card below is rebuilt from the latest official data every day, in the
  1080 by 1350 pixel portrait size that Instagram and Facebook show in full. The caption file
  beside each card holds the matching text, source and link.</p>
  <p>Square pictures for every page and article are on the <a href="/social-images/">social images</a> page.</p>
  <style>.social-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:32px;margin:32px 0}}
  .social-card img{{width:100%;height:auto;display:block;background:#EEEEE8}}
  .social-card figcaption{{margin-top:10px;font-size:15px}}</style>
  <div class="social-grid">
{items}
  </div>
  <p>The cards are licensed under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
</article>
"""
    return build_site.page("Social cards | Bulgaria in Numbers",
                           "Daily social media cards with the latest figures for Bulgaria.",
                           "/social/", body).replace(
        '<meta name="description"', '<meta name="robots" content="noindex">\n<meta name="description"', 1)


def main(argv: list[str]) -> int:
    only = set(argv[1:])
    chrome = find_chrome()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    made, failed = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for fn in CARDS:
            try:
                c = fn()
            except Exception as exc:  # one broken card must not stop the others
                failed.append(f"{fn.__name__}: {exc!r}")
                continue
            if c is None or (only and c["slug"] not in only):
                continue
            src = Path(tmp) / f"{c['slug']}.html"
            src.write_text(card_html(c))
            fit = check_fit(chrome, src)
            if fit != "ok":
                failed.append(f"{c['slug']}: text does not fit the card ({fit})")
                continue
            try:
                render(chrome, src, OUT_DIR / f"{c['slug']}.png")
            except (subprocess.SubprocessError, RuntimeError) as exc:
                failed.append(f"{c['slug']}: {exc}")
                continue
            (OUT_DIR / f"{c['slug']}.txt").write_text(post_text(c))
            made.append(c)
            print(f"card: {c['slug']}.png  {c['figure']} {c.get('unit', '')}  ({c['label']})")
    if (SITE_DIR / "index.html").exists():
        (OUT_DIR / "index.html").write_text(index_html(made))
    if not only:  # the auto-poster reads this list; a partial run must not shrink it
        (OUT_DIR / "cards.json").write_text(json.dumps([manifest_entry(c) for c in made],
                                                       indent=1, ensure_ascii=False))
    for f in failed:
        print(f"FAILED {f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
