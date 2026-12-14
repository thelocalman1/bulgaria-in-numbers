"""Plain-English sentences for the shopping basket page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

from datetime import date

from common import MONTHS, month_name
from text_templates import fmt_pct


def eur(v: float) -> str:
    return f"€{v:,.2f}"


def day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def day_short(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1][:3]} {d.day}"


def headline_sentence(total: float, n_items: int, d: str, below: bool = True) -> str:
    return (f"Buying one of each of the {n_items} everyday foods{' below' if below else ''}, from a kilo of bread to a "
            f"liter of milk and ten eggs, came to about {eur(total)} at typical shop prices on "
            f"{day(d)}.")


def change_sentence(days: list[dict]) -> str:
    """days: stored days with a total, oldest first. Compares with a week earlier when
    possible, otherwise with the first day tracked."""
    if len(days) < 2:
        return ""
    cur = days[-1]
    want = date.fromordinal(date.fromisoformat(cur["date"]).toordinal() - 7).isoformat()
    ref = next((r for r in days if r["date"] == want), None)
    label = "a week earlier"
    if ref is None:
        ref = days[0]
        label = f"on {day(ref['date'])}, the first day we tracked"
    diff = cur["total"] - ref["total"]
    if abs(diff) < 0.005:
        return f"That is the same as {label}."
    word = "more" if diff > 0 else "less"
    return f"That is {eur(abs(diff))} {word} than {label}."


def food_inflation_sentence(bg: dict | None, ea: dict | None, eu: dict | None) -> str:
    if not bg:
        return ""
    v = bg["value"]
    if abs(v) < 0.05:
        s = (f"Over a longer span, Eurostat's figures show food and non-alcoholic drink prices in Bulgaria "
             f"were unchanged in {month_name(bg['period'])} compared with a year earlier")
    else:
        s = (f"Over a longer span, Eurostat's figures show food and non-alcoholic drink prices in Bulgaria "
             f"were {fmt_pct(abs(v))} {'higher' if v > 0 else 'lower'} in {month_name(bg['period'])} "
             f"than a year earlier")
    same = [(n, r) for n, r in (("euro area", ea), ("EU", eu)) if r and r["period"] == bg["period"]]
    if same:
        s += ", against " + " and ".join(f"{fmt_pct(r['value'])} in the {n}" for n, r in same)
    return s + "."
