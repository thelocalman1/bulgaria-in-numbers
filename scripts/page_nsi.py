"""Sections built from NSI's monthly inflation release (data/inflation/nsi_release.json,
written by fetch_cpi.py): the national CPI by category on /inflation/, food and the small
basket index on /shopping-basket/, fuel and heating on /fuel-prices/. Every number comes
from the stored file; sentences are templates."""
from __future__ import annotations

import html
import json
from email.utils import parsedate_to_datetime

from common import DATA_DIR, month_name
from text_templates import fmt_pct

RELEASE = DATA_DIR / "nsi_release.json"
SOURCE_SPLIT = "  <section class=\"block source\">"
e = html.escape


def load() -> dict | None:
    return json.loads(RELEASE.read_text()) if RELEASE.exists() else None


def _by_code(rel: dict, key: str) -> dict:
    return {r["code"]: r for r in rel[key]["rows"]}


def _pairs(rel: dict, codes=None, prefix=None) -> list[dict]:
    """Rows with both a monthly and an annual rate."""
    mon, ann = _by_code(rel, "cpi_monthly"), _by_code(rel, "cpi_annual")
    out = []
    for code, a in ann.items():
        if code in mon and (codes is None or code in codes) and (prefix is None or code.startswith(prefix)):
            out.append({"code": code, "name": a["name"], "month": mon[code]["value"], "year": a["value"]})
    return out


def _pp(v: float) -> str:
    v = v or 0.0  # NSI rounds tiny falls to -0.0
    return ("+" if v > 0 else "") + fmt_pct(v)


def _table(rows: list[dict], first: str) -> str:
    body = "\n".join(f'<tr><th scope="row">{e(r["name"])}</th><td>{_pp(r["month"])}</td>'
                     f'<td>{_pp(r["year"])}</td></tr>' for r in rows)
    return (f'<div class="table-wrap"><table><thead><tr><th scope="col">{first}</th>'
            f'<th scope="col">Over the month</th><th scope="col">Over the year</th></tr></thead>'
            f'<tbody>\n{body}\n</tbody></table></div>')


def _prev_month(period: str) -> str:
    y, m = map(int, period.split("-"))
    return f"{y - (m == 1)}-{12 if m == 1 else m - 1:02d}"


def _source(rel: dict, keys: list[str], fmt_date) -> str:
    files = [(k, rel["sources"][k]) for k in keys if k in rel.get("sources", {})]
    links = ", ".join(f'<a href="{e(s["file_url"])}">{e(s["file"])}</a>' for _k, s in files)
    when = ""
    mods = [s["file_last_modified"] for _k, s in files if s.get("file_last_modified")]
    if mods:
        d = max(parsedate_to_datetime(m) for m in mods).strftime("%Y-%m-%d")
        when = f", files updated {fmt_date(d)}"
    return (f'<p class="note">Source: National Statistical Institute (NSI), {links}{when}. '
            f'Figures are rounded to one decimal place, as NSI publishes them.</p>')


def _label(rel: dict) -> str:
    return month_name(rel["period"]) + (" (flash estimate)" if rel["status"] == "p" else "")


def inflation_section(fmt_date) -> str:
    rel = load()
    if not rel:
        return ""
    m, prev = rel["period"], _prev_month(rel["period"])
    total = _pairs(rel, {"TOTAL"})[0]
    divs = sorted(_pairs(rel, {f"{i:02d}" for i in range(1, 14)}), key=lambda r: -r["year"])
    move = "rose" if total["month"] > 0 else "fell" if total["month"] < 0 else "were unchanged"
    by = f" by {fmt_pct(abs(total['month']))}" if total["month"] else ""
    s = (f"By NSI's national index, prices {move}{by} from {month_name(prev)} to {month_name(m)}. "
         f"{divs[0]['name']} had the largest rise over the year, at {fmt_pct(divs[0]['year'])}, "
         f"and {divs[-1]['name'].lower()} the {'smallest rise' if divs[-1]['year'] >= 0 else 'largest fall'}, "
         f"at {fmt_pct(divs[-1]['year'])}.")
    c = rel["cumulative"]
    y, mm = m.split("-")
    if c.get("5y") is not None and c.get("3y") is not None:
        s += (f" Prices were {fmt_pct(c['5y'])} higher than five years earlier, in "
              f"{month_name(f'{int(y) - 5}-{mm}')}, and {fmt_pct(c['3y'])} higher than three years earlier.")
    return f"""
  <section class="block">
    <h2>Where prices moved most in {month_name(m)}, by category</h2>
    <p>{e(s)}</p>
    {_table(divs, "Category (national CPI)")}
    {_source(rel, ["cpi_monthly"], fmt_date).replace("Source: National Statistical Institute (NSI), ", "Source: National Statistical Institute (NSI), CPI_1.4_EN.xlsx and ")}
  </section>
"""


def hicp_final_note(eurostat_cur: dict) -> str:
    """When Eurostat still shows a flash, NSI's own HICP for that month may already be final."""
    rel = load()
    if not rel or eurostat_cur["status"] != "e" or rel["hicp_annual"]["period"] != eurostat_cur["period"]:
        return ""
    v = rel["hicp_annual"]["rows"][0]["value"]
    return (f'<p class="badge">NSI has since published its final figure for '
            f'{month_name(eurostat_cur["period"])}: {fmt_pct(v)}.</p>')


FUEL_CODES = ["07.2.2.2", "07.2.2.1", "07.2.2.3", "04.5.2.1", "04.5.1.0", "04.5.4.2", "04.5.4.1"]


def fuel_section(fmt_date) -> str:
    rel = load()
    if not rel:
        return ""
    rows = {r["code"]: r for r in _pairs(rel, set(FUEL_CODES))}
    rows = [rows[c] for c in FUEL_CODES if c in rows]
    if not rows:
        return ""
    return f"""
  <section class="block">
    <h2>Fuel and home energy in the consumer price index, {_label(rel)}</h2>
    <p>The Oil Bulletin above records pump prices once a week. NSI's consumer price index also
    tracks what households pay for fuel and home energy each month, including gas from the
    network, electricity and firewood.</p>
    {_table(rows, "Item")}
    {_source(rel, ["cpi_monthly"], fmt_date)}
  </section>
"""


def basket_section(fmt_date) -> str:
    rel = load()
    if not rel:
        return ""
    food = _pairs(rel, {"01"})
    groups = [r for r in _pairs(rel, prefix="01.1.") if r["code"].count(".") == 3]
    if not food or len(groups) < 6:
        return ""
    groups.sort(key=lambda r: -r["month"])
    pick = groups[:4] + groups[-4:]
    pisb_m, pisb_y = _by_code(rel, "pisb_monthly").get("TOTAL"), _by_code(rel, "pisb_annual").get("TOTAL")
    f = food[0]
    s = (f"NSI's index for food and non-alcoholic beverages changed by {_pp(f['month'])} in "
         f"{month_name(rel['period'])} and by {_pp(f['year'])} over the year.")
    if pisb_m and pisb_y:
        s += (f" Its small basket index, which follows the essential goods and services bought by "
              f"the households with the lowest incomes, changed by {_pp(pisb_m['value'])} over the "
              f"month and {_pp(pisb_y['value'])} over the year.")
    return f"""
  <section class="block">
    <h2>Official food price indexes for {_label(rel)}</h2>
    <p>{e(s)}</p>
    <p>The table shows the food groups with the largest rises and falls over the month. NSI's
    data files stop at groups such as vegetables or fruit, so single items like tomatoes are
    not shown.</p>
    {_table(pick, "Food group")}
    {_source(rel, ["cpi_monthly", "pisb_monthly", "pisb_annual"], fmt_date)}
  </section>
"""
