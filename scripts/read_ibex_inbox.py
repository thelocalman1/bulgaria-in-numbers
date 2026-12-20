"""Read IBEX day-ahead market files dropped into inbox/ibex/.

ibex.bg (Independent Bulgarian Energy Exchange) puts a script check in front of its pages that
automatic downloads cannot pass (tested from GitHub Actions on Dec 20, 2026), so the history is
exported by hand: ibex.bg > Пазарни данни > Ден напред > Исторически данни, choose the dates,
"Prices and Volumes", export CSV. On github.com, open inbox/ibex/, "Add file" > "Upload files".

The CSV has one row per delivery period: quarter hours ("QH 1" to "QH 96") since the market
moved to 15-minute products, hours ("H 1" ...) before that. Columns: Дата; Продукт; Период на
доставка; Цена (EUR/MWh); Общо Количество (MW).

For each complete day this stores (data/ibex/day_ahead_daily.csv): the base price (the simple
average of all periods of the day, IBEX's own Base index method), the lowest and highest period
price, and the traded energy in MWh (MW times the length of the period). Files may overlap;
a later file overwrites the days it contains. Each file is kept in data/ibex/files/.

A file that cannot be read stays in the inbox and the step fails (exit 2).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

INBOX = ROOT / "inbox" / "ibex"
DATA_DIR = ROOT / "data" / "ibex"
FILES_DIR = DATA_DIR / "files"
DAILY_CSV = DATA_DIR / "day_ahead_daily.csv"
FIELDS = ["date", "base", "low", "high", "volume_mwh", "periods", "file"]
# Periods in a full day: hours or quarter hours, with the clock changes in March and October.
FULL_DAY = {23, 24, 25, 92, 96, 100}
PRICE_RANGE = (-500.0, 4000.0)   # EUR/MWh, the exchange's harmonised min and max are -500 and 4000


class ReadError(Exception):
    pass


def num(s: str) -> float:
    return float(s.strip().replace("\u00a0", "").replace(" ", "").replace(",", "."))


def parse(text: str) -> dict[str, dict]:
    lines = text.lstrip("\ufeff").splitlines()
    head = next((i for i, ln in enumerate(lines) if ln.startswith("Дата;Продукт;")), None)
    if head is None:
        raise ReadError("Not an IBEX export: no 'Дата;Продукт;...' header.")
    days: dict[str, list[tuple[str, float, float]]] = {}
    for row in csv.reader(io.StringIO("\n".join(lines[head + 1:])), delimiter=";"):
        if len(row) < 5 or not re.match(r"\d{4}-\d{2}-\d{2}$", row[0]):
            continue
        product = row[1].strip()
        if not re.match(r"(QH|H)\s*\d+$", product):
            continue
        days.setdefault(row[0], []).append((product, num(row[3]), num(row[4])))
    if not days:
        raise ReadError("No price rows found.")
    out = {}
    for d, items in days.items():
        if len(items) not in FULL_DAY:
            print(f"{d}: {len(items)} periods, not a full day; skipped.")
            continue
        hours = 0.25 if items[0][0].startswith("QH") else 1.0
        prices = [p for _x, p, _v in items]
        for p in prices:
            if not PRICE_RANGE[0] <= p <= PRICE_RANGE[1]:
                raise ReadError(f"{d}: price {p} outside {PRICE_RANGE}.")
        out[d] = {"date": d, "base": round(sum(prices) / len(prices), 2), "low": min(prices),
                  "high": max(prices), "volume_mwh": round(sum(v for *_x, v in items) * hours, 1),
                  "periods": len(items)}
    if not out:
        raise ReadError("No complete day in the file.")
    return out


def load() -> dict[str, dict]:
    if not DAILY_CSV.exists():
        return {}
    with DAILY_CSV.open(newline="", encoding="utf-8") as f:
        return {r["date"]: r for r in csv.DictReader(f)}


def save(rows: dict[str, dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with DAILY_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for d in sorted(rows):
            r = rows[d]
            w.writerow({k: (f"{r[k]:g}" if isinstance(r.get(k), float) else r.get(k, "")) for k in FIELDS})


def main() -> int:
    files = sorted(p for p in INBOX.glob("*") if p.is_file() and p.suffix.lower() == ".csv") if INBOX.exists() else []
    if not files:
        print("IBEX inbox is empty.")
        return 0
    rows = load()
    failed = []
    for path in files:
        try:
            days = parse(path.read_text(encoding="utf-8-sig", errors="replace"))
        except (ReadError, ValueError) as e:
            print(f"::error::Could not read {path.name}: {e} The file stays in inbox/ibex/.")
            failed.append(path.name)
            continue
        first, last = min(days), max(days)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
        dest = FILES_DIR / f"IBEX_DAM_{first}_to_{last}_{digest}.csv"
        changed = sum(1 for d, r in days.items()
                      if d in rows and abs(float(rows[d]["base"]) - r["base"]) > 0.005)
        for d, r in days.items():
            rows[d] = {**r, "file": dest.name}
        FILES_DIR.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), dest)
        print(f"{path.name}: {len(days)} days, {first} to {last}" + (f", {changed} stored days changed" if changed else "") + ".")
    save(rows)
    if failed:
        print(f"READ FAILED: {', '.join(failed)}", file=sys.stderr)
        return 2
    print(f"OK, {len(rows)} days stored, {min(rows)} to {max(rows)}." if rows else "OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
