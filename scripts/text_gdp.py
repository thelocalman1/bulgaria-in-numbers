"""Plain-English sentences for the GDP per person page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

ORDINAL = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}
ACCESSION = "2007"  # the year Bulgaria joined the EU, used to pick a comparison year


def eur(v: float) -> str:
    return f"€{v:,.0f}"


def idx(v: float) -> str:
    return f"{v:.0f}%"


def prov(r: dict) -> str:
    return " (provisional)" if "p" in r["status"] else ""


def headline_sentence(cur: dict) -> str:
    return (f"In {cur['period']}, Bulgaria's economic output per person, adjusted for differences "
            f"in prices, was {idx(cur['value'])} of the EU average.")


def history_sentence(series: list[dict]) -> str:
    by = {r["period"]: r for r in series}
    cur = series[-1]
    ten = by.get(str(int(cur["period"]) - 10))
    acc = by.get(ACCESSION)
    parts = []
    if ten:
        parts.append(f"{idx(ten['value'])} ten years earlier, in {ten['period']}")
    if acc and acc is not ten:
        parts.append(f"{idx(acc['value'])} in {ACCESSION}, the year Bulgaria joined the EU")
    if not parts:
        return ""
    return "The figure was " + ", and ".join(parts) + "."


def names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def rank_sentence(ranked: list[dict], country: dict) -> str:
    """ranked: EU countries sorted from the lowest index to the highest."""
    bg = next((r for r in ranked if r["geo"] == "BG"), None)
    if not bg:
        return ""
    n = len(ranked)
    lower = [r for r in ranked if r["value"] < bg["value"]]
    tied = [country[r["geo"]] for r in ranked if r["value"] == bg["value"] and r["geo"] != "BG"]
    if not lower:
        s = (f"That was the lowest of the {n} EU countries, shared with {names(tied)}." if tied
             else f"That was the lowest of the {n} EU countries.")
        return s
    pos = len(lower) + 1
    word = ORDINAL.get(pos, f"number {pos}")
    s = f"That was the {word} lowest of the {n} EU countries"
    if tied:
        s += f", level with {names(tied)}"
    if len(lower) <= 3:
        return s + f". Only {names([country[r['geo']] for r in lower])} had lower figures."
    return s + "."


def aic_sentence(aic: dict | None, gdp: dict) -> str:
    if not aic:
        return ""
    s = (f"Actual individual consumption per person, which measures the goods and services people "
         f"use, including health care and education paid for by the state, was {idx(aic['value'])} "
         f"of the EU average in {aic['period']}")
    if aic["period"] == gdp["period"] and aic["value"] > gdp["value"]:
        s += ", closer to the average than GDP"
    return s + "."


def money_sentence(bg_eur: dict | None, eu_eur: dict | None, bg_pps: dict | None,
                   eu_pps: dict | None) -> str:
    if not (bg_eur and eu_eur and bg_eur["period"] == eu_eur["period"]):
        return ""
    y = bg_eur["period"]
    share_eur = 100 * bg_eur["value"] / eu_eur["value"]
    s = (f"Converted at market exchange rates without any price adjustment, GDP per person was "
         f"{eur(bg_eur['value'])} in {y}, against {eur(eu_eur['value'])} in the EU as a whole, "
         f"or {idx(share_eur)} of the EU figure.")
    if bg_pps and eu_pps and bg_pps["period"] == y == eu_pps["period"]:
        share_pps = 100 * bg_pps["value"] / eu_pps["value"]
        if share_pps > share_eur:
            s += (" The gap looks smaller once prices are taken into account because the same "
                  "money buys more in Bulgaria than in the average EU country.")
    return s
