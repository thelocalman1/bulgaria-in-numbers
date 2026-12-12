"""Plain-English sentences for the average wage page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

QUARTER_WORDS = {1: "first", 2: "second", 3: "third", 4: "fourth"}
QUARTER_MONTHS = {1: ("January", "March"), 2: ("April", "June"),
                  3: ("July", "September"), 4: ("October", "December")}
QUARTER_SHORT = {1: "Jan to Mar", 2: "Apr to Jun", 3: "Jul to Sep", 4: "Oct to Dec"}


def eur(v: float) -> str:
    return f"€{v:,.0f}"


def pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", "−")


def quarter_name(period: str) -> str:
    """'2026-Q2' -> 'second quarter of 2026'."""
    return f"{QUARTER_WORDS[int(period[-1])]} quarter of {period[:4]}"


def quarter_months(period: str) -> str:
    """'2026-Q2' -> 'April to June 2026'."""
    a, b = QUARTER_MONTHS[int(period[-1])]
    return f"{a} to {b} {period[:4]}"


def quarter_short(period: str) -> str:
    """'2026-Q2' -> 'Apr to Jun 2026'."""
    return f"{QUARTER_SHORT[int(period[-1])]} {period[:4]}"


def year_before(period: str) -> str:
    return f"{int(period[:4]) - 1}{period[4:]}"


def growth(cur: dict, prev: dict | None) -> float | None:
    return None if prev is None else 100 * (cur["value"] / prev["value"] - 1)


def headline_sentence(cur: dict, prev: dict | None) -> str:
    s = (f"Employees in Bulgaria earned an average of {eur(cur['value'])} a month before tax "
         f"in the {quarter_name(cur['period'])}, the three months from "
         f"{quarter_months(cur['period']).rsplit(' ', 1)[0]}.")
    g = growth(cur, prev)
    if g is None:
        return s
    word = "more" if g >= 0 else "less"
    return (s + f" That is {pct(abs(g))} {word} than in the same months of {prev['period'][:4]}, "
            f"when the average was {eur(prev['value'])}.")


def inflation_sentence(cur: dict, prev: dict | None, hicp_avg: float | None) -> str:
    """Compare pay growth with the average annual inflation rate over the quarter's months."""
    g = growth(cur, prev)
    if g is None or hicp_avg is None:
        return ""
    s = (f"Consumer prices over those three months were on average {pct(hicp_avg)} higher than "
         f"a year earlier, ")
    if abs(g - hicp_avg) < 0.5:
        return s + "so pay and prices grew at about the same pace."
    if g > hicp_avg:
        return s + "so the average pay rise more than made up for higher prices."
    return s + "so the average pay rise did not keep up with higher prices."


def spread_sentence() -> str:
    return ("An average is pulled up by a small number of very high salaries, so many "
            "employees earn less than this figure. Pay also differs widely between "
            "regions and between industries.")


def eu_sentence(year: str, ranked: list[dict], names: dict) -> str:
    """ranked: EU rows for one year, highest first."""
    pos = next(i for i, r in enumerate(ranked) if r["geo"] == "BG")
    n = len(ranked)
    bg = ranked[pos]
    if pos == n - 1:
        place = f"the lowest of the {n} EU countries with data for that year"
    else:
        place = f"number {pos + 1} of the {n} EU countries with data for that year"
    top = ranked[0]
    s = (f"Measured as pay for a full-time job, Bulgaria's average salary was {eur(bg['value'])} "
         f"a year in {year}, {place}. The highest was in {names[top['geo']]}, at "
         f"{eur(top['value'])}.")
    near = [r for r in ranked if r["geo"] in ("RO", "EL", "HR")]
    if near:
        parts = [f"{names[r['geo']]} {eur(r['value'])}" for r in near]
        s += " Among nearby countries the figures were " + ", ".join(parts[:-1]) + \
             (" and " if len(parts) > 1 else "") + parts[-1] + "."
    return s
