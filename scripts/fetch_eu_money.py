"""Fetch what each EU country received from the EU budget and paid into it, check it and store it.

Source: European Commission, workbook "EU spending and revenue - Data 2000-20xx", one sheet per
year with a column per country, EUR million. The Commission replaces the file about once a year
(in September), under a new address, so the link is read from its page on every run.

Items stored for every EU country, from 2007 on:
  budget          TOTAL EXPENDITURE (payments from the regular EU budget)
  recovery        TOTAL NGEU (NextGenerationEU, a separate table in the sheets from 2021)
  cohesion        the cohesion heading, part of "budget"
  natural         the farming, fisheries, rural areas and environment heading, part of "budget"
  administration  spending on the EU institutions, part of "budget"
  paid            TOTAL own resources; from 2021 plus "TOTAL Balances and adjustments", which the
                  older sheets already include in the country's contribution
  customs         the customs and sugar duties inside "paid" (net of what the country keeps)
  gni             gross national income, as given in the same workbook

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat import EU_MEMBERS  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "eu-money"
CSV_PATH = DATA_DIR / "eu-money.csv"
META_PATH = DATA_DIR / "meta.json"
FIELDS = ["geo", "period", "item", "value"]
SITE = "https://commission.europa.eu"
PAGE_URL = SITE + "/strategy-and-policy/eu-budget/long-term-eu-budget/2021-2027/spending-and-revenue_en"
FIRST = 2007
NGEU_FROM = 2021
MAX_REVISION = 0.10   # share of a stored Bulgarian yearly total

# Row labels, matched against whole cells to the left of the figures (the wording changes with
# each seven-year budget). The first matching row in a sheet counts: from 2021 the regular
# budget comes before the separate NextGenerationEU table, which repeats some labels.
ROWS = {
    "budget": r"TOTAL EXPENDITURE",
    "cohesion": r"Cohesion for growth and employment|Economic, social and territorial cohesion",
    "natural": r"PRESERVATION AND MANAGEMENT OF NATURAL RESOURCES|SUSTAINABLE GROWTH: NATURAL RESOURCES"
               r"|Natural Resources and Environment",
    "administration": r"ADMINISTRATION|European Public Administration",
    "own": r"TOTAL own resources",
    "gni": r"Gross National Income \(GNI\), EUR million\**",
}
ROWS_OLD = {"customs": r"Traditional own resources \(TOR\) \(\d+%\)"}
ROWS_NEW = {"recovery": r"TOTAL NGEU", "sugar": r"Sugar levies", "duties": r"Customs duties\**",
            "adjust": r"TOTAL Balances and adjustments"}
ITEMS = ["budget", "recovery", "cohesion", "natural", "administration", "paid", "customs", "gni"]
MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")


class ValidationError(Exception):
    pass


def download(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", 500)
            if i == tries - 1 or (400 <= code < 500 and code != 429):
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def find_file(page: str) -> tuple[str, str]:
    """(workbook address, its date on the page as YYYY-MM-DD or '')."""
    m = re.search(r'href="([^"]*/document/download/[^"]*spending_and_revenue[^"]*\.xlsx[^"]*)"', page)
    if not m:
        raise ValidationError("No workbook link on the Commission's spending and revenue page.")
    url = html.unescape(m[1])
    text = re.sub(r"<[^>]+>", " ", page[max(0, m.start() - 4000):m.start()])
    days = re.findall(rf"\b(\d{{1,2}} (?:{MONTHS}) \d{{4}})\b", text)
    day = datetime.strptime(days[-1], "%d %B %Y").date().isoformat() if days else ""
    return (url if url.startswith("http") else SITE + url), day


def _clean(v) -> str:
    return re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else ""


def parse_year(rows: list[list], year: int) -> dict[tuple[str, str], float]:
    """{(country, item): EUR million} for one sheet, for the countries that were members."""
    head = next((r for r in rows[:8] if "BG" in [_clean(c) for c in r]), None)
    if head is None:
        raise ValidationError(f"{year}: no row with country codes.")
    cols: dict[str, int] = {}
    for i, c in enumerate(head):
        cols.setdefault(_clean(c).rstrip("*"), i)      # footnote marks: "LU*"
    want = {**ROWS, **(ROWS_NEW if year >= NGEU_FROM else ROWS_OLD)}
    found: dict[str, list] = {}
    for r in rows:
        labels = [c for c in (_clean(c) for c in r[:min(cols["BE"], cols["BG"])]) if c]
        for item, pattern in want.items():
            if item not in found and any(re.fullmatch(pattern, c, re.I) for c in labels):
                found[item] = r
    lost = sorted(set(want) - set(found))
    if lost:
        raise ValidationError(f"{year}: rows not found: {', '.join(lost)}.")
    out = {}
    for g in EU_MEMBERS:
        if g == "HR" and year < 2013:
            continue
        if g not in cols:
            raise ValidationError(f"{year}: no column for {g}.")

        def val(item):
            row = found[item]
            v = row[cols[g]] if cols[g] < len(row) else None
            return float(v) if isinstance(v, (int, float)) else 0.0
        new = year >= NGEU_FROM
        v = {k: val(k) for k in ("budget", "cohesion", "natural", "administration", "gni")}
        v["recovery"] = val("recovery") if new else 0.0
        v["customs"] = val("sugar") + val("duties") if new else val("customs")
        v["paid"] = val("own") + (val("adjust") if new else 0.0)
        out.update({(g, k): x for k, x in v.items()})
    return out


def parse(book: dict[str, list[list]]) -> list[dict]:
    sheets = {int(n.strip()): s for n, s in book.items() if re.fullmatch(r"\s*\d{4}\s*", n)}
    rows = []
    for y in sorted(y for y in sheets if y >= FIRST):
        got = parse_year(sheets[y], y)
        rows += [{"geo": g, "period": str(y), "item": k, "value": round(got[(g, k)], 3)}
                 for g in EU_MEMBERS for k in ITEMS if (g, k) in got]
    return rows


def validate(rows: list[dict], old: list[dict]) -> None:
    v = {(r["geo"], r["period"], r["item"]): r["value"] for r in rows}
    years = sorted({r["period"] for r in rows})
    if not years or years[0] != str(FIRST) or len(years) != int(years[-1]) - FIRST + 1:
        raise ValidationError(f"Years are not complete: {years}.")
    for y in years:
        b = {k: v[("BG", y, k)] for k in ITEMS}
        if not 100 < b["budget"] < 10000 or not 0 <= b["recovery"] < 6000 or b["gni"] <= 0:
            raise ValidationError(f"Bulgaria {y}: totals out of range: {b}.")
        if b["cohesion"] + b["natural"] + b["administration"] > b["budget"] or b["customs"] > b["paid"]:
            raise ValidationError(f"Bulgaria {y}: parts are larger than the total: {b}.")
        if not 0.004 < b["paid"] / b["gni"] < 0.02:
            raise ValidationError(f"Bulgaria {y}: paid in {b['paid']} on a national income of {b['gni']}.")
        for g in EU_MEMBERS:
            if (g, y, "gni") in v and min(v[(g, y, "gni")], v[(g, y, "paid")], v[(g, y, "budget")]) <= 0:
                raise ValidationError(f"{g} {y}: a total is missing.")
    for r in old:
        if r["geo"] == "BG" and r["item"] in ("budget", "paid"):
            new, was = v.get(("BG", r["period"], r["item"])), float(r["value"])
            if new is None or abs(new - was) > MAX_REVISION * abs(was):
                raise ValidationError(f"Bulgaria {r['period']} {r['item']}: {was} became {new}.")


def load_rows() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def store(rows: list[dict], url: str, day: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    META_PATH.write_text(json.dumps({
        "institution": "European Commission", "title": "EU spending and revenue",
        "page_url": PAGE_URL, "file_url": url, "file_date": day, "unit": "EUR million",
        "retrieved": date.today().isoformat()}, indent=1) + "\n")


def main() -> int:
    try:
        url, day = find_file(download(PAGE_URL).decode("utf-8", "replace"))
        book = read_workbook(download(url))
    except ValidationError as e:
        print("VALIDATION FAILED:", e)
        return 2
    except Exception as e:  # noqa: BLE001
        print("FETCH FAILED:", e)
        return 1
    old = load_rows()
    try:
        rows = parse(book)
        validate(rows, old)
    except ValidationError as e:
        print("VALIDATION FAILED:", e)
        return 2
    if rows == old and json.loads(META_PATH.read_text()).get("file_url") == url:
        print("No change.")
        return 0
    store(rows, url, day)
    print(f"Stored {len(rows)} values to {rows[-1]['period']}, file dated {day or 'unknown'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
