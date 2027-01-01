"""Building blocks shared by the health, education and tourism pages, which read one long
Eurostat CSV each (scripts/eurostat_topic.py). No figures are typed here."""
from __future__ import annotations

import html
import json

import embed
import ranks
import viz
from chart import line_chart
from eurostat import COUNTRY, EU_MEMBERS
from eurostat_topic import by_series, load

BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
EU = "EU27_2020"


def read(data_dir) -> tuple[dict, dict]:
    rows = load(data_dir / (data_dir.name + ".csv"))
    meta = json.loads((data_dir / "meta.json").read_text())
    return by_series(rows), meta


def at(series: list[dict], period: str) -> dict | None:
    return next((r for r in series if r["period"] == period), None)


def place(by: dict, key: str, period: str) -> str:
    """Bulgaria's place among EU countries, from whichever end is closer."""
    hi, lo = (ranked(by, key, period, high_first=h) for h in (True, False))
    pos = next((i for i, (g, _v) in enumerate(hi) if g == "BG"), None)
    if pos is None or len(hi) < 5:
        return ""
    ph = ranks.phrase(hi, "highest") if pos < len(hi) / 2 else ranks.phrase(lo, "lowest")
    # Far from both ends, a plain position reads better than "number 12 from the highest end".
    above = sum(1 for _g, v in hi if v > hi[pos][1])
    return f"number {above + 1} among the {len(hi)} EU countries with data, counted from the highest" if ph.startswith("number") else ph


def est(r: dict | None) -> str:
    """Eurostat marks some values as estimates (e) or provisional (p)."""
    if not r:
        return ""
    s = r.get("status", "")
    return " (estimate)" if "e" in s else " (provisional)" if "p" in s else ""


def ranked(by: dict, key: str, period: str, high_first: bool = False) -> list[tuple[str, float]]:
    vals = {g: r["value"] for g in EU_MEMBERS for r in by.get((key, g), []) if r["period"] == period}
    return ranks.order(vals, high_first=high_first)


def rank_phrase(by: dict, key: str, period: str, word: str) -> str:
    """'the second lowest of the 27 EU countries, after Romania' ('lowest' or 'highest')."""
    r = ranked(by, key, period, high_first=(word == "highest"))
    ph = ranks.phrase(r, word)
    return "" if ph.startswith("number") else ph   # only near the top or bottom is worth a sentence


def ranking_block(by: dict, key: str, period: str, heading: str, intro: str, fmt, note: str,
                  high_first: bool = True, *, slug: str, path: str, title: str, source: str,
                  when: str = "", both_ways: bool = False) -> str:
    """when: the period in words, for periods that do not read well as stored ('2026-Q3').
    both_ways: draw falls to the left of a zero line, for figures where many countries are below zero."""
    r = ranked(by, key, period, high_first)
    if len(r) < 5:
        return ""
    return f"""
  <section class="block">
    <h2>{html.escape(heading)}</h2>
    <p>{html.escape(intro)}</p>
    {embed.visual(slug, path, title, viz.diverging([(COUNTRY[g], v) for g, v in r], fmt, bold="Bulgaria") if both_ways else f"""<ol class="ranking">
{ranks.bars(r, fmt)}
    </ol>""", legend=note, source=source, source_url=BROWSER.format(source.split("dataset ")[1].split(",")[0]))}
    <p class="note">{html.escape(note)}{ranks.missing(r, when or period)}</p>
  </section>"""


def bg_eu_chart(by: dict, key: str, title: str, fmt, tick_fmt=None, floor_zero: bool = False,
                every: int = 5, since: str = "", hover_label=str) -> str:
    """Yearly, half-yearly, quarterly or monthly data; the axis shows a year at its first period."""
    bg = [r for r in by[(key, "BG")] if r["period"] >= since]
    eu = [r for r in by.get((key, EU), []) if r["period"] >= bg[0]["period"]]
    series = [{"name": "Bulgaria", "key": "bg", "points": bg}]
    if eu:
        series.append({"name": "EU", "key": "ea", "points": eu})
    tick_fmt = tick_fmt or (lambda v: f"{v:g}")

    def years(step):
        return lambda p: p[:4] if p[4:] in ("", "-Q1", "-S1", "-01") and int(p[:4]) % step == 0 else ""
    opts = dict(tick_fmt=tick_fmt, value_fmt=fmt, hover_label=hover_label, floor_zero=floor_zero,
                x_label=years(every),
                gap=("bg", "ea") if eu else None)
    return (line_chart(series, title, 720, 340, "wide", **opts)
            + line_chart(series, title, 360, 280, "narrow",
                         **{**opts, "x_label": years(every * 2)}))


def legend(eu: bool = True, hint: str = "") -> str:
    out = '<span class="key s-bg"></span>Bulgaria '
    if eu:
        out += '<span class="key s-ea"></span>EU ' + viz.GAP_KEYS
    if hint:
        out += f'<span class="hint">{html.escape(hint)}</span>'
    return out


def source_rows(meta: dict, fmt_date, names: dict) -> str:
    """<dt>/<dd> pairs for the source box, one per stored series (names: key -> label)."""
    e = html.escape
    out = []
    for key, name in names.items():
        m = meta["series"].get(key)
        if not m:
            continue
        out.append(f'<dt>{e(name)}</dt><dd><a href="{BROWSER.format(m["dataset"])}">'
                   f'{e(m.get("dataset_label") or m["dataset"])}</a>, code {e(m["dataset"])}: {e(m["series"])}. '
                   f'Updated by Eurostat {fmt_date(m.get("eurostat_updated", ""))}. '
                   f'<a href="{e(m["query_url"])}">API query</a></dd>')
    return "\n      ".join(out)


def reuse(owner: str = "eurostat") -> str:
    data = ("&copy; European Union, published by Eurostat and reused under its "
            '<a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.')
    if owner == "cik":
        data = ("published by Bulgaria's Central Election Commission at "
                '<a href="https://results.cik.bg/">results.cik.bg</a>.')
    return f"""
  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is {data}</p>
  </section>"""


def country(g: str) -> str:
    return "the EU" if g == EU else COUNTRY.get(g, g)


def compare(bg: float, eu: float, unit: str, digits: int = 1, more: str = "higher", less: str = "lower") -> str:
    """'2.4 percentage points higher than' / 'the same as'."""
    d = round(bg - eu, digits)
    if d == 0:
        return "the same as"
    return f"{abs(d):.{digits}f} {unit} {more if d > 0 else less} than"
