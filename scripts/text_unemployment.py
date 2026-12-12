"""Plain-English sentences for the unemployment page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

from common import month_name
from text_templates import fmt_pct

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
         9: "nine", 10: "ten"}
ORDINAL = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
           9: "ninth", 10: "tenth"}


def headline_sentence(cur: dict) -> str:
    n = round(cur["value"])
    share = f"about {WORDS.get(n, str(n))} in every 100" if n >= 1 else "fewer than one in every 100"
    return (f"In {month_name(cur['period'])}, {fmt_pct(cur['value'])} of people in Bulgaria who were "
            f"working or looking for work had no job, {share}.")


def rank_phrase(pos: int, n: int, low_is: str = "lowest") -> str:
    """pos is 0-based in a list sorted from low to high."""
    high_is = "highest" if low_is == "lowest" else "lowest"
    if pos == 0:
        return f"the {low_is} of the {n} EU countries with figures for that month"
    if pos == n - 1:
        return f"the {high_is} of the {n} EU countries with figures for that month"
    if pos < n / 2:
        word = ORDINAL.get(pos + 1, f"number {pos + 1}")
        return f"the {word} {low_is} of the {n} EU countries with figures for that month"
    word = ORDINAL.get(n - pos, f"number {n - pos}")
    return f"the {word} {high_is} of the {n} EU countries with figures for that month"


def comparison_sentence(cur: dict, ea: dict | None, eu: dict | None, pos: int, n: int,
                        lowest: str) -> str:
    parts = []
    same = [(name, r) for name, r in (("euro area", ea), ("EU", eu)) if r and r["period"] == cur["period"]]
    if same:
        txt = " and ".join(f"{fmt_pct(r['value'])} in the {name}" for name, r in same)
        parts.append(f"The rate was {txt} in the same month.")
    if n:
        s = f"Bulgaria's rate was {rank_phrase(pos, n)}"
        s += "." if pos == 0 else f". The lowest was in {lowest}."
        parts.append(s)
    return " ".join(parts)


def youth_sentence(bg_y: dict | None, eu_y: dict | None, bg_total: dict) -> str:
    if not bg_y:
        return ""
    lead = ("The rate is higher for young people. "
            if bg_y["period"] == bg_total["period"] and bg_y["value"] > bg_total["value"] else "")
    s = (f"{lead}Among people under 25 who were working or looking for work, "
         f"{fmt_pct(bg_y['value'])} had no job in {month_name(bg_y['period'])}")
    if eu_y and eu_y["period"] == bg_y["period"]:
        s += f", against {fmt_pct(eu_y['value'])} across the EU"
    return s + "."
