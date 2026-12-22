"""Fetch pensions in Bulgaria from the National Social Security Institute (NOI), validate, store.

Sources:
1. NOI quarterly statistical bulletin "Pensions" (Статистически бюлетин "Пенсии"), Excel 97 files
   STATB<quarter><year>.xls listed on nssi.bg/publikacii/statistika/pensii-statistika/. The
   newest file covers the year so far; the fourth-quarter file of each earlier year covers that
   whole year. Sheets read:
   - srrazmermes (table 15): pensioners, pensions and the average pension per pensioner by month.
     Months marked "*" include one-off supplements (Easter, Christmas); the note under the table
     gives the figure without them, which is the one we chart. Amounts are in leva up to 2025
     and in euros from 2026; leva are converted at the fixed rate 1.95583.
   - SRRAZ (table 13): average pension by kind of pension for the period so far.
   - SRRAZSEX (table 14): average pension of men and of women for the period so far.
2. Eurostat spr_exp_pens (Expenditure on pensions), unit PC_GDP, spdepb TOTAL, spdepm TOTAL:
   pension spending as a share of GDP, every EU country, to compare Bulgaria.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "pensions"
MONTHLY_CSV = DATA_DIR / "monthly.csv"
TYPES_CSV = DATA_DIR / "by_type.csv"
SPENDING_CSV = DATA_DIR / "pension_spending_eu.csv"
META_PATH = DATA_DIR / "meta.json"

NOI = "https://www.nssi.bg"
NOI_PAGE = NOI + "/publikacii/statistika/pensii-statistika/"
FILE_RE = re.compile(r"/wp-content/uploads/STATB([1-4])(\d{4})\.xls\b", re.I)
FIRST_YEAR = 2024            # 2023 Excel files do not mark the months with one-off supplements
BGN_PER_EUR = 1.95583
SPENDING = ("spr_exp_pens", [("unit", "PC_GDP"), ("spdepb", "TOTAL"), ("spdepm", "TOTAL"),
                             ("sinceTimePeriod", "2012")] + [("geo", g) for g in es.EU_MEMBERS + ["EU27_2020"]])

MONTHS_BG = ["януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември",
             "октомври", "ноември", "декември"]
QUARTER_SPAN = {1: "January to March", 2: "January to June", 3: "January to September", 4: "the whole year"}

# Rows of table 13 we keep: our key -> (row label start, English name). The first matching row wins,
# so "old age" is the Fund "Pensions" row and not the Article 69 fund's.
TYPES = [
    ("total", "Общо", "All pensions"),
    ("old_age", "2.Осигурителен стаж и възраст", "Old-age pensions (work record and age)"),
    ("disability", "1.Инвалидност поради общо заболяване", "Disability pensions (general illness)"),
    ("art69", "II. Фонд", "Military, police and similar services (Article 69 fund)"),
    ("social_disability", "9.Социални пенсии за инвалидност", "Social disability pensions"),
    ("social_old_age", "11.Социални пенсии за старост", "Social old-age pensions"),
    ("work_accident", "IV.", "Work accident and occupational disease pensions"),
]

AVG_RANGE = (100.0, 2000.0)          # EUR per month, average pension
PENSIONERS_RANGE = (1_500_000, 2_600_000)
MAX_MONTH_JUMP = 0.15                # 15% between consecutive months (one-off supplements excluded)
MAX_STALENESS_DAYS = 220             # the bulletin comes out about two months after a quarter


class ValidationError(Exception):
    pass


def download(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def bulletin_files(page_html: str) -> list[tuple[int, int, str]]:
    """(year, quarter, url) for the files we read: the newest one, plus the fourth-quarter file
    of every earlier year since FIRST_YEAR."""
    found = {(int(y), int(q)): NOI + m for m, q, y in
             ((m.group(0), m.group(1), m.group(2)) for m in FILE_RE.finditer(page_html))}
    if not found:
        raise ValidationError("No STATB<quarter><year>.xls file on the NOI pensions page.")
    newest = max(found)
    out = [(y, 4, found[(y, 4)]) for y in range(FIRST_YEAR, newest[0]) if (y, 4) in found]
    return out + [(newest[0], newest[1], found[newest])]


def num(v) -> float | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("*", "").replace("\u00a0", "").replace(" ", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return None


def sheet_rows(book, name: str) -> list[list]:
    names = {n.strip(): n for n in book.sheet_names()}
    if name not in names:
        raise ValidationError(f"Sheet {name} missing; NOI may have changed the bulletin.")
    sh = book.sheet_by_name(names[name])
    return [sh.row_values(i) for i in range(sh.nrows)]


def parse_monthly(rows: list[list], year: int) -> list[dict]:
    """Table 15: one row per month. Returns rows with EUR amounts."""
    text = " ".join(str(c) for r in rows[:12] for c in r).lower()
    if "евро" in text:
        rate = 1.0
    elif "лева" in text:
        rate = BGN_PER_EUR
    else:
        raise ValidationError(f"{year}: table 15 names no currency.")
    # The note under the table starts with "Забележка" (2025 on) or with "*" (2024).
    note_at = next((i for i, r in enumerate(rows) if str(r[0]).strip().startswith(("Забележка", "*"))), len(rows))
    plain = {}   # month -> average without one-off supplements, from the note
    for r in rows[note_at + 1:]:
        label = str(r[0]).strip().lower()
        if label in MONTHS_BG and num(r[1]) is not None:
            plain[label] = num(r[1])
    out = []
    for r in rows[:note_at]:
        label = str(r[0]).strip().lower()
        if label not in MONTHS_BG or num(r[1]) is None:
            continue
        m = MONTHS_BG.index(label) + 1
        avg = num(r[3])
        starred = "*" in str(r[3])
        if starred and label not in plain:
            raise ValidationError(f"{year}-{m:02d}: one-off month without the note's plain figure.")
        base = plain[label] if starred else avg
        out.append({"period": f"{year}-{m:02d}", "pensioners": int(num(r[1])), "pensions": int(num(r[2])),
                    "avg_eur": round(base / rate, 2),
                    "avg_with_extra_eur": round(avg / rate, 2) if starred else ""})
    if not out:
        raise ValidationError(f"{year}: no months in table 15.")
    return out


def parse_types(rows: list[list]) -> dict[str, dict]:
    head = next((i for i, r in enumerate(rows) if str(r[0]).strip().startswith("Вид на пенсиите")), None)
    if head is None:
        raise ValidationError("Table 13 header not found.")
    out = {}
    for key, start, name in TYPES:
        for r in rows[head + 1:]:
            if str(r[0]).strip().startswith(start) and num(r[3]) is not None:
                out[key] = {"key": key, "name": name, "pensioners": int(num(r[1])), "avg_eur": round(num(r[3]), 2)}
                break
        else:
            raise ValidationError(f"Table 13: row '{start}' not found.")
    return out


def parse_sex(rows: list[list]) -> tuple[float, float]:
    for r in rows:
        if str(r[0]).strip().startswith("Общо") and num(r[2]) is not None:
            return round(num(r[2]), 2), round(num(r[3]), 2)
    raise ValidationError("Table 14: total row not found.")


def validate(monthly: list[dict], today: date) -> None:
    prev = None
    for r in monthly:
        if not AVG_RANGE[0] <= r["avg_eur"] <= AVG_RANGE[1]:
            raise ValidationError(f"Average pension outside {AVG_RANGE}: {r}.")
        if not PENSIONERS_RANGE[0] <= r["pensioners"] <= PENSIONERS_RANGE[1]:
            raise ValidationError(f"Pensioners outside {PENSIONERS_RANGE}: {r}.")
        if prev and abs(r["avg_eur"] / prev["avg_eur"] - 1) > MAX_MONTH_JUMP:
            raise ValidationError(f"Average pension moved more than {MAX_MONTH_JUMP:.0%}: {prev} -> {r}.")
        prev = r
    y, m = map(int, monthly[-1]["period"].split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Newest month {monthly[-1]['period']} is {age} days old.")


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    import xlrd  # installed in the workflow step (reads the Excel 97 bulletin)
    now = datetime.now(timezone.utc)
    try:
        page = download(NOI_PAGE).decode("utf-8", "replace")
        files = bulletin_files(page)
        books = [(y, q, u, xlrd.open_workbook(file_contents=download(u))) for y, q, u in files]
        spend_url = es.url(*SPENDING)
        spend_doc = es.download(spend_url)
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        monthly = []
        for y, _q, u, b in books:
            for r in parse_monthly(sheet_rows(b, "srrazmermes"), y):
                monthly.append({**r, "source_file": u.rsplit("/", 1)[-1]})
        monthly.sort(key=lambda r: r["period"])
        validate(monthly, now.date())
        y, q, u, b = books[-1]
        types = parse_types(sheet_rows(b, "SRRAZ"))
        men, women = parse_sex(sheet_rows(b, "SRRAZSEX"))
        spending = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
                    for r in es.rows(spend_doc) if r["value"] is not None]
        if not any(r["geo"] == "BG" for r in spending):
            raise ValidationError("No Bulgarian pension spending in spr_exp_pens.")
    except (ValidationError, KeyError, ValueError, IndexError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write(MONTHLY_CSV, monthly, ["period", "pensioners", "pensions", "avg_eur", "avg_with_extra_eur", "source_file"])
    write(TYPES_CSV, list(types.values()), ["key", "name", "pensioners", "avg_eur"])
    es.write_csv(SPENDING_CSV, sorted(spending, key=lambda r: (r["geo"], r["period"])), ["geo", "period", "value", "status"])
    meta = {"institution": "National Social Security Institute (NOI)", "page": NOI_PAGE,
            "retrieved": now.strftime("%Y-%m-%d"), "files": [u for _y, _q, u, _b in books],
            "latest_file": u, "latest_year": y, "latest_quarter": q, "period_so_far": f"{QUARTER_SPAN[q]} {y}",
            "men_avg_eur": men, "women_avg_eur": women,
            "spending": {"dataset": SPENDING[0], "dataset_label": spend_doc.get("label", ""),
                         "eurostat_updated": spend_doc.get("updated", ""), "query_url": spend_url},
            "eurostat_updated": spend_doc.get("updated", "")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    last = monthly[-1]
    print(f"Average pension {last['period']}: EUR {last['avg_eur']}, {last['pensioners']} pensioners "
          f"({len(monthly)} months from {monthly[0]['period']}). Men {men}, women {women}.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
