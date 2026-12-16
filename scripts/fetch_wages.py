"""Fetch the average monthly wage from NSI and the EU salary comparison from
Eurostat, validate both, store history.

Sources
- NSI (National Statistical Institute of Bulgaria), time series workbook
  Labour_1.1.2.1_EUR_EN.xlsx: average monthly wages and salaries of employees
  under labour contract, by economic activity, in euros. We read the
  "Total" row of the quarterly block on each per-year sheet.
- Eurostat dataset nama_10_fte: average full time adjusted salary per
  employee, annual, in euros, for the EU member states.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation or parse failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from fetch_inflation import parse_jsonstat  # noqa: E402
from eurostat import download as es_download  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "wages"
NSI_URL = "https://www.nsi.bg/sites/default/files/files/data/timeseries/Labour_1.1.2.1_EUR_EN.xlsx"
NSI_PAGE = "https://www.nsi.bg/en/statistical-data/179/570"
EUROSTAT_DATASET = "nama_10_fte"
EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
EU_MEMBERS = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU",
              "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
EU_PARAMS = [("unit", "EUR"), ("sinceTimePeriod", "2015"), ("lang", "EN")] + [("geo", g) for g in EU_MEMBERS]

Q_CSV = DATA_DIR / "average_wage_quarterly.csv"
EU_CSV = DATA_DIR / "eu_salary_fte.csv"
META = DATA_DIR / "meta.json"

# Validation thresholds.
WAGE_RANGE = (200, 10000)        # euros per month, sanity bounds
MAX_QQ_CHANGE = 0.15             # 15% quarter on quarter for a new quarter
MAX_REVISION = 0.02              # 2% change to a stored final value
MAX_STALENESS_DAYS = 200         # end of latest quarter must be newer than this
EU_RANGE = (2000, 200000)        # euros per year


class ValidationError(Exception):
    pass


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


# ---------- NSI workbook ----------

YEAR_SHEET = re.compile(r"^\s*(\d{4})(?!\s*-)")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}
# NSI writes some quarter headers with Cyrillic letters that look like Latin ones.
CYR = str.maketrans({"І": "I", "і": "I", "Х": "X", "В": "B"})


def quarter_of(cell) -> int | None:
    """'I'..'IV' -> 1..4. The extra Q4 column that includes annual bonuses returns None."""
    if not isinstance(cell, str):
        return None
    return ROMAN.get(cell.strip().translate(CYR).upper())


def label(row, i=0) -> str:
    return str(row[i]).strip() if len(row) > i and row[i] is not None else ""


def parse_year_sheet(year: int, rows: list[list]) -> list[dict]:
    """Quarterly 'Total' row of one per-year sheet -> [{period, value, status}]."""
    start = None
    for i, row in enumerate(rows):
        if label(row).lower().startswith("economic activit") and label(row, 1).lower().startswith("quarter"):
            start = i
            break
    if start is None:
        raise ValidationError(f"{year}: no quarterly block ('Economic activity' / 'Quarters ...').")
    cols = {}
    for j, cell in enumerate(rows[start + 1] if start + 1 < len(rows) else []):
        q = quarter_of(cell)
        if j > 0 and q and q not in cols.values():
            cols[j] = q
    if not cols:
        raise ValidationError(f"{year}: no quarter headers I..IV under the quarterly block.")
    total = None
    for row in rows[start + 2:]:
        if not label(row):
            break
        if label(row).lower().startswith("total"):
            total = row
            break
    if total is None:
        raise ValidationError(f"{year}: no 'Total' row in the quarterly block.")
    prelim = any(label(r).endswith("*") for r in rows[:start])
    out = []
    for j, q in sorted(cols.items(), key=lambda kv: kv[1]):
        v = total[j] if j < len(total) else None
        if isinstance(v, (int, float)):
            out.append({"period": f"{year}-Q{q}", "value": round(float(v), 2),
                        "status": "p" if prelim else ""})
    return out


def parse_nsi(sheets: dict[str, list[list]]) -> list[dict]:
    rows = []
    for name, data in sheets.items():
        m = YEAR_SHEET.match(name)
        if m:
            rows += parse_year_sheet(int(m.group(1)), data)
    if not rows:
        raise ValidationError(f"No per-year sheets found. Sheets: {list(sheets)}")
    rows.sort(key=lambda r: r["period"])
    return rows


def dump_structure(sheets: dict[str, list[list]]) -> None:
    """Print the workbook layout so a failed parse can be diagnosed from the log."""
    print("Sheets:", list(sheets), file=sys.stderr)
    for name, data in list(sheets.items())[:3]:
        print(f"--- {name!r} (first 60 rows, first 8 columns)", file=sys.stderr)
        for i, row in enumerate(data[:60]):
            if any(c is not None for c in row):
                print(i, [c for c in row[:8]], file=sys.stderr)


def quarter_end(period: str) -> date:
    y, q = int(period[:4]), int(period[-1])
    m = q * 3
    return date(y + (m == 12), 1 if m == 12 else m + 1, 1)


def validate_nsi(rows: list[dict], old: list[dict], today: date) -> list[str]:
    for r in rows:
        if not WAGE_RANGE[0] <= r["value"] <= WAGE_RANGE[1]:
            raise ValidationError(f"Implausible wage {r}.")
    periods = [r["period"] for r in rows]
    if len(set(periods)) != len(periods):
        raise ValidationError("Duplicate quarters in the NSI workbook.")
    age = (today - quarter_end(rows[-1]["period"])).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest quarter {rows[-1]['period']} ended {age} days ago.")
    notes = []
    stored = {o["period"] for o in old}
    for a, b in zip(rows, rows[1:]):
        change = b["value"] / a["value"] - 1
        if abs(change) > MAX_QQ_CHANGE:
            msg = f"Wage changed {change:+.1%} from {a['period']} to {b['period']}."
            if (old and b["period"] not in stored) or (not old and b is rows[-1]):
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {r["period"]: r for r in rows}
    for o in old:
        n = new.get(o["period"])
        if n is None:
            raise ValidationError(f"Previously stored quarter disappeared: {o}.")
        if abs(n["value"] - o["value"]) > 1e-9:
            rel = abs(n["value"] / o["value"] - 1)
            if o["status"] != "p" and rel > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised {o['period']}: {o['value']} -> {n['value']} "
                         f"(status '{o['status']}' -> '{n['status']}')")
    return notes


# ---------- Eurostat ----------

def eu_url() -> str:
    return EUROSTAT_API + EUROSTAT_DATASET + "?" + urllib.parse.urlencode(EU_PARAMS)


def validate_eu(rows: list[dict], today: date) -> None:
    bg = [r for r in rows if r["geo"] == "BG"]
    if not bg:
        raise ValidationError("Eurostat returned no Bulgarian salary data.")
    if int(bg[-1]["period"]) < today.year - 3:
        raise ValidationError(f"Latest Eurostat year for BG is {bg[-1]['period']}.")
    if len({r["geo"] for r in rows}) < 20:
        raise ValidationError("Eurostat returned fewer than 20 member states.")
    for r in rows:
        if not EU_RANGE[0] <= r["value"] <= EU_RANGE[1]:
            raise ValidationError(f"Implausible annual salary {r}.")


# ---------- storage ----------

def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.2f}".rstrip("0").rstrip(".") if k == "value" else r[k]) for k in fields})


def run(xlsx: bytes, eu_doc: dict, now: datetime, nsi_modified: str = "") -> list[str]:
    sheets = read_workbook(xlsx)
    try:
        rows = parse_nsi(sheets)
    except ValidationError:
        dump_structure(sheets)
        raise
    notes = validate_nsi(rows, load_csv(Q_CSV), now.date())
    eu_rows = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
               for r in parse_jsonstat(eu_doc) if r["geo"] in EU_MEMBERS]
    validate_eu(eu_rows, now.date())
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(Q_CSV, rows, ["period", "value", "status"])
    write_csv(EU_CSV, eu_rows, ["geo", "period", "value", "status"])
    meta = {
        "nsi": {
            "institution": "National Statistical Institute (NSI)",
            "table": "Average monthly wages and salaries of employees under labour contract, "
                     "by economic activity (quarterly, EUR)",
            "file": NSI_URL.rsplit("/", 1)[1],
            "file_url": NSI_URL,
            "page_url": NSI_PAGE,
            "file_last_modified": nsi_modified,
            "retrieved": now.strftime("%Y-%m-%d"),
        },
        "eurostat": {
            "institution": "Eurostat",
            "dataset": EUROSTAT_DATASET,
            "dataset_label": eu_doc.get("label", ""),
            "unit": "EUR per year",
            "eurostat_updated": eu_doc.get("updated", ""),
            "retrieved": now.strftime("%Y-%m-%d"),
            "query_url": eu_url(),
        },
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for name in sorted(n for n in sheets if YEAR_SHEET.match(n))[-3:]:
        data = sheets[name]
        marked = [label(r) for r in data[:12] if label(r).endswith("*") or label(r).startswith("*")]
        hdr = next((data[i + 1][:8] for i, r in enumerate(data) if label(r, 1).lower().startswith("quarter")), [])
        notes.append(f"Sheet {name!r}: starred labels {marked}; quarterly header {hdr}")
    notes.append(f"NSI: {rows[0]['period']} to {rows[-1]['period']}, latest {rows[-1]['value']} "
                 f"(status '{rows[-1]['status']}'). Eurostat years: "
                 f"{min(r['period'] for r in eu_rows)} to {max(r['period'] for r in eu_rows)}.")
    for p in ("2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2"):
        r = next((r for r in rows if r["period"] == p), None)
        notes.append(f"Check against NSI press releases: {p} = {r['value'] if r else 'missing'}")
    return notes


def main() -> int:
    try:
        req = urllib.request.Request(NSI_URL, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
        with urllib.request.urlopen(req, timeout=90) as r:
            xlsx, modified = r.read(), r.headers.get("Last-Modified", "")
        eu_doc = es_download(eu_url())
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        notes = run(xlsx, eu_doc, datetime.now(timezone.utc), modified)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
