"""Fetch annual food price inflation from Eurostat, validate it, store history.

Source: Eurostat dataset prc_hicp_minr (HICP, ECOICOP ver. 2, monthly data), category
CP01 "Food and non-alcoholic beverages", annual rate of change (RCH_A). We keep the 27
EU members, the euro area (EA, changing composition) and EU27_2020.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, drop_flash  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "basket"
CSV_PATH = DATA_DIR / "hicp_food_annual_rate.csv"
META_PATH = DATA_DIR / "food_meta.json"
DATASET = "prc_hicp_minr"
COICOP = "CP01"
GEOS = es.EU_MEMBERS + ["EA", "EU27_2020"]
PARAMS = ([("unit", "RCH_A"), ("coicop18", COICOP), ("sinceTimePeriod", "2015-01"), ("lang", "EN")]
          + [("geo", g) for g in GEOS])
FIELDS = ["geo", "period", "value", "status"]

RANGE = (-30.0, 60.0)
MAX_JUMP = 5.0          # change in the annual rate from one month to the next, new months only
MAX_REVISION = 1.5      # change to a stored value that was not a flash estimate
MAX_STALENESS_DAYS = 100


class ValidationError(Exception):
    pass


def select(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in GEOS]
    out.sort(key=lambda r: (r["geo"], r["period"]))
    return drop_flash(out)


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    for g in ("BG", "EA", "EU27_2020"):
        if not any(r["geo"] == g for r in data):
            raise ValidationError(f"No food inflation for {g}.")
    for r in data:
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible value {r}.")
    bg = [r for r in data if r["geo"] == "BG"]
    y, m = map(int, bg[-1]["period"].split("-"))
    if (today - date(y, m, 1)).days > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG month {bg[-1]['period']} is too old.")
    notes = []
    stored = {(o["geo"], o["period"]) for o in old}
    for g in ("BG", "EA"):
        s = [r for r in data if r["geo"] == g]
        recent = {r["period"] for r in s[-3:]}
        for a, b in zip(s, s[1:]):
            if abs(b["value"] - a["value"]) <= MAX_JUMP:
                continue
            msg = f"{g} moved {a['value']} -> {b['value']} ({a['period']} -> {b['period']})."
            if ((g, b["period"]) not in stored) if old else (b["period"] in recent):
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {(r["geo"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["period"]))
        if n is None:
            if o["geo"] in ("BG", "EA", "EU27_2020"):
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9 and o["geo"] == "BG":
            if o["status"] != "e" and diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data = select(es.rows(doc))
    notes = validate(data, es.load_csv(CSV_PATH), now.date())
    es.write_csv(CSV_PATH, data, FIELDS)
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": f"{COICOP} Food and non-alcoholic beverages, annual rate of change (RCH_A)",
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = [r for r in data if r["geo"] == "BG"]
    notes.append(f"BG food: {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']}.")
    return notes


def main() -> int:
    query = es.url(DATASET, PARAMS)
    try:
        doc = es.download(query)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {query}", file=sys.stderr)
        return 1
    try:
        notes = run(doc, query, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
