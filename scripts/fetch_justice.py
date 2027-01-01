"""Fetch NSI's yearly figures on courts, convicted people and children in trouble with the law.

Source: NSI time-series workbooks under https://www.nsi.bg/en/statistical-data/152 (Justice and
crime), replaced once a year, in late April (children) and early July (courts):
- JST_1.1: crimes by how the case ended in court, since 2018;
- JST_3.2: people convicted by kind of crime, since 2013, and by age and sex;
- JST_3.3: people convicted by punishment;
- JST_3.6 and JST_3.7: people convicted per 100,000, all and aged 14 to 17, since 2013;
- PRP_1, PRP_2, PRP_5: children aged 8 to 17 registered with the police's child units, what they
  did, and children who were victims of crime, since 2013.

Writes data/justice/justice.csv (table, key, year, value) and meta.json.
Exit codes: 0 = data OK, 1 = fetch failed, 2 = parse or validation failed (old data stays).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from fetch_industry_nsi import BASE, _download  # noqa: E402
from fetch_nsi_tables import number, text  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

PAGE = "https://www.nsi.bg/en/statistical-data/"
DATA_DIR = ROOT / "data" / "justice"
CSV_PATH = DATA_DIR / "justice.csv"
META_PATH = DATA_DIR / "meta.json"
FIELDS = ["table", "key", "year", "value"]
FILES = {"JST_1.1_en.xlsx": "160/515", "JST_3.2_en.xlsx": "158/507", "JST_3.3_en.xlsx": "158/506",
         "JST_3.6_en.xlsx": "158/503", "JST_3.7_en.xlsx": "158/502",
         "PRP_1_en.xlsx": "155/499", "PRP_2_en.xlsx": "155/498", "PRP_5_en.xlsx": "155/495"}

OUTCOMES = ["Total", "Effective sentence", "Conditional sentence", "Acquittal sentence", "Suspension",
            "Release from penalty"]
# Our name -> start of NSI's row label(s); several labels are added up.
OFFENCES = {
    "Total": ["Total"],
    "Homicide, including attempts": ["Homicide (art. 115, 116, 118, 119, 120", "Homicide (art. 115, 116, 118 and 119"],
    "Bodily harm": ["Bodily harm ("],
    "Coercion and threats": ["Compulsion ("],
    "Rape, including attempts": ["Rape ("],
    "Not paying alimony or child support": ["of which: Non-payment of alimony"],
    "Theft": ["Theft (art. 194"],
    "Robbery": ["Robbery ("],
    "Fraud": ["Fraud ("],
    "Vehicle theft": ["Theft of motor vehicle"],
    "Illegal border crossing": ["Illegal crossing of the boundary"],
    "Bribery": ["Bribery ("],
    "Document crimes": ["Crimes related to documents"],
    "Hooliganism": ["of which: Hooliganism"],
    "Weapons and explosives": ["Illegal production, possessing and use of weapon"],
    "Traffic and transport crimes": ["Crimes against the transport and communications"],
    "Drug crimes": ["Drug-related crimes"],
}
PENALTIES = ["Total", "Prison, all terms", "Up to 6 months", "From 6 months to 1 year", "From 1 to 3 years",
             "From 3 to 4 years", "From 4 to 5 years", "From 5 to 10 years", "From 10 to 15 years",
             "From 15 to 20 years", "From 20 to 30 years", "Life imprisonment", "Life imprisonment without parole",
             "Fine", "Probation", "Others"]
AGES = ["14-17", "18-24", "25-29", "30-39", "40-49", "50-59", "60 and over"]
CHILD_ACTS = {"Anti-social acts": "Anti-social acts", "Crimes": "Crimes", "Theft - total": "Theft",
              "Bodily harm": "Bodily harm", "Drug-related crimes": "Drug crimes", "Robbery": "Robbery"}


class ValidationError(Exception):
    pass


def year_of(v) -> int | None:
    """'2022 2' (a footnote) and 2022.0 are both 2022."""
    m = re.match(r"(20\d\d)(?:\.0)?(?:\s*\d)?$", text(v))
    return int(m[1]) if m else None


def sheet(book: dict, pattern: str) -> list[list]:
    name = next((k for k in book if re.search(pattern, k.strip())), None)
    if name is None:
        raise ValidationError(f"Sheet {pattern} missing; found {list(book)}.")
    return book[name]


def by_year(rows: list[list]) -> dict[int, list]:
    """Tables with a year in the first column."""
    return {y: r for r in rows if r and (y := year_of(r[0]))}


def year_columns(rows: list[list]) -> tuple[int, dict[int, int]]:
    """(row number, {column: year}) of the row that lists the years from the second column on."""
    for i, r in enumerate(rows):
        cols = {j: y for j, c in enumerate(r) if j and (y := year_of(c))}
        if len(cols) >= 5:
            return i, cols
    raise ValidationError("No row of years.")


def labeled(rows: list[list], start: int, want: str) -> list:
    r = next((r for r in rows[start:] if r and text(r[0]).lower().startswith(want.lower())), None)
    if r is None:
        raise ValidationError(f"Row not found: {want}")
    return r


def header(rows: list[list], upto: int) -> str:
    return " | ".join(text(c) for r in rows[:upto] for c in r if text(c))


def in_order(head: str, words: list[str], what: str) -> None:
    at = -1
    for w in words:
        at = head.find(w, at + 1)
        if at < 0:
            raise ValidationError(f"{what}: column '{w}' is missing or has moved.")


def parse(books: dict[str, dict]) -> list[dict]:
    out = []

    def add(table, key, year, v):
        if v is not None:
            out.append({"table": table, "key": key, "year": str(year), "value": v})

    rows = sheet(books["JST_1.1_en.xlsx"], r"^\d{4}-\d{4}$")
    in_order(header(rows, 5), OUTCOMES, "Results in court")
    for y, r in by_year(rows).items():
        for j, key in enumerate(OUTCOMES, 1):
            add("outcome", key, y, number(r[j]))

    for f, table in (("JST_3.6_en.xlsx", "convicted"), ("JST_3.7_en.xlsx", "convicted 14-17")):
        rows = next(iter(books[f].values()))
        in_order(header(rows, 4), ["Number", "Structure", "Rate"], f)
        for y, r in by_year(rows).items():
            for j, key in ((1, "Total"), (2, "Men"), (3, "Women"), (7, "Per 100,000"), (8, "Men per 100,000"),
                           (9, "Women per 100,000")):
                add(table, key, y, number(r[j]))

    book = books["JST_3.2_en.xlsx"]
    rows = sheet(book, r"^\d{4}-\d{4}-Total$")
    at, cols = year_columns(rows)
    for key, starts in OFFENCES.items():
        found = [labeled(rows, at, s) for s in starts]
        for j, y in cols.items():
            v = [number(r[j]) for r in found]
            add("offence", key, y, sum(v) if None not in v else None)
    for name, rows in book.items():
        if (y := year_of(name)) is None:
            continue
        in_order(header(rows, 6), ["Male", "Female", "14 - 17", "18 - 24", "25 - 29", "30 - 39", "40 - 49", "50 - 59", "60 and over"], f"Ages {y}")
        r = labeled(rows, 0, "Total")
        for i, age in enumerate(AGES):
            add("age", f"Men {age}", y, number(r[4 + 2 * i]))
            add("age", f"Women {age}", y, number(r[5 + 2 * i]))
        if "Not distributed" in header(rows, 6):   # 2020: people whose age is unknown
            add("age", "Men, age unknown", y, number(r[18]))
            add("age", "Women, age unknown", y, number(r[19]))

    for name, rows in books["JST_3.3_en.xlsx"].items():
        if (y := year_of(name)) is None:
            continue
        in_order(header(rows, 6), ["Total", "Imprisonment", "Life imprisonment", "Life imprisonment without parole", "Fine",
                                   "Probation", "Others", *PENALTIES[2:11]], f"Punishments {y}")
        r = labeled(rows, 0, "Total")
        for j, key in enumerate(PENALTIES, 1):
            add("penalty", key, y, number(r[j]))

    for f, sheet_name, table, want in (
            ("PRP_1_en.xlsx", r"Total$", "children registered", {"Registered": "Total", "Incl. new entrants": "New in the year"}),
            ("PRP_2_en.xlsx", r"Total$", "children acts", CHILD_ACTS),
            ("PRP_5_en.xlsx", r"Total$", "children victims", {"Total for the country": "Total", "Bodily harm": "Bodily harm", "Theft": "Theft"})):
        rows = sheet(books[f], sheet_name)
        at, cols = year_columns(rows)
        # The country comes first; its block ends where the first region starts.
        for start, key in want.items():
            r = labeled(rows, at, start)
            for j, y in cols.items():
                add(table, key, y, number(r[j]))
    return out


def check(rows: list[dict], old: list[dict], now: datetime) -> None:
    v = {(r["table"], r["key"], int(r["year"])): r["value"] for r in rows}
    last = max(y for t, k, y in v if (t, k) == ("convicted", "Total"))
    if now.year - last > 2:
        raise ValidationError(f"Latest year is {last}.")
    for (t, k, y), x in v.items():
        if not 0 <= x <= 100_000:
            raise ValidationError(f"Implausible value: {t}, {k}, {y}: {x}")
    for y in {y for t, k, y in v if t == "outcome"}:
        if sum(v[("outcome", k, y)] for k in OUTCOMES[1:]) != v[("outcome", "Total", y)]:
            raise ValidationError(f"Results in court do not add up in {y}.")
    for y in {y for t, k, y in v if t == "penalty"}:
        parts = sum(v.get(("penalty", k, y), 0) for k in (PENALTIES[1], *PENALTIES[11:]))
        if abs(parts - v[("penalty", "Total", y)]) > 15:
            raise ValidationError(f"Punishments in {y} add up to {parts:g}, not {v[('penalty', 'Total', y)]:g}.")
        terms = sum(v.get(("penalty", k, y), 0) for k in PENALTIES[2:11])
        if abs(terms - v[("penalty", "Prison, all terms", y)]) > 15:
            raise ValidationError(f"Prison terms in {y} add up to {terms:g}, not {v[('penalty', 'Prison, all terms', y)]:g}.")
    for y in {y for t, k, y in v if t == "age"}:
        if sum(x for (t, _k, q), x in v.items() if t == "age" and q == y) != v[("convicted", "Total", y)]:
            raise ValidationError(f"Ages do not add up in {y}.")
        if v[("offence", "Total", y)] != v[("convicted", "Total", y)] or v[("penalty", "Total", y)] != v[("convicted", "Total", y)]:
            raise ValidationError(f"The tables give different totals for {y}.")
    have = {(r["table"], r["key"], r["year"]) for r in rows}
    first = min(int(r["year"]) for r in rows)
    gone = [o for o in old if (o["table"], o["key"], o["year"]) not in have and int(o["year"]) >= first + 3]
    if gone:
        raise ValidationError(f"Previously stored points disappeared: {gone[:3]}")


def load(path: Path = CSV_PATH) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        got = {f: _download(BASE + f) for f in FILES}
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    old = load()
    try:
        rows = parse({f: read_workbook(x["data"]) for f, x in got.items()})
        check(rows, old, now)
    except (ValidationError, KeyError, ValueError, IndexError, StopIteration) as e:
        print(f"VALIDATION FAILED: {e!r}", file=sys.stderr)
        return 2
    # Years that NSI no longer lists stay in our file.
    data = {(r["table"], r["key"], r["year"]): r for r in old + rows}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows({**r, "value": f"{r['value']:g}"} for _k, r in sorted(data.items()))
    latest = max(r["year"] for r in rows if r["table"] == "convicted")
    META_PATH.write_text(json.dumps({
        "institution": "National Statistical Institute (NSI)", "page": PAGE + "152", "latest": latest,
        "files": {f: {"url": BASE + f, "page": PAGE + p, "file_last_modified": got[f].get("modified", "")} for f, p in FILES.items()},
        "retrieved": now.strftime("%Y-%m-%d")}, indent=2) + "\n")
    print(f"Courts and convictions, latest {latest}: {next(r['value'] for r in rows if r['table'] == 'convicted' and r['key'] == 'Total' and r['year'] == latest):g} people convicted. OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
