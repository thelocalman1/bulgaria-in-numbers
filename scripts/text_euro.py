"""Plain-English sentences for the prices since the euro page. No figures are typed here;
every number comes from the index levels passed in, or from data/euro-prices/studies.csv."""
from __future__ import annotations

from common import month_name
from text_templates import fmt_pct

# Shorter names for the ECOICOP 2 divisions. Used only when Eurostat's own label starts with
# the word given here, so a renumbering cannot attach a name to the wrong category.
SHORT = {
    "TOTAL": ("All", "All consumer spending"),
    "CP01": ("Food", "Food and soft drinks"),
    "CP02": ("Alcoholic", "Alcohol and tobacco"),
    "CP03": ("Clothing", "Clothing and shoes"),
    "CP04": ("Housing", "Housing, water and energy"),
    "CP05": ("Furnishings", "Furniture and household goods"),
    "CP06": ("Health", "Health"),
    "CP07": ("Transport", "Transport and fuel"),
    "CP08": ("Information", "Phone, internet and computers"),
    "CP09": ("Recreation", "Recreation, sport and culture"),
    "CP10": ("Education", "Education"),
    "CP11": ("Restaurants", "Restaurants and hotels"),
    "CP12": ("Insurance", "Insurance and financial services"),
    "CP13": ("Personal", "Personal care and other"),
}


def label(code: str, eurostat_label: str) -> str:
    if code == "TOTAL":
        return SHORT["TOTAL"][1]
    want, short = SHORT.get(code, ("", ""))
    if want and eurostat_label.lower().startswith(want.lower()):
        return short
    return eurostat_label or code


def change(a: float, b: float) -> float:
    return 100 * (b / a - 1)


def months_between(a: str, b: str) -> int:
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (yb - ya) * 12 + mb - ma


def add_months(p: str, n: int) -> str:
    y, m = map(int, p.split("-"))
    t = y * 12 + m - 1 + n
    return f"{t // 12}-{t % 12 + 1:02d}"


def signed(v: float) -> str:
    """+2.3% / −0.4% / 0.0%."""
    r = round(v, 1)
    if r == 0:
        return "0.0%"
    return ("+" if r > 0 else "−") + f"{abs(r):.1f}%"


def rose_fell(v: float) -> str:
    r = round(v, 1)
    if r == 0:
        return "were unchanged"
    return f"rose {fmt_pct(r)}" if r > 0 else f"fell {fmt_pct(abs(r))}"


def headline_sentence(v: float, base: str, cur: str) -> str:
    r = round(v, 1)
    if r == 0:
        return (f"Consumer prices in Bulgaria were the same in {month_name(cur)} as in "
                f"{month_name(base)}, the last month before the country switched from the lev to the euro.")
    return (f"Consumer prices in Bulgaria were {fmt_pct(abs(r))} {'higher' if r > 0 else 'lower'} in "
            f"{month_name(cur)} than in {month_name(base)}, the last month before the country "
            f"switched from the lev to the euro.")


def cost_sentence(v: float, base: str, cur: str) -> str:
    return (f"Spending that cost €100 in {month_name(base)} cost about €{100 + v:.2f} in "
            f"{month_name(cur)}, taking the average across everything households buy.")


def euro_area_sentence(v: float | None) -> str:
    if v is None:
        return ""
    return f"Over the same months, consumer prices across the euro area {rose_fell(v)}."


def croatia_sentence(n: int, hr: float | None, ea: float | None, hr_cur: str | None) -> str:
    """Croatia's first n months with the euro (from December 2022), and the euro area then."""
    if hr is None or hr_cur is None:
        return ""
    months = "month" if n == 1 else f"{n} months"
    s = (f"Croatia, which adopted the euro in January 2023, saw prices rise {fmt_pct(hr)} over "
         f"its first {months} with the euro, to {month_name(hr_cur)}.") if round(hr, 1) > 0 else (
        f"Over Croatia's first {months} with the euro, to {month_name(hr_cur)}, its consumer prices "
        f"{rose_fell(hr)}.")
    if ea is not None:
        s += f" Euro area prices {rose_fell(ea)} over the same period."
    return s


def category_sentence(rows: list[dict], cur: str) -> str:
    """rows: [{name, bg}] with bg not None, any order."""
    rows = [r for r in rows if r["bg"] is not None]
    if len(rows) < 2:
        return ""
    rows = sorted(rows, key=lambda r: r["bg"], reverse=True)
    top, low = rows[0], rows[-1]
    s = (f"Of the main spending categories, {top['name'].lower()} saw the largest rise up to "
         f"{month_name(cur)}, at {fmt_pct(top['bg'])}.")
    if round(low["bg"], 1) < 0:
        s += f" Prices for {low['name'].lower()} fell {fmt_pct(abs(low['bg']))}."
    else:
        s += f" The smallest change was for {low['name'].lower()}, at {signed(low['bg'])}."
    return s


def caveat_sentence() -> str:
    return ("These figures show how much prices changed after the switch. They cannot tell how much "
            "of the change the switch itself caused, because other forces, such as energy costs "
            "and wage growth, move prices at the same time.")


def study_sentence(study: dict | None) -> str:
    if not study:
        return ""
    month = month_name(study["month"])
    return (f"A study published on the {study['publisher']} in {month_name(study['published'][:7])} "
            f"gave a preliminary estimate that the changeover itself added between {study['low_pp']} and "
            f"{study['high_pp']} percentage points to Bulgarian inflation in {month}.")
