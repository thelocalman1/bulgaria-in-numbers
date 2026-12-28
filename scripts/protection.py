"""People from Ukraine under temporary protection: a section of the migration page, a social card
and rows in All numbers. Data from fetch_protection.py. No figures are typed here."""
from __future__ import annotations

import html

import embed
import ranks
import topic_page as tp
from common import ROOT, month_name

DATA_DIR = ROOT / "data" / "protection"
EU = tp.EU
BROWSER = tp.BROWSER.format("migr_asytpsm")


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load() -> tuple[dict, dict]:
    return tp.read(DATA_DIR)


def num(v: float) -> str:
    return f"{v:,.0f}"


def rate(v: float) -> str:
    return f"{v:.1f}"


def latest(by: dict) -> str:
    """The newest month with a count and a rate for Bulgaria and the EU."""
    return max(set.intersection(*({r["period"] for r in by.get((k, g), [])}
                                  for k in ("people", "ukrainians", "rate") for g in ("BG", EU))))


def sentences(by: dict) -> tuple[str, list[str]]:
    p = latest(by)
    val = lambda k, g="BG", q=p: (tp.at(by[(k, g)], q) or {}).get("value")  # noqa: E731
    people, ua, r, eu = val("people"), val("ukrainians"), val("rate"), val("rate", EU)
    lead = (f"At the end of {month_name(p)}, {num(people)} people had temporary protection in Bulgaria, "
            f"the status the EU gives to people who fled the war in Ukraine.")
    rest = [f"Citizens of Ukraine were {100 * ua / people:.1f}% of them.",
            f"The total equals {rate(r)} people for every 1,000 residents, compared with {rate(eu)} in the EU{tp.est(tp.at(by[('rate', EU)], p))}."]
    place = tp.place(by, "rate", p)
    if place:
        rest.append(f"Bulgaria's rate was {place}.")
    ya = f"{int(p[:4]) - 1}{p[4:]}"
    before = val("people", q=ya)
    if before:
        d = people - before
        rest.append(f"A year earlier the number was {num(before)}" +
                    (f", so it has {'grown' if d > 0 else 'fallen'} by {num(abs(d))}." if d else ", the same as now."))
    return lead, rest


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape
    p = latest(by)
    lead, rest = sentences(by)
    pts = [r for r in by[("people", "BG")] if r["period"] <= p]
    title = f"People under temporary protection in Bulgaria, {month_name(pts[0]['period'])} to {month_name(p)}"
    chart = tp.bg_eu_chart({("people", "BG"): pts}, "people", title, num,
                           tick_fmt=lambda t: f"{t / 1000:g}k" if t else "0", every=1,
                           hover_label=month_name, floor_zero=True)
    got = fmt_date(meta["retrieved"])
    rank = tp.ranked(by, "rate", p, high_first=True)
    eu_rate = tp.at(by[("rate", EU)], p)["value"]
    return f"""
  <section class="block" id="temporary-protection">
    <h2>People from Ukraine under temporary protection</h2>
    <p>{e(lead)} {e(" ".join(rest))}</p>
    {embed.block("temporary-protection", path, title,
                 tp.legend(eu=False, hint="People with valid protection at the end of each month."), chart,
                 f"Eurostat, dataset migr_asytpsm, retrieved {got}", BROWSER)}
    <p class="note">These people are counted separately from the yearly migration figures above. A sharp drop in one
    month can mean that protection expired and was not renewed, and does not show how many people left the country.
    The chart starts in February 2024, because Eurostat marks a change in how Bulgaria counts these people in that month.</p>
    <h3>Temporary protection across the EU</h3>
    {embed.visual("temporary-protection-eu", path, f"People under temporary protection per 1,000 residents, EU countries, {month_name(p)}",
                  f'<ol class="ranking">{chr(10)}{ranks.bars(rank, rate)}{chr(10)}</ol>',
                  legend="People under temporary protection per 1,000 residents.",
                  source=f"Eurostat, dataset migr_asytpspop, retrieved {got}", source_url=tp.BROWSER.format("migr_asytpspop"))}
    <p class="note">{month_name(p)}, per 1,000 residents, from the highest rate to the lowest. EU: {rate(eu_rate)}.{ranks.missing(rank, month_name(p))}</p>
    <p class="download"><a href="/data/temporary-protection.csv" download>Download temporary protection as CSV</a></p>
  </section>"""


def source_row(fmt_date) -> str:
    _by, meta = load()
    return tp.source_rows(meta, fmt_date, {"people": "Temporary protection", "rate": "Temporary protection per 1,000 residents"})
