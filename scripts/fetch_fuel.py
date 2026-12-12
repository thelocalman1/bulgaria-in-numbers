"""Fetch weekly pump prices from the European Commission's Weekly Oil Bulletin,
validate them, store history.

Source: European Commission, Directorate-General for Energy, Weekly Oil Bulletin.
We read the price history workbook (Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx),
sheets "Prices with taxes" and "Prices wo taxes". Each row is one bulletin date; each
country has a block of columns named like BG_price_with_tax_euro95. Prices are in euros
per 1,000 liters (the Commission converts non-euro currencies). We keep Euro-super 95
petrol, automotive diesel and LPG, and store them in euros per liter.

The download link carries a document id that the Commission can change, so we look for
the link on the bulletin page first and fall back to the last known address.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation or parse failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat import EU_MEMBERS  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "fuel"
WEEKLY_CSV = DATA_DIR / "fuel_prices_weekly.csv"
LATEST_CSV = DATA_DIR / "fuel_prices_latest_eu.csv"
META_PATH = DATA_DIR / "meta.json"

PAGE_URL = "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"
SITE = "https://energy.ec.europa.eu"
FALLBACK_URL = (SITE + "/document/download/906e60ca-8b6a-44e7-8589-652854d2fd3f_en"
                "?filename=Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx")
HISTORY_LINK = re.compile(r'href="([^"]*document/download/[^"]*Prices_History[^"]*\.xlsx)"', re.I)

SHEET_TAX = "Prices with taxes"
SHEET_NOTAX = "Prices wo taxes"
PRODUCTS = {"euro95": "petrol", "diesel": "diesel", "LPG": "lpg"}
# The workbook's country prefixes that differ from the codes used elsewhere on the site.
GEO_MAP = {"EU": "EU27_2020", "EUR": "EA", "GR": "EL"}
FILE_CODE = {v: k for k, v in GEO_MAP.items()}
HISTORY_GEOS = ["BG", "EU27_2020", "EA", "EL", "RO"]   # weekly history kept for these
HISTORY_FROM = "2015-01-01"
WEEKLY_FIELDS = ["geo", "product", "period", "value"]
LATEST_FIELDS = ["geo", "product", "period", "value", "value_before_tax"]

# Validation thresholds.
RANGE = (0.30, 4.00)            # euros per liter, sanity bounds
MAX_JUMP = {"petrol": 0.12, "diesel": 0.12, "lpg": 0.25}   # week on week, BG, new weeks only
MAX_REVISION = 0.05             # 5% change to a stored BG value
MAX_STALENESS_DAYS = 24         # the bulletin is weekly; it skips a week or two at Christmas


class ValidationError(Exception):
    pass


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def find_history_url(page_html: str) -> str | None:
    m = HISTORY_LINK.search(page_html)
    if not m:
        return None
    href = html.unescape(m.group(1))
    return href if href.startswith("http") else SITE + href


def excel_date(serial: float) -> str:
    return (date(1899, 12, 30) + timedelta(days=int(serial))).isoformat()


def columns(header: list, kind: str) -> dict[tuple[str, str], int]:
    """Map (geo, product) -> column index from the workbook's first row."""
    pat = re.compile(rf"^([A-Z]+)_price_{kind}_(euro95|diesel|LPG)$")
    out = {}
    for i, h in enumerate(header):
        m = pat.match(str(h).strip()) if isinstance(h, str) else None
        if m:
            out[(GEO_MAP.get(m.group(1), m.group(1)), PRODUCTS[m.group(2)])] = i
    return out


def parse_sheet(rows: list[list], kind: str) -> dict[tuple[str, str, str], float]:
    """-> {(geo, product, iso date): euros per liter}."""
    if not rows:
        raise ValidationError("Empty sheet.")
    cols = columns(rows[0], kind)
    for g in ("BG", "EU27_2020", "EA"):
        for p in PRODUCTS.values():
            if (g, p) not in cols:
                raise ValidationError(f"Column for {g} {p} ({kind}) not found. Has the layout changed?")
    out = {}
    for r in rows[1:]:
        if not r or not isinstance(r[0], float) or r[0] < 30000:
            continue
        d = excel_date(r[0])
        for (g, p), i in cols.items():
            v = r[i] if i < len(r) else None
            if isinstance(v, float) and v > 0:
                out[(g, p, d)] = round(v / 1000, 4)
    return out


def select(tax: dict, notax: dict) -> tuple[list[dict], list[dict], str]:
    dates = sorted({k[2] for k in tax if k[0] == "BG" and k[1] == "petrol"})
    if not dates:
        raise ValidationError("No Bulgarian petrol prices in the workbook.")
    latest = dates[-1]
    weekly = [{"geo": g, "product": p, "period": d, "value": v}
              for (g, p, d), v in tax.items() if g in HISTORY_GEOS and d >= HISTORY_FROM]
    weekly.sort(key=lambda r: (r["geo"], r["product"], r["period"]))
    snap = [{"geo": g, "product": p, "period": d, "value": v,
             "value_before_tax": notax.get((g, p, d), "")}
            for (g, p, d), v in tax.items()
            if d == latest and (g in EU_MEMBERS or g in ("EU27_2020", "EA"))]
    snap.sort(key=lambda r: (r["product"], r["geo"]))
    return weekly, snap, latest


def series(data: list[dict], geo: str, product: str) -> list[dict]:
    return [r for r in data if r["geo"] == geo and r["product"] == product]


def validate(weekly: list[dict], snap: list[dict], old: list[dict], today: date) -> list[str]:
    for g in ("BG", "EU27_2020", "EA"):
        for p in ("petrol", "diesel"):
            if not series(weekly, g, p):
                raise ValidationError(f"No {p} prices for {g}.")
    for r in weekly + snap:
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible price {r}.")
    latest = series(weekly, "BG", "petrol")[-1]["period"]
    age = (today - date.fromisoformat(latest)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest bulletin date {latest} is {age} days old.")
    if not [r for r in snap if r["geo"] == "BG" and r["product"] == "diesel"]:
        raise ValidationError(f"No Bulgarian diesel price for the latest bulletin ({latest}).")
    for r in snap:
        if r["geo"] in ("BG", "EU27_2020") and r["value_before_tax"] == "":
            raise ValidationError(f"No price before tax for {r['geo']} {r['product']} on {latest}.")
    notes = []
    stored = {(o["geo"], o["product"], o["period"]) for o in old}
    for p, limit in MAX_JUMP.items():
        s = series(weekly, "BG", p)
        recent = {r["period"] for r in s[-2:]}
        for a, b in zip(s, s[1:]):
            change = b["value"] / a["value"] - 1
            if abs(change) <= limit:
                continue
            msg = (f"BG {p} moved {a['value']} -> {b['value']} ({change:+.1%}) "
                   f"({a['period']} -> {b['period']}).")
            is_new = ("BG", p, b["period"]) not in stored if old else b["period"] in recent
            if is_new:
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {(r["geo"], r["product"], r["period"]): r for r in weekly}
    for o in old:
        n = new.get((o["geo"], o["product"], o["period"]))
        if n is None:
            if o["geo"] == "BG":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by the bulletin: {o}")
            continue
        if abs(n["value"] - o["value"]) > 1e-9:
            if o["geo"] == "BG" and abs(n["value"] / o["value"] - 1) > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised {o['geo']} {o['product']} {o['period']}: {o['value']} -> {n['value']}")
    # Week on week changes for the latest bulletin, printed for the log.
    for p in PRODUCTS.values():
        s = series(weekly, "BG", p)
        if len(s) >= 2:
            notes.append(f"BG {p}: {s[-2]['value']} ({s[-2]['period']}) -> {s[-1]['value']} "
                         f"({s[-1]['period']}), {s[-1]['value'] / s[-2]['value'] - 1:+.1%}")
    return notes


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def write_csv(path: Path, data: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in data:
            w.writerow({k: (f"{r[k]:.4f}" if isinstance(r[k], float) else r[k]) for k in fields})


def run(book: dict, source_url: str, found_on_page: bool, now: datetime) -> list[str]:
    if SHEET_TAX not in book or SHEET_NOTAX not in book:
        raise ValidationError(f"Sheets not found. The workbook has: {list(book)}")
    tax = parse_sheet(book[SHEET_TAX], "with_tax")
    notax = parse_sheet(book[SHEET_NOTAX], "wo_tax")
    weekly, snap, latest = select(tax, notax)
    notes = validate(weekly, snap, load_csv(WEEKLY_CSV), now.date())
    write_csv(WEEKLY_CSV, weekly, WEEKLY_FIELDS)
    write_csv(LATEST_CSV, snap, LATEST_FIELDS)
    meta = {
        "institution": "European Commission, Directorate-General for Energy",
        "dataset": "Weekly Oil Bulletin, price history (Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx)",
        "series": "Consumer prices with and without duties and taxes: Euro-super 95, automotive "
                  "gas oil (diesel), LPG motor fuel. Euros per 1,000 liters in the source, "
                  "stored in euros per liter.",
        "latest_bulletin": latest,
        "page_url": PAGE_URL,
        "file_url": source_url,
        "file_url_found_on_page": found_on_page,
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    countries = {r["geo"] for r in snap if r["geo"] in EU_MEMBERS and r["product"] == "petrol"}
    notes.append(f"Latest bulletin {latest}. Weekly rows {len(weekly)}. "
                 f"EU countries with a petrol price that week: {len(countries)}.")
    return notes


def main() -> int:
    found = False
    try:
        try:
            url = find_history_url(download(PAGE_URL).decode("utf-8", "replace"))
            found = url is not None
        except Exception as e:  # noqa: BLE001
            print(f"Bulletin page not reachable ({e}); using the last known file address.")
            url = None
        url = url or FALLBACK_URL
        data = download(url)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        notes = run(read_workbook(data), url, found, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
