"""Shared helpers for EU country rankings on topic pages."""
from __future__ import annotations

from eurostat import COUNTRY, EU_MEMBERS

ORDINAL = {1: "", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh",
           8: "eighth", 9: "ninth", 10: "tenth"}


def order(values: dict[str, float], high_first: bool = False) -> list[tuple[str, float]]:
    """EU countries with a value, lowest first (or highest first)."""
    rows = [(g, values[g]) for g in EU_MEMBERS if g in values]
    return sorted(rows, key=lambda r: (-r[1] if high_first else r[1], r[0] != "BG", COUNTRY[r[0]]))


def phrase(ranked: list[tuple[str, float]], word: str) -> str:
    """'the second lowest of the 26 EU countries with data, after Romania'.
    ranked must already be ordered so that the first entry is the most 'word' (lowest/highest)."""
    pos = next((i for i, (g, _v) in enumerate(ranked) if g == "BG"), None)
    if pos is None:
        return ""
    n = len(ranked)
    tail = "the 27 EU countries" if n == 27 else f"the {n} EU countries with data"
    bg_v = ranked[pos][1]
    ahead = [COUNTRY[g] for g, v in ranked[:pos] if v != bg_v]
    tied = [COUNTRY[g] for g, v in ranked if v == bg_v and g != "BG"]
    place = len(ahead) + 1
    if place == 1:
        s = f"the {word} of {tail}"
    elif place in ORDINAL:
        s = f"the {ORDINAL[place]} {word} of {tail}"
    else:
        s = f"number {place} from the {word} end among {tail}"
    if len(ahead) == 1:
        s += f", after {ahead[0]}"
    elif 2 <= len(ahead) <= 3:
        s += ", after " + ", ".join(ahead[:-1]) + " and " + ahead[-1]
    if tied:
        s += (", level with " + (", ".join(tied[:-1]) + " and " + tied[-1] if len(tied) > 1 else tied[0]))
    return s


def bars(ranked: list[tuple[str, float]], fmt, base: float = 0.0) -> str:
    """Bar length is the distance from base (0, or 100 for an index with previous year = 100)."""
    top = max(abs(v - base) for _g, v in ranked) or 1
    return "\n".join(
        f'<li class="{"me" if g == "BG" else ""}"><span class="c">{COUNTRY[g]}</span>'
        f'<span class="bar"><i style="width:{100 * abs(v - base) / top:.1f}%"></i></span>'
        f'<span class="v">{fmt(v)}</span></li>' for g, v in ranked)


def missing(ranked: list[tuple[str, float]], period: str, why: str = "") -> str:
    have = {g for g, _v in ranked}
    m = [COUNTRY[g] for g in EU_MEMBERS if g not in have]
    if not m:
        return ""
    m = ["the Netherlands" if c == "Netherlands" else c for c in m]
    names = ", ".join(m[:-1]) + " and " + m[-1] if len(m) > 1 else m[0]
    return f" No figure for {period} for {names}{why}."
