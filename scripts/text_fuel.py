"""Plain-English sentences for the fuel prices page. No figures are typed here;
every number comes from the data passed in."""
from __future__ import annotations

from datetime import date, timedelta

from common import MONTHS

TANK_LITERS = 50  # a typical family car tank, used only to turn a per-liter price into a sum
ORDINAL = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
           9: "ninth", 10: "tenth"}
NAMES = {"petrol": "petrol", "diesel": "diesel", "lpg": "LPG"}


def eur(v: float) -> str:
    return f"€{v:.2f}"


def day(iso: str) -> str:
    """'2026-12-07' -> 'December 7, 2026'."""
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def day_short(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1][:3]} {d.day}, {d.year}"


def pct(v: float) -> str:
    return f"{abs(v) * 100:.1f}%"


def headline_sentence(petrol: dict, diesel: dict | None) -> str:
    s = (f"In the week of {day(petrol['period'])}, a liter of Euro-super 95 petrol cost "
         f"{eur(petrol['value'])} on average at Bulgarian filling stations")
    if diesel and diesel["period"] == petrol["period"]:
        s += f", and a liter of diesel cost {eur(diesel['value'])}"
    return s + "."


def tank_sentence(petrol: dict) -> str:
    return (f"At that price, filling a {TANK_LITERS}-liter tank with petrol costs about "
            f"€{petrol['value'] * TANK_LITERS:.0f}.")


def year_ago(s: list[dict]) -> dict | None:
    """The bulletin closest to 52 weeks before the latest one, within four days."""
    target = date.fromisoformat(s[-1]["period"]) - timedelta(days=364)
    best = min(s, key=lambda r: abs((date.fromisoformat(r["period"]) - target).days))
    return best if abs((date.fromisoformat(best["period"]) - target).days) <= 4 else None


# A single week that sits well above or below both of its neighbors is most likely a
# reporting blip in the bulletin, not a real move at the pump. Such weeks are kept and shown
# as published, but marked, and the text compares with the week before instead.
SPIKE = {"petrol": 0.05, "diesel": 0.05, "lpg": 0.10}


def odd_weeks(s: list[dict], product: str) -> set[str]:
    """Periods whose value differs from both the week before and the week after by more than
    the SPIKE share, in the same direction."""
    lim = SPIKE.get(product, 0.05)
    out = set()
    for a, b, c in zip(s, s[1:], s[2:]):
        up = b["value"] / a["value"] - 1 > lim and b["value"] / c["value"] - 1 > lim
        down = a["value"] / b["value"] - 1 > lim and c["value"] / b["value"] - 1 > lim
        if up or down:
            out.add(b["period"])
    return out


def change_sentence(s: list[dict], product: str) -> str:
    """Change from the previous bulletin and from a year earlier, with a 'highest since' note.
    If the previous bulletin looks like a one-week blip, compare with the one before it."""
    if len(s) < 2:
        return ""
    cur, prev = s[-1], s[-2]
    name = NAMES[product]
    odd = None
    if len(s) >= 3 and prev["period"] in odd_weeks(s, product):
        odd, prev = prev, s[-3]
    d = cur["value"] / prev["value"] - 1
    when = (f"the bulletin of {day(prev['period'])}, two weeks earlier" if odd
            else f"the previous bulletin, dated {day(prev['period'])}")
    if abs(cur["value"] - prev["value"]) < 0.005:
        out = f"The {name} price was about the same as in {when}."
    else:
        word = "up" if d > 0 else "down"
        out = f"The {name} price was {word} {pct(d)} from {eur(prev['value'])} in {when}."
    if odd:
        out += (f" The Commission's figure for the week in between, {eur(odd['value'])} on "
                f"{day(odd['period'])}, is out of line with the weeks either side, so we do not "
                f"compare with it.")
    ya = year_ago(s)
    if ya:
        dy = cur["value"] / ya["value"] - 1
        if abs(cur["value"] - ya["value"]) < 0.005:
            out += f" It was about the same as a year earlier, in the week of {day(ya['period'])}."
        else:
            out += (f" A year earlier, in the week of {day(ya['period'])}, it was {eur(ya['value'])}, "
                    f"so {name} costs {pct(dy)} {'more' if dy > 0 else 'less'} now.")
    # "Highest since" / "lowest since", only when the run goes back at least six months.
    if abs(cur["value"] - prev["value"]) >= 0.005:
        rising = cur["value"] > prev["value"]
        for r in reversed(s[:-1]):
            if (rising and r["value"] >= cur["value"]) or (not rising and r["value"] <= cur["value"]):
                weeks = (date.fromisoformat(cur["period"]) - date.fromisoformat(r["period"])).days // 7
                if weeks >= 26:
                    out += (f" That is the {'highest' if rising else 'lowest'} {name} price since "
                            f"the week of {day(r['period'])}.")
                break
    return out


def rank_phrase(pos: int, n: int) -> str:
    """pos is 0-based in a list sorted from cheapest to dearest."""
    if pos == 0:
        return f"the cheapest of the {n} EU countries that reported a price that week"
    if pos == n - 1:
        return f"the most expensive of the {n} EU countries that reported a price that week"
    if pos < n / 2:
        return f"the {ORDINAL.get(pos + 1, f'number {pos + 1}')} cheapest of {n} EU countries"
    return f"the {ORDINAL.get(n - pos, f'number {n - pos}')} most expensive of {n} EU countries"


def eu_sentence(bg: dict, eu: dict | None, pos: int, n: int, product: str) -> str:
    name = NAMES[product]
    if not eu:
        return ""
    d = bg["value"] / eu["value"] - 1
    rel = "below" if d < 0 else "above"
    s = (f"Bulgarian {name} was {pct(d)} {rel} the EU average of {eu_amount(eu)}"
         if abs(d) >= 0.0005 else f"Bulgarian {name} cost the same as the EU average of {eu_amount(eu)}")
    if n:
        s += f", {rank_phrase(pos, n)}"
    return s + "."


def eu_amount(r: dict) -> str:
    return f"{eur(r['value'])} a liter"


def neighbors_sentence(bg: dict, others: list[tuple[str, dict | None]], product: str) -> str:
    have = [(name, r) for name, r in others if r and r["period"] == bg["period"]]
    if not have:
        return ""
    parts = [f"{eur(r['value'])} in {name}" for name, r in have]
    return f"In neighboring EU countries, {NAMES[product]} cost " + " and ".join(parts) + "."


def tax_sentence(bg: dict, eu: dict | None) -> str:
    """bg and eu are snapshot rows with value and value_before_tax (petrol)."""
    try:
        b_pre, e_pre = float(bg["value_before_tax"]), float(eu["value_before_tax"]) if eu else None
    except (TypeError, ValueError):
        return ""
    share_bg = 1 - b_pre / bg["value"]
    s = (f"Taxes and duties, including VAT and excise, made up {pct(share_bg)} of the petrol "
         f"price in Bulgaria")
    if e_pre is not None:
        s += f", against {pct(1 - e_pre / eu['value'])} for the EU average"
    s += (f". Before taxes, a liter of petrol cost {eur(b_pre)} in Bulgaria"
          + (f", against an average of {eur(e_pre)} across the EU." if e_pre is not None else "."))
    return s
