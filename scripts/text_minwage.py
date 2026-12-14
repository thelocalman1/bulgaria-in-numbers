"""Plain-English sentences for the minimum wage page. No figures are typed here;
every number comes from the decree file or the Eurostat data passed in."""
from __future__ import annotations

from datetime import date

from common import MONTHS

HALF = {"S1": ("January", "June"), "S2": ("July", "December")}
HALF_SHORT = {"S1": "Jan to Jun", "S2": "Jul to Dec"}


def eur(v: float, cents: bool | None = None) -> str:
    """€620.20 keeps its cents; €660 and Eurostat's whole euros do not."""
    if cents is None:
        cents = abs(v - round(v)) > 0.004
    return f"€{v:,.2f}" if cents else f"€{v:,.0f}"


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def half_name(period: str) -> str:
    """'2026-S2' -> 'July to December 2026'."""
    a, b = HALF[period[-2:]]
    return f"{a} to {b} {period[:4]}"


def half_short(period: str) -> str:
    return f"{HALF_SHORT[period[-2:]]} {period[:4]}"


def headline_sentence(cur: dict, today: date) -> str:
    since = long_date(cur["effective_from"])
    return (f"Since {since}, no one in Bulgaria working full time under an employment contract may "
            f"be paid less than {eur(cur['monthly_eur'])} a month before tax, or "
            f"{eur(cur['hourly_eur'])} an hour.")


def next_sentence(cur: dict, nxt: dict | None) -> str:
    if not nxt:
        return ""
    change = 100 * (nxt["monthly_eur"] / cur["monthly_eur"] - 1)
    return (f"The government has already set the next rate. From {long_date(nxt['effective_from'])} "
            f"the minimum rises to {eur(nxt['monthly_eur'])} a month and {eur(nxt['hourly_eur'], True)} "
            f"an hour, an increase of {change:.1f}%.")


def average_sentence(cur: dict, wage: dict | None, quarter_months) -> str:
    """wage: latest NSI quarterly average {period, value}; only used for the same year."""
    if not wage or wage["period"][:4] != cur["effective_from"][:4]:
        return ""
    share = 100 * cur["monthly_eur"] / wage["value"]
    return (f"That is about {share:.0f}% of the average gross wage, which the National Statistical "
            f"Institute put at {eur(wage['value'], False)} a month for {quarter_months(wage['period'])}.")


def eu_sentence(period: str, ranked_eur: list[dict], ranked_pps: list[dict], names: dict) -> str:
    """Both lists sorted from highest to lowest."""
    n = len(ranked_eur)
    pos = next(i for i, r in enumerate(ranked_eur) if r["geo"] == "BG")
    if pos == n - 1:
        place = f"the lowest of the {n} EU countries that have a national minimum wage"
    else:
        place = f"number {pos + 1} of the {n} EU countries that have a national minimum wage"
    top = ranked_eur[0]
    s = (f"In {half_name(period)}, Bulgaria's minimum wage was {place}, according to Eurostat. "
         f"The highest was in {names[top['geo']]}, at {eur(top['value'])} a month.")
    if ranked_pps:
        pp = next((i for i, r in enumerate(ranked_pps) if r["geo"] == "BG"), None)
        if pp is not None:
            m = len(ranked_pps)
            if pp == m - 1:
                where = "still the lowest"
            else:
                lst = [names[r["geo"]] for r in ranked_pps[pp + 1:]]
                below = ", ".join(lst[:-1]) + (" and " if len(lst) > 1 else "") + lst[-1]
                where = f"number {pp + 1} of {m}, ahead of {below}"
            s += (f" Prices are lower in Bulgaria than in most of the EU. Once Eurostat adjusts for "
                  f"what money buys in each country, Bulgaria's minimum wage is {where}.")
    return s


def no_minimum_sentence(missing: list[str], names: dict) -> str:
    if not missing:
        return ""
    known = {"AT", "DK", "FI", "IT", "SE"}
    lst = [names[g] for g in missing]
    joined = ", ".join(lst[:-1]) + (" and " if len(lst) > 1 else "") + lst[-1]
    if set(missing) <= known:
        return (f"{joined} have no national minimum wage. Pay floors there are set mainly by "
                f"collective agreements between employers and unions.")
    return f"Eurostat has no figure for {joined}."
