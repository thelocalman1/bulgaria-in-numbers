"""Fetch Bulgaria's national consumer price index (CPI) annual rate from NSI,
validate it and store the history.

Source
- NSI (National Statistical Institute of Bulgaria), time series workbook
  CPI_1.4_EN.xlsx, sheet "annual rates": CPI, corresponding month of the
  previous year = 100, in %. We read the "Total CPI" row. Month names are in
  one header row and years in the row below. A column headed "Flash estimate
  for ..." is stored with status "p" (preliminary).

The same run reads four more NSI workbooks with the same layout and stores the latest month
of each in data/inflation/nsi_release.json: CPI_1.2_EN.xlsx (CPI, previous month = 100) and
the annual file for every category, HICP_2.4_EN.xlsx (NSI's HICP, annual) and the price index
of the small basket MK_CPI_3.1_EN.xlsx / MK_CPI_3.2_EN.xlsx (monthly / annual). The 3- and
5-year totals are chained from the unrounded annual rates of the same month.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation or parse failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import http.client
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, drop_flash  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "inflation"
CSV_PATH = DATA_DIR / "nsi_cpi_annual_rate.csv"
META = DATA_DIR / "nsi_cpi_meta.json"
NSI_URL = "https://www.nsi.bg/sites/default/files/files/data/timeseries/CPI_1.4_EN.xlsx"
NSI_PAGE = "https://www.nsi.bg/en/statistical-data/117"
RELEASE = DATA_DIR / "nsi_release.json"
NSI_FILES = "https://www.nsi.bg/sites/default/files/files/data/timeseries/"
EXTRA = {  # key -> (file, total row label, NSI page)
    "cpi_monthly": ("CPI_1.2_EN.xlsx", "total cpi", "https://www.nsi.bg/en/statistical-data/117/384"),
    "hicp_annual": ("HICP_2.4_EN.xlsx", "total hicp", "https://www.nsi.bg/en/statistical-data/116/376"),
    "pisb_monthly": ("MK_CPI_3.1_EN.xlsx", "total pisb", "https://www.nsi.bg/en/statistical-data/115/374"),
    "pisb_annual": ("MK_CPI_3.2_EN.xlsx", "total pisb", "https://www.nsi.bg/en/statistical-data/115/373"),
}

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
VALUE_RANGE = (-20, 50)       # % per year, sanity bounds
MAX_JUMP = 3.0                # pp change month on month for a new month
MAX_REVISION = 1.0            # pp change to a stored final value
MAX_STALENESS_DAYS = 100      # first day of latest month must be newer than this


class ValidationError(Exception):
    pass


def text(row, i) -> str:
    return str(row[i]).strip() if len(row) > i and row[i] is not None else ""


def month_of(cell: str) -> int | None:
    words = cell.lower().split()
    hits = [MONTHS.index(w) + 1 for w in words if w in MONTHS]
    return hits[-1] if len(hits) == 1 else None


def year_of(cell) -> int | None:
    try:
        y = int(float(cell))
    except (TypeError, ValueError):
        return None
    return y if 1990 <= y <= 2100 else None


def parse(sheets: dict[str, list[list]]) -> list[dict]:
    """'Total CPI' row -> [{period, value, status}] sorted by period."""
    rows = next((r for n, r in sheets.items() if "annual" in n.lower()), None)
    if rows is None:
        raise ValidationError(f"No 'annual rates' sheet. Sheets: {list(sheets)}")
    hdr = next((i for i, r in enumerate(rows[:20])
                if sum(month_of(text(r, j)) is not None for j in range(len(r))) >= 12), None)
    if hdr is None or hdr + 1 >= len(rows):
        raise ValidationError("No header row with month names in the first 20 rows.")
    months, years = rows[hdr], rows[hdr + 1]
    total = next((r for r in rows[hdr + 2:] if text(r, 1).lower() == "total cpi"), None)
    if total is None:
        raise ValidationError("No 'Total CPI' row.")
    out = []
    for j in range(2, len(months)):
        m, y = month_of(text(months, j)), year_of(years[j] if j < len(years) else None)
        v = total[j] if j < len(total) else None
        if m is None or y is None or not isinstance(v, (int, float)):
            continue
        out.append({"period": f"{y}-{m:02d}", "value": round(float(v), 1),
                    "status": "p" if "flash" in text(months, j).lower() else ""})
    if not out:
        raise ValidationError("The 'Total CPI' row has no numbers under month headers.")
    out.sort(key=lambda r: r["period"])
    return out


def parse_table(sheets: dict[str, list[list]], total_label: str) -> dict:
    """Every row of an NSI price index sheet -> {"months": [(col, period, status)],
    "rows": [{code, name, values: {period: raw float}}]}. The total row gets code TOTAL.
    A code that appears twice (NSI repeats the divisions) is kept once."""
    rows = next(iter(sheets.values()))
    hdr = next((i for i, r in enumerate(rows[:20])
                if sum(month_of(text(r, j)) is not None for j in range(len(r))) >= 12), None)
    if hdr is None:
        raise ValidationError("No header row with month names.")
    months = []
    for j in range(2, len(rows[hdr])):
        m, y = month_of(text(rows[hdr], j)), year_of(rows[hdr + 1][j] if j < len(rows[hdr + 1]) else None)
        if m and y:
            months.append((j, f"{y}-{m:02d}", "p" if "flash" in text(rows[hdr], j).lower() else ""))
    out, seen = [], set()
    for r in rows[hdr + 2:]:
        name = text(r, 1)
        code = "TOTAL" if name.lower() == total_label else text(r, 0)
        if not name or not code or code in seen or len(code) > 12:
            continue
        seen.add(code)
        vals = {p: float(r[j]) for j, p, _s in months if j < len(r) and isinstance(r[j], (int, float))}
        if vals:
            out.append({"code": code, "name": name.strip(), "values": vals})
    if not out or out[0]["code"] != "TOTAL":
        raise ValidationError(f"No '{total_label}' row before the categories.")
    return {"months": months, "rows": out}


def latest(table: dict, period: str) -> list[dict]:
    """[{code, name, value}] for one month, one decimal as NSI publishes, skipping blanks."""
    return [{"code": r["code"], "name": r["name"], "value": round(r["values"][period], 1)}
            for r in table["rows"] if period in r["values"]]


def chained(total: dict, period: str, years: int) -> float | None:
    """Cumulative % change over `years` years, from the annual rates of the same month."""
    y, m = map(int, period.split("-"))
    f = 1.0
    for k in range(years):
        v = total["values"].get(f"{y - k}-{m:02d}")
        if v is None:
            return None
        f *= 1 + v / 100
    return round((f - 1) * 100, 1)


def build_release(annual: dict, extra: dict[str, dict], period: str, status: str) -> dict:
    """The latest month across all NSI tables, checked for range and matching months."""
    rel = {"period": period, "status": status}
    for key, table in [("cpi_annual", annual)] + list(extra.items()):
        if key.startswith("hicp"):
            # NSI's HICP can lag or lead the CPI by a release; store its own latest month.
            # Flash months ("p") are skipped: the site shows final figures only.
            p = max(p for _j, p, s in table["months"] if p in table["rows"][0]["values"] and s != "p")
        else:
            p = period
            if p not in table["rows"][0]["values"]:
                raise ValidationError(f"{key}: no total for {period}.")
        rows = latest(table, p)
        for r in rows:
            if not -60 <= r["value"] <= 200:
                raise ValidationError(f"{key}: implausible {r} for {p}.")
        rel[key] = {"period": p, "rows": rows}
    total = annual["rows"][0]
    rel["cumulative"] = {"3y": chained(total, period, 3), "5y": chained(total, period, 5)}
    return rel


def validate(rows: list[dict], old: list[dict], today: date) -> list[str]:
    periods = [r["period"] for r in rows]
    if len(set(periods)) != len(periods):
        raise ValidationError("Duplicate months in the NSI workbook.")
    for r in rows:
        if not VALUE_RANGE[0] <= r["value"] <= VALUE_RANGE[1]:
            raise ValidationError(f"Implausible CPI rate {r}.")
    y, m = map(int, rows[-1]["period"].split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest CPI month {rows[-1]['period']} is {age} days old.")
    notes = []
    stored = {o["period"] for o in old}
    for a, b in zip(rows, rows[1:]):
        if abs(b["value"] - a["value"]) > MAX_JUMP:
            msg = f"CPI rate jumped {a['value']} -> {b['value']} from {a['period']} to {b['period']}."
            if (old and b["period"] not in stored) or (not old and b is rows[-1]):
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {r["period"]: r for r in rows}
    for o in old:
        n = new.get(o["period"])
        if n is None:
            raise ValidationError(f"Previously stored month disappeared: {o}.")
        if n["value"] != o["value"]:
            if o["status"] != "p" and abs(n["value"] - o["value"]) > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised {o['period']}: {o['value']} -> {n['value']}")
    return notes


def load_csv() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def run(xlsx: bytes, now: datetime, modified: str = "") -> list[str]:
    sheets = read_workbook(xlsx)
    try:
        rows = drop_flash(parse(sheets), flag="p", keys=())
    except ValidationError:
        for name, data in sheets.items():
            print(f"--- {name!r}", file=sys.stderr)
            for i, r in enumerate(data[:10]):
                print(i, r[:6], r[-4:], file=sys.stderr)
        raise
    notes = validate(rows, load_csv(), now.date())
    extra_tables, sources = {}, {}
    for key, (fname, label, page) in EXTRA.items():
        x = run.fetch(NSI_FILES + fname)
        extra_tables[key] = parse_table(read_workbook(x["data"]), label)
        sources[key] = {"file": fname, "file_url": NSI_FILES + fname, "page_url": page,
                        "file_last_modified": x["modified"]}
    release = build_release(parse_table(sheets, "total cpi"), extra_tables, rows[-1]["period"], rows[-1]["status"])
    release["sources"] = sources
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["period", "value", "status"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "value": f"{r['value']:.1f}"})
    META.write_text(json.dumps({
        "institution": "National Statistical Institute (NSI)",
        "table": "Consumer price index, corresponding month of the previous year = 100 (annual rate, %)",
        "series": "Total CPI",
        "file": NSI_URL.rsplit("/", 1)[1],
        "file_url": NSI_URL,
        "page_url": NSI_PAGE,
        "file_last_modified": modified,
        "retrieved": now.strftime("%Y-%m-%d"),
    }, indent=2) + "\n")
    RELEASE.write_text(json.dumps(release, indent=1, ensure_ascii=False) + "\n")
    last = rows[-1]
    notes.append(f"NSI CPI: {rows[0]['period']} to {last['period']}, latest {last['value']} "
                 f"(status '{last['status']}').")
    notes.append(f"NSI release {release['period']}: m/m {release['cpi_monthly']['rows'][0]['value']}, "
                 f"cumulative {release['cumulative']}, HICP {release['hicp_annual']['period']} "
                 f"{release['hicp_annual']['rows'][0]['value']}, small basket "
                 f"{release['pisb_annual']['rows'][0]['value']} / {release['pisb_monthly']['rows'][0]['value']}.")
    return notes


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


run.fetch = _download  # tests replace this


def main() -> int:
    try:
        got = _download(NSI_URL)
        xlsx, modified = got["data"], got["modified"]
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        notes = run(xlsx, datetime.now(timezone.utc), modified)
    except OSError as e:
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
