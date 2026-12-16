"""Fetch the monthly industrial production index from Eurostat, validate it, store history.

Source: Eurostat dataset sts_inpr_m (Production in industry, monthly data), production
volume (indic_bt PRD) for total industry excluding construction (nace_r2 B-D). We keep
- seasonally and calendar adjusted (SCA) data: index 2021 = 100 (I21) and the change on the
  previous month (PCH_PRE), as Eurostat uses for its month-on-month headline;
- calendar adjusted (CA) data: the change on the same month a year earlier (PCH_SM), as
  Eurostat uses for its year-on-year headline.
Countries are the 27 EU members, EU27_2020 and the euro area. Eurostat names the euro area by
its current size (EA21 in 2026); we store it as "EA" and record the code in meta.json.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "industry"
CSV_PATH = DATA_DIR / "industrial_production.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "sts_inpr_m"
PARAMS = [("indic_bt", "PRD"), ("nace_r2", "B-D"), ("s_adj", "SCA"), ("s_adj", "CA"),
          ("unit", "I21"), ("unit", "PCH_PRE"), ("unit", "PCH_SM"),
          ("sinceTimePeriod", "2015-01"), ("lang", "EN")]
# (s_adj, unit) pairs we keep; the API returns every combination of the codes asked for.
KEEP = {("SCA", "I21"), ("SCA", "PCH_PRE"), ("CA", "PCH_SM")}
FIELDS = ["geo", "s_adj", "unit", "period", "value", "status"]
EA_CODE = re.compile(r"^EA\d\d$")
MAIN = ("BG", "EA", "EU27_2020")

# Validation thresholds.
INDEX_RANGE = (10.0, 400.0)
PCH_RANGE = (-80.0, 150.0)  # small members (Malta, Ireland) swing a lot
MAX_BG_MONTHLY = 20.0       # BG month-on-month change, %, new months only
MAX_REVISION = 8.0          # change to a stored BG index point (revisions are common)
MAX_STALENESS_DAYS = 150


class ValidationError(Exception):
    pass


def select(raw: list[dict]) -> tuple[list[dict], str]:
    ea_codes = sorted({r["geo"] for r in raw if EA_CODE.match(r["geo"])})
    if not ea_codes:
        raise ValidationError("No euro area aggregate (EAnn) in the response.")
    ea = ea_codes[-1]  # the largest composition is the current one
    keep = set(es.EU_MEMBERS) | {"EU27_2020", ea}
    out = [{"geo": "EA" if r["geo"] == ea else r["geo"], "s_adj": r["s_adj"], "unit": r["unit"],
            "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in keep and (r["s_adj"], r["unit"]) in KEEP]
    out.sort(key=lambda r: (r["geo"], r["s_adj"], r["unit"], r["period"]))
    return out, ea


def series(data: list[dict], geo: str, s_adj: str = "SCA", unit: str = "I21") -> list[dict]:
    return [r for r in data if r["geo"] == geo and r["s_adj"] == s_adj and r["unit"] == unit]


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    for g in MAIN:
        for s_adj, unit in KEEP:
            if not series(data, g, s_adj, unit):
                raise ValidationError(f"No {s_adj} {unit} data for {g}.")
    for r in data:
        lo, hi = INDEX_RANGE if r["unit"] == "I21" else PCH_RANGE
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"Implausible value {r}.")
    bg = series(data, "BG")
    y, m = map(int, bg[-1]["period"].split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG month {bg[-1]['period']} is {age} days old.")
    notes = []
    stored = {(o["geo"], o["s_adj"], o["unit"], o["period"]) for o in old}
    for r in series(data, "BG", "SCA", "PCH_PRE"):
        if abs(r["value"]) > MAX_BG_MONTHLY:
            msg = f"BG month-on-month change {r['value']} in {r['period']}."
            if old and ("BG", "SCA", "PCH_PRE", r["period"]) not in stored:
                raise ValidationError(msg)
            notes.append("CHECK: " + msg)
    new = {(r["geo"], r["s_adj"], r["unit"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["s_adj"], o["unit"], o["period"]))
        if n is None:
            if o["geo"] in MAIN:
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9 and o["geo"] == "BG":
            if o["unit"] == "I21" and diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            if o["unit"] == "I21":
                notes.append(f"Revised BG index {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data, ea = select(es.rows(doc))
    notes = validate(data, es.load_csv(CSV_PATH), now.date())
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    es.write_csv(CSV_PATH, data, FIELDS)
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "Production volume (PRD), industry except construction (B-D); seasonally and "
                  "calendar adjusted (SCA) index 2021=100 (I21) and change on previous month "
                  "(PCH_PRE); calendar adjusted (CA) change on same month of previous year (PCH_SM)",
        "euro_area_code": ea,
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = series(data, "BG")
    mm = series(data, "BG", "SCA", "PCH_PRE")[-1]
    yy = series(data, "BG", "CA", "PCH_SM")[-1]
    notes.append(f"BG index {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']:.1f}; "
                 f"m/m {mm['value']} ({mm['period']}), y/y {yy['value']} ({yy['period']}). "
                 f"Euro area code {ea}. Countries: {len({r['geo'] for r in data})}.")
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
    except (ValidationError, KeyError, ValueError, IndexError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
