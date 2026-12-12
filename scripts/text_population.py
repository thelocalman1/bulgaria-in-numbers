"""Plain-English sentences for the population page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

ORDINAL = {2: "second", 3: "third", 4: "fourth"}
WORDS = {5: "five", 10: "ten", 20: "twenty"}


def num(v: float) -> str:
    return f"{v:,.0f}".replace("-", "−")


def pct(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}%".replace("-", "−")


def millions(v: float) -> str:
    return f"{v / 1e6:.2f} million"


def headline_sentence(cur: dict, prev: dict | None) -> str:
    s = (f"Bulgaria had {num(cur['value'])} residents on January 1, {cur['period']}, according to the "
         f"National Statistical Institute's figures as published by Eurostat.")
    if prev and int(prev["period"]) == int(cur["period"]) - 1:
        diff = cur["value"] - prev["value"]
        if diff == 0:
            s += " That was the same as a year earlier."
        else:
            word = "fewer" if diff < 0 else "more"
            change = "fall" if diff < 0 else "rise"
            s += (f" That was {num(abs(diff))} {word} than a year earlier, a {change} of "
                  f"{pct(abs(100 * diff / prev['value']))}.")
    return s


def peak_sentence(pop: list[dict]) -> str:
    peak = max(pop, key=lambda r: r["value"])
    cur = pop[-1]
    if peak is cur:
        return f"This is the highest figure since Eurostat's series begins in {pop[0]['period']}."
    loss = peak["value"] - cur["value"]
    return (f"The population was largest at the start of {peak['period']}, at {num(peak['value'])}. "
            f"Since then it has shrunk by {millions(loss)} people, or {pct(100 * loss / peak['value'])}.")


def balance_sentence(births: dict | None, deaths: dict | None, nat: dict | None,
                     mig: dict | None) -> str:
    if not (births and deaths and births["period"] == deaths["period"]):
        return ""
    y = births["period"]
    b, d = births["value"], deaths["value"]
    if d > b:
        s = (f"In {y}, {num(b)} babies were born and {num(d)} people died, so deaths outnumbered "
             f"births by {num(d - b)}.")
    else:
        s = (f"In {y}, {num(b)} babies were born and {num(d)} people died, so births outnumbered "
             f"deaths by {num(b - d)}.")
    if mig and mig["period"] == y and nat and nat["period"] == y:
        m = mig["value"]
        if m > 0 and nat["value"] < 0:
            s += (f" Net migration, together with statistical adjustments, added {num(m)} people, "
                  f"which made up for part of the gap.")
        elif m > 0:
            s += f" Net migration and statistical adjustments added a further {num(m)}."
        elif m < 0:
            s += f" Net migration and statistical adjustments took away a further {num(abs(m))}."
    return s


def rank_sentence(ranked: list[dict], years: int, country: dict) -> str:
    """ranked: [{geo, change}] sorted from largest fall to largest rise."""
    if not ranked:
        return ""
    pos = next((i for i, r in enumerate(ranked) if r["geo"] == "BG"), None)
    if pos is None:
        return ""
    bg = ranked[pos]
    n = len(ranked)
    word = "fell" if bg["change"] < 0 else "grew"
    s = f"Over the last {WORDS.get(years, str(years))} years Bulgaria's population {word} by {pct(abs(bg['change']))}"
    if bg["change"] >= 0:
        return s + "."
    if pos == 0:
        return s + f", the largest fall of the {n} EU countries."
    if pos <= 3:
        before = [country[r["geo"]] for r in ranked[:pos]]
        names = before[0] if len(before) == 1 else ", ".join(before[:-1]) + " and " + before[-1]
        return s + f", the {ORDINAL[pos + 1]} largest fall of the {n} EU countries after {names}."
    return s + f". The largest fall of the {n} EU countries was in {country[ranked[0]['geo']]}."
