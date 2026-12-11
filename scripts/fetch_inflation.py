"""Fetch HICP annual inflation from Eurostat, validate it, store history.

Source: Eurostat dataset prc_hicp_minr (HICP, monthly data, annual rate of
change, ECOICOP ver. 2). prc_hicp_manr is frozen at December 2025 and must
not be used.

Exit codes: 0 = data OK (changed or not), 1 = fetch failed, 2 = validation
failed. On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR  # noqa: E402

DATASET = "prc_hicp_minr"
API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
GEOS = ["BG", "EA", "EU27_2020"]
SINCE = "2015-01"
PARAMS = [("unit", "RCH_A"), ("coicop18", "TOTAL"), ("sinceTimePeriod", SINCE),
          ("lang", "EN")] + [("geo", g) for g in GEOS]

CSV_PATH = DATA_DIR / "hicp_annual_rate.csv"
META_PATH = DATA_DIR / "meta.json"

# Validation thresholds (percentage points).
MAX_MONTHLY_JUMP = 3.0      # change in annual rate vs previous month
MAX_REVISION = 1.0          # change to an already published final value
MAX_STALENESS_DAYS = 100    # latest BG month must be newer than this


class ValidationError(Exception):
    pass


def build_url() -> str:
    return API + DATASET + "?" + urllib.parse.urlencode(PARAMS)


def download(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def parse_jsonstat(doc: dict) -> list[dict]:
    """Turn a JSON-stat 2.0 response into rows {geo, period, value, status}."""
    ids, sizes, dims = doc["id"], doc["size"], doc["dimension"]
    index = {}
    for d in ids:
        cat = dims[d]["category"]["index"]
        index[d] = sorted(cat, key=cat.get) if isinstance(cat, dict) else list(cat)
    values, status = doc.get("value", {}), doc.get("status", {})
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    if isinstance(status, list):
        status = {str(i): s for i, s in enumerate(status) if s}
    rows = []
    for flat, v in values.items():
        flat = int(flat)
        coords, rem = {}, flat
        for d, n in zip(reversed(ids), reversed(sizes)):
            coords[d] = index[d][rem % n]
            rem //= n
        rows.append({"geo": coords["geo"], "period": coords["time"],
                     "value": float(v), "status": status.get(str(flat), "")})
    rows.sort(key=lambda r: (r["geo"], r["period"]))
    return rows


def load_existing() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="") as f:
        return [{"geo": r["geo"], "period": r["period"], "value": float(r["value"]),
                 "status": r["status"]} for r in csv.DictReader(f)]


def validate(rows: list[dict], old: list[dict], today: date) -> list[str]:
    """Raise ValidationError on hard problems; return list of soft notes."""
    if not rows:
        raise ValidationError("Response contained no values.")
    for g in GEOS:
        if not any(r["geo"] == g for r in rows):
            raise ValidationError(f"No data for {g}.")
    bg = [r for r in rows if r["geo"] == "BG"]
    latest = bg[-1]["period"]
    y, m = map(int, latest.split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG month {latest} is {age} days old.")
    for r in rows:
        if not -20 <= r["value"] <= 50:
            raise ValidationError(f"Implausible value {r}.")
    # Jumps are a hard stop only for months we have not stored before (or, on
    # the very first run, the last three months). Older jumps are listed as
    # notes for a human to check once.
    notes = []
    stored = {(o["geo"], o["period"]) for o in old}
    for g in GEOS:
        series = [r for r in rows if r["geo"] == g]
        recent = {r["period"] for r in series[-3:]}
        for a, b in zip(series, series[1:]):
            if abs(b["value"] - a["value"]) <= MAX_MONTHLY_JUMP:
                continue
            msg = f"{g} jumped {a['value']} -> {b['value']} ({a['period']} -> {b['period']})."
            is_new = (g, b["period"]) not in stored if old else b["period"] in recent
            if is_new:
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new_map = {(r["geo"], r["period"]): r for r in rows}
    for o in old:
        n = new_map.get((o["geo"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9:
            if o["status"] != "e" and diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised {o['geo']} {o['period']}: {o['value']} -> {n['value']}"
                         f" (status '{o['status']}' -> '{n['status']}')")
    return notes


def write(rows: list[dict], doc: dict, url: str, retrieved: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["geo", "period", "value", "status"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "value": f"{r['value']:.1f}"})
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "unit": "RCH_A (annual rate of change, %)",
        "coicop18": "TOTAL (all items)",
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": retrieved,
        "query_url": url,
        "status_labels": doc.get("extension", {}).get("status", {}).get("label", {}),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def run(doc: dict, url: str, now: datetime) -> list[str]:
    rows = parse_jsonstat(doc)
    old = load_existing()
    notes = validate(rows, old, now.date())
    if rows == old:
        notes.append("No change in values.")
        # Still record the retrieval time so the page shows a fresh check.
    write(rows, doc, url, now.strftime("%Y-%m-%d"))
    return notes


def main() -> int:
    url = build_url()
    try:
        doc = download(url)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {url}", file=sys.stderr)
        return 1
    try:
        notes = run(doc, url, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
