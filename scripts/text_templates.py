"""Plain-English sentences generated from the data. No figures are typed here;
every number comes from the rows passed in."""
from __future__ import annotations

from common import month_name


def fmt_pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", "−")


def higher_lower(v: float) -> str:
    return "higher" if v >= 0 else "lower"


def headline_sentence(cur: dict, year_ago: str) -> str:
    v = cur["value"]
    if v == 0:
        return (f"Consumer prices in Bulgaria were unchanged in {month_name(cur['period'])} "
                f"compared with {month_name(year_ago)}.")
    return (f"Consumer prices in Bulgaria were {fmt_pct(abs(v))} {higher_lower(v)} in "
            f"{month_name(cur['period'])} than in {month_name(year_ago)}.")


def basket_sentence(cur: dict, year_ago: str) -> str:
    cost = 100 * (1 + cur["value"] / 100)
    return (f"A shopping trip that cost €100 in {month_name(year_ago)} cost about "
            f"€{cost:.2f} in {month_name(cur['period'])}, taking the average across "
            f"everything households buy, from food and fuel to rent and haircuts.")


def trend_sentence(series: list[dict]) -> str:
    """Compare with the previous month and look for the longest run back."""
    if len(series) < 2:
        return ""
    cur, prev = series[-1], series[-2]
    if abs(cur["value"] - prev["value"]) < 0.05:
        s = f"The rate was the same as in {month_name(prev['period'])}."
    else:
        direction = "up" if cur["value"] > prev["value"] else "down"
        s = f"That is {direction} from {fmt_pct(prev['value'])} in {month_name(prev['period'])}."
    if abs(cur["value"] - prev["value"]) < 0.05:
        return s
    # "Highest since" / "lowest since", only when the run spans at least a year.
    rising = cur["value"] > prev["value"]
    for i in range(len(series) - 2, -1, -1):
        past = series[i]["value"]
        if (rising and past >= cur["value"]) or (not rising and past <= cur["value"]):
            months_back = len(series) - 1 - i
            if months_back >= 12:
                word = "highest" if rising else "lowest"
                s += f" It is the {word} rate since {month_name(series[i]['period'])}."
            break
    return s


def comparison_sentence(cur: dict, ea: dict | None, eu: dict | None) -> str:
    parts = []
    if ea and ea["period"] == cur["period"]:
        rel = "above" if cur["value"] > ea["value"] else "below" if cur["value"] < ea["value"] else "level with"
        parts.append(f"Across the euro area, which Bulgaria joined in January 2026, prices rose "
                     f"{fmt_pct(ea['value'])} over the same twelve months, so Bulgaria sits {rel} "
                     f"the euro area average.")
    if eu:
        parts.append(f"The latest figure for the whole EU, for {month_name(eu['period'])}, "
                     f"was {fmt_pct(eu['value'])}.")
    return " ".join(parts)


def cpi_sentence(cpi: dict, hicp_same_month: dict | None) -> str:
    """NSI's national CPI for its latest month, set against the HICP for that month."""
    flash = " (a flash estimate)" if cpi["status"] == "p" else ""
    s = (f"By Bulgaria's own consumer price index, published by the National Statistical "
         f"Institute, prices were {fmt_pct(abs(cpi['value']))} "
         f"{higher_lower(cpi['value'])} in {month_name(cpi['period'])}{flash} than a year earlier.")
    if hicp_same_month:
        gap = round(cpi["value"] - hicp_same_month["value"], 1)
        if gap == 0:
            s += " That matches the harmonized rate for the same month."
        else:
            pts = f"{abs(gap):.1f} percentage point{'' if abs(gap) == 1 else 's'}"
            s += (f" That is {pts} {'above' if gap > 0 else 'below'} the harmonized rate "
                  f"of {fmt_pct(hicp_same_month['value'])} for the same month.")
    return s
