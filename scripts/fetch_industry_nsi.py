"""Fetch NSI's monthly industrial production index (seasonally adjusted), validate, store.

Source: NSI (National Statistical Institute of Bulgaria), time series workbooks:
- IND_IndProd_Index_SA_EN.xlsx (https://www.nsi.bg/en/statistical-data/341/990): sheet "IPI_SA",
  production index (2021 = 100), and "%change", change on the previous month, seasonally adjusted;
- IND_IndProd_Index_WDA_EN.xlsx (341/989): sheet "%change", change on the same month a year
  earlier, working day adjusted;
- IND_T_Turnover_EN.xlsx (337/979): total industrial turnover index (2021 = 100), first sheet;
- IND_T_PPI_en.xlsx (331/961): total producer price index in industry (2021 = 100), first sheet. Each sheet has a row of "Months of YYYY" headers and a row of
Roman month numerals below it; a numeral with "*" marks preliminary data (status "p").
We keep the rows for total industry (B_TO_E36), mining (B), manufacturing (C) and energy (D).

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation or parse failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import http.client
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "industry"
CSV_PATH = DATA_DIR / "nsi_industrial_production.csv"
META_PATH = DATA_DIR / "nsi_meta.json"
BASE = "https://www.nsi.bg/sites/default/files/files/data/timeseries/"
URL = BASE + "IND_IndProd_Index_SA_EN.xlsx"
PAGE = "https://www.nsi.bg/en/statistical-data/341/990"
SHEETS = {"IPI_SA": "index", "%change": "pch_pre"}
# Further workbooks: file -> (sheet, or None for the first one; measure; NSI page)
EXTRA = {
    "IND_IndProd_Index_WDA_EN.xlsx": ("%change", "pch_sm", "https://www.nsi.bg/en/statistical-data/341/989"),
    "IND_T_Turnover_EN.xlsx": (None, "turnover", "https://www.nsi.bg/en/statistical-data/337/979"),
    "IND_T_PPI_en.xlsx": (None, "ppi", "https://www.nsi.bg/en/statistical-data/331/961"),
}
MEASURES = ["index", "pch_pre", "pch_sm", "turnover", "ppi"]
CODES = ["B_TO_E36", "B", "C", "D"]
FIELDS = ["code", "measure", "period", "value", "status"]
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9,
         "X": 10, "XI": 11, "XII": 12}
# NSI mixes Cyrillic letters into the numerals (І, Х); map them to Latin.
CYR = str.maketrans({"І": "I", "Х": "X", "У": "V"})

INDEX_RANGE = (5.0, 600.0)
PCH_RANGE = (-60.0, 100.0)
MAX_TOTAL_MONTHLY = 20.0   # total industry m/m change, %, new months only
MAX_REVISION = 8.0         # change to a stored total index point
MAX_STALENESS_DAYS = 150


class ValidationError(Exception):
    pass


def text(row, i) -> str:
    v = row[i] if len(row) > i else None
    return "" if v is None or str(v) == "None" else str(v).strip()


def parse_sheet(rows: list[list], measure: str) -> list[dict]:
    head = next(i for i, r in enumerate(rows) if any(text(r, j).startswith("Months of") for j in range(len(r))))
    years, months = rows[head], rows[head + 1]
    cols, year = {}, None
    for j in range(2, max(len(years), len(months))):
        m = re.match(r"Months of (\d{4})", text(years, j))
        if m:
            year = int(m[1])
        num = text(months, j).translate(CYR).replace(" ", "")
        flag = num.endswith("*")
        num = num.rstrip("*")
        if year and num in ROMAN:
            cols[j] = (f"{year}-{ROMAN[num]:02d}", "p" if flag else "")
    if not cols:
        raise ValidationError(f"No month columns in {measure} sheet.")
    out = []
    for r in rows[head + 2:]:
        code = text(r, 1)
        if code not in CODES:
            continue
        for j, (period, status) in cols.items():
            v = r[j] if len(r) > j else None
            try:
                val = float(v)
            except (TypeError, ValueError):
                continue
            out.append({"code": code, "measure": measure, "period": period, "value": round(val, 4),
                        "status": status})
    return out


def parse(sheets: dict[str, list[list]], extra: dict[str, dict] | None = None) -> list[dict]:
    out = []
    for name, measure in SHEETS.items():
        if name not in sheets:
            raise ValidationError(f"Sheet {name} missing; found {list(sheets)}.")
        out += parse_sheet(sheets[name], measure)
    for f, wb in (extra or {}).items():
        sheet, measure, _page = EXTRA[f]
        name = sheet or next(iter(wb))
        if name not in wb:
            raise ValidationError(f"Sheet {name} missing in {f}; found {list(wb)}.")
        out += parse_sheet(wb[name], measure)
    out.sort(key=lambda r: (r["code"], r["measure"], r["period"]))
    return out


def series(data: list[dict], code: str = "B_TO_E36", measure: str = "index") -> list[dict]:
    return [r for r in data if r["code"] == code and r["measure"] == measure]


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    for c in CODES:
        for m in sorted({r["measure"] for r in data} | set(SHEETS.values())):
            if not series(data, c, m):
                raise ValidationError(f"No {m} data for {c}.")
    for r in data:
        lo, hi = PCH_RANGE if r["measure"].startswith("pch") else INDEX_RANGE
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"Implausible value {r}.")
    tot = series(data)
    y, m = map(int, tot[-1]["period"].split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest month {tot[-1]['period']} is {age} days old.")
    notes = []
    stored = {(o["code"], o["measure"], o["period"]) for o in old}
    for r in series(data, "B_TO_E36", "pch_pre"):
        if abs(r["value"]) > MAX_TOTAL_MONTHLY:
            msg = f"Total industry month-on-month change {r['value']} in {r['period']}."
            if old and ("B_TO_E36", "pch_pre", r["period"]) not in stored:
                raise ValidationError(msg)
            notes.append("CHECK: " + msg)
    new = {(r["code"], r["measure"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["code"], o["measure"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        if o["code"] == "B_TO_E36" and o["measure"] == "index" and abs(n["value"] - o["value"]) > MAX_REVISION:
            raise ValidationError(f"Large revision {o} -> {n['value']}.")
    return notes


def load_csv() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def _download(url: str, tries: int = 4) -> dict:
    """Download with retries: nsi.bg sometimes cuts a response short (IncompleteRead)."""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return {"data": r.read(), "modified": r.headers.get("Last-Modified", "")}
        except (OSError, http.client.HTTPException) as e:
            if i == tries - 1:
                raise OSError(f"{url}: {e!r}") from e
            time.sleep(5 * (i + 1))


def run(got: dict, now: datetime, extra: dict[str, dict] | None = None) -> list[str]:
    extra = extra or {}
    data = parse(read_workbook(got["data"]), {f: read_workbook(x["data"]) for f, x in extra.items()})
    notes = validate(data, load_csv(), now.date())
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(data)
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    latest = series(data)[-1]
    first_seen = old_meta.get("first_seen", {})
    first_seen.setdefault(latest["period"] + ("p" if latest["status"] else ""), now.strftime("%Y-%m-%d"))
    meta = {
        "institution": "National Statistical Institute (NSI)",
        "file": URL.rsplit("/", 1)[-1],
        "url": URL,
        "page": PAGE,
        "series": "Industrial production index, 2021 = 100, seasonally adjusted; change on previous "
                  "month, %, seasonally adjusted. Industry (B_TO_E36), mining (B), manufacturing (C), "
                  "electricity, gas, steam and air conditioning (D)",
        "file_last_modified": got.get("modified", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "first_seen": dict(sorted(first_seen.items())[-6:]),
        "extra": {f: {"url": BASE + f, "page": EXTRA[f][2], "measure": EXTRA[f][1],
                      "file_last_modified": x.get("modified", "")} for f, x in extra.items()},
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    pch = series(data, "B_TO_E36", "pch_pre")[-1]
    notes.append(f"NSI industry index {latest['period']}{' (preliminary)' if latest['status'] else ''}: "
                 f"{latest['value']:.1f}, m/m {pch['value']:.1f}%.")
    return notes


def main() -> int:
    try:
        got = _download(URL)
        extra = {f: _download(BASE + f) for f in EXTRA}
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        notes = run(got, datetime.now(timezone.utc), extra)
    except (ValidationError, KeyError, ValueError, IndexError, StopIteration) as e:
        print(f"VALIDATION FAILED: {e!r}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
