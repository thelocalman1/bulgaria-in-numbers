"""Fetch the daily KZP "Kolko struva" open-data archives, work out the staple basket
prices (see kzp.py), validate them and add them to the stored history.

Source: Commission for Consumer Protection (KZP), open data of the "Kolko struva" portal,
https://kolkostruva.bg/opendata. The page lists the archives of the last 14 days as
/opendata_files/YYYY-MM-DD.zip. KZP keeps no longer history, so this repository builds
its own, one day at a time. Each run downloads only the days not stored yet.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import kzp  # noqa: E402

DATA_DIR = ROOT / "data" / "basket"
DAILY_CSV = DATA_DIR / "basket_daily.csv"
DAYS_CSV = DATA_DIR / "archives.csv"
META_PATH = DATA_DIR / "meta.json"
BASE = "https://kolkostruva.bg"
LISTING = BASE + "/opendata"
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
DAILY_FIELDS = ["date", "item", "value", "listings", "stores", "retailers"]
DAYS_FIELDS = ["date", "files", "rows", "stores", "total"]
ZIP_LINK = re.compile(r'href="([^"]*opendata_files/(\d{4}-\d{2}-\d{2})\.zip)"')

# Validation thresholds.
MIN_FILES = 20            # retailers in one archive (about 60 seen in December 2026)
MIN_ROWS = 100_000        # price rows in one archive (about 0.9 to 1.1 million seen)
MIN_LISTINGS = 20         # price tags behind one item's median
MAX_MISSING_ITEMS = 0     # every item needs a price, or the day is not published
ITEM_RANGE = (0.10, 60.0)  # euros per unit
MAX_ITEM_JUMP = 0.50      # change in one item's median from the previous stored day
MAX_TOTAL_JUMP = 0.15     # change in the basket total from the previous stored day
MAX_STALENESS_DAYS = 10
MAX_DOWNLOADS = 14


class ValidationError(Exception):
    pass


def get(url: str, timeout: int = 180, tries: int = 3) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def list_archives(html_text: str) -> dict[str, str]:
    """{date: absolute URL} for every archive linked from the open-data page."""
    out = {}
    for href, d in ZIP_LINK.findall(html_text):
        out[d] = href if href.startswith("http") else BASE + ("" if href.startswith("/") else "/") + href
    return out


def load_days() -> list[dict]:
    if not DAYS_CSV.exists():
        return []
    with DAYS_CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def load_daily() -> list[dict]:
    if not DAILY_CSV.exists():
        return []
    with DAILY_CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def validate_day(d: str, parsed: dict, prev: dict | None) -> list[str]:
    """prev: the previous stored day's items {id: value}. Raises on a problem."""
    if parsed["files"] < MIN_FILES:
        raise ValidationError(f"{d}: only {parsed['files']} retailer files.")
    if parsed["rows"] < MIN_ROWS:
        raise ValidationError(f"{d}: only {parsed['rows']} price rows.")
    notes, missing = [], []
    for b in kzp.BASKET:
        it = parsed["items"][b["id"]]
        if it["value"] is None or it["listings"] < MIN_LISTINGS:
            missing.append(f"{b['id']} ({it['listings']} listings)")
            continue
        if not ITEM_RANGE[0] <= it["value"] <= ITEM_RANGE[1]:
            raise ValidationError(f"{d}: implausible {b['id']} price {it['value']}.")
        if prev and prev.get(b["id"]):
            p = prev[b["id"]]
            if abs(it["value"] - p) / p > MAX_ITEM_JUMP:
                raise ValidationError(f"{d}: {b['id']} moved {p} -> {it['value']}.")
    if len(missing) > MAX_MISSING_ITEMS:
        raise ValidationError(f"{d}: too few prices for " + ", ".join(missing) + ".")
    total = kzp.basket_total(parsed["items"])
    if prev and total is not None and all(prev.get(b["id"]) for b in kzp.BASKET):
        pt = round(sum(prev[b["id"]] for b in kzp.BASKET), 2)
        if abs(total - pt) / pt > MAX_TOTAL_JUMP:
            raise ValidationError(f"{d}: basket total moved {pt} -> {total}.")
    notes.append(f"{d}: {parsed['files']} files, {parsed['rows']} rows, {parsed['stores']} stores, "
                 f"basket {total}.")
    return notes


def merge(days: list[dict], daily: list[dict], new: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    for d, parsed in new.items():
        days = [r for r in days if r["date"] != d] + [{
            "date": d, "files": parsed["files"], "rows": parsed["rows"], "stores": parsed["stores"],
            "total": kzp.basket_total(parsed["items"])}]
        daily = [r for r in daily if r["date"] != d] + [
            {"date": d, "item": b["id"], **parsed["items"][b["id"]]} for b in kzp.BASKET]
    order = {b["id"]: i for i, b in enumerate(kzp.BASKET)}
    days.sort(key=lambda r: r["date"])
    daily.sort(key=lambda r: (r["date"], order.get(r["item"], 99)))
    return days, daily


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def prev_items(daily: list[dict], before: str) -> dict | None:
    dates = sorted({r["date"] for r in daily if r["date"] < before})
    if not dates:
        return None
    return {r["item"]: float(r["value"]) for r in daily if r["date"] == dates[-1] and r["value"]}


def run(listing_html: str, fetch, now: datetime) -> list[str]:
    """fetch(url) -> bytes. Separated out so tests can run without the network."""
    available = list_archives(listing_html)
    if not available:
        raise ValidationError("No archives linked from the open-data page.")
    days, daily = load_days(), load_daily()
    stored = {r["date"] for r in days}
    todo = sorted(d for d in available if d not in stored)[-MAX_DOWNLOADS:]
    notes, new = [], {}
    work_daily = list(daily)
    for d in todo:
        parsed = kzp.parse_archive(fetch(available[d]))
        notes += validate_day(d, parsed, prev_items(work_daily, d))
        new[d] = parsed
        _, work_daily = merge([], work_daily, {d: parsed})
    days, daily = merge(days, daily, new)
    if not days:
        raise ValidationError("No basket data stored.")
    latest = date.fromisoformat(days[-1]["date"])
    if (now.date() - latest).days > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest archive {latest} is more than {MAX_STALENESS_DAYS} days old.")
    write(DAYS_CSV, days, DAYS_FIELDS)
    write(DAILY_CSV, daily, DAILY_FIELDS)
    meta = {
        "institution": "Commission for Consumer Protection (KZP)",
        "portal": "Kolko struva",
        "listing_url": LISTING,
        "latest_archive": days[-1]["date"],
        "latest_archive_url": available.get(days[-1]["date"], ""),
        "first_archive": days[0]["date"],
        "retrieved": now.strftime("%Y-%m-%d"),
        "basket": [{k: b[k] for k in ("id", "group", "name", "unit", "kind")} for b in kzp.BASKET],
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    notes.append(f"New archives: {', '.join(todo) or 'none'}. Stored {days[0]['date']} to {days[-1]['date']}.")
    return notes


def main() -> int:
    try:
        listing = get(LISTING, timeout=60).decode("utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {LISTING}", file=sys.stderr)
        return 1
    try:
        notes = run(listing, get, datetime.now(timezone.utc))
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH OR PARSE FAILED: {e}", file=sys.stderr)
        return 1
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
