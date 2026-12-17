"""Fetch annual HICP inflation for every EU country from Eurostat, for the country
comparison on /inflation/ (ranking for the latest month and the neighbors chart).

Source: Eurostat dataset prc_hicp_minr, all items (coicop18 TOTAL), annual rate of
change (RCH_A), the 27 EU members, from January 2021. Bulgaria, the euro area and
the EU stay in data/inflation/hicp_annual_rate.csv (fetch_inflation.py); this file only
adds the other countries.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so the last good file stays.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, drop_flash  # noqa: E402
import eurostat as es  # noqa: E402

DATASET = "prc_hicp_minr"
SINCE = "2021-01"
PARAMS = ([("unit", "RCH_A"), ("coicop18", "TOTAL"), ("sinceTimePeriod", SINCE), ("lang", "EN")]
          + [("geo", g) for g in es.EU_MEMBERS])
CSV_PATH = DATA_DIR / "hicp_eu_countries.csv"
META_PATH = DATA_DIR / "hicp_eu_meta.json"
FIELDS = ["geo", "period", "value", "status"]

RANGE = (-15.0, 40.0)        # annual rate, %
MIN_COUNTRIES = 20           # countries with a figure for the ranking month
MAX_STALENESS_DAYS = 100
MAX_REVISION = 1.0           # change to a stored BG value, percentage points


class ValidationError(Exception):
    pass


def ranking_month(data: list[dict]) -> str:
    """The latest month for which at least MIN_COUNTRIES countries have a figure."""
    count: dict[str, int] = {}
    for r in data:
        count[r["period"]] = count.get(r["period"], 0) + 1
    ok = [p for p, n in count.items() if n >= MIN_COUNTRIES]
    if not ok:
        raise ValidationError(f"No month with {MIN_COUNTRIES} or more countries.")
    return max(ok)


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    if not any(r["geo"] == "BG" for r in data):
        raise ValidationError("No figures for Bulgaria.")
    for r in data:
        if r["geo"] not in es.EU_MEMBERS:
            raise ValidationError(f"Unexpected country {r['geo']}.")
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible value {r}.")
    p = ranking_month(data)
    y, m = map(int, p.split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest ranking month {p} is {age} days old.")
    notes = []
    new = {(r["geo"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["period"]))
        if n is None:
            notes.append(f"Dropped by Eurostat: {o}")
        elif o["geo"] == "BG" and abs(n["value"] - o["value"]) > MAX_REVISION:
            raise ValidationError(f"Large revision {o} -> {n['value']}.")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
            for r in es.rows(doc)]
    data.sort(key=lambda r: (r["geo"], r["period"]))
    data = drop_flash(data)
    notes = validate(data, es.load_csv(CSV_PATH), now.date())
    es.write_csv(CSV_PATH, data, FIELDS)
    META_PATH.write_text(json.dumps({
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "All items (coicop18 TOTAL), annual rate of change (RCH_A), EU member states",
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }, indent=2, ensure_ascii=False) + "\n")
    notes.append(f"{len({r['geo'] for r in data})} countries, ranking month {ranking_month(data)}.")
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
