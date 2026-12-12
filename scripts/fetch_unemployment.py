"""Fetch the monthly unemployment rate from Eurostat, validate it, store history.

Source: Eurostat dataset une_rt_m (Unemployment by sex and age, monthly data),
seasonally adjusted (SA), both sexes (T), percentage of the labour force (PC_ACT),
for ages 15 to 74 (TOTAL) and under 25 (Y_LT25). We keep the 27 EU members, the
EU aggregate EU27_2020 and the euro area aggregate. Eurostat names the euro area by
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

DATA_DIR = ROOT / "data" / "unemployment"
CSV_PATH = DATA_DIR / "unemployment_rate.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "une_rt_m"
PARAMS = [("s_adj", "SA"), ("sex", "T"), ("unit", "PC_ACT"), ("age", "TOTAL"), ("age", "Y_LT25"),
          ("sinceTimePeriod", "2015-01"), ("lang", "EN")]
FIELDS = ["geo", "age", "period", "value", "status"]
EA_CODE = re.compile(r"^EA\d\d$")

# Validation thresholds (percentage points unless noted).
RANGE = (0.0, 60.0)
MAX_JUMP = 1.5           # month-on-month change in the 15-74 rate, new months only
MAX_REVISION = 1.5       # change to a stored value (monthly LFS figures are revised often)
MAX_STALENESS_DAYS = 120


class ValidationError(Exception):
    pass


def select(raw: list[dict]) -> tuple[list[dict], str]:
    """Keep EU members, EU27_2020 and the euro area; rename the euro area code to EA."""
    ea_codes = sorted({r["geo"] for r in raw if EA_CODE.match(r["geo"])})
    if not ea_codes:
        raise ValidationError("No euro area aggregate (EAnn) in the response.")
    ea = ea_codes[-1]  # the largest composition is the current one
    keep = set(es.EU_MEMBERS) | {"EU27_2020", ea}
    out = [{"geo": "EA" if r["geo"] == ea else r["geo"], "age": r["age"], "period": r["period"],
            "value": r["value"], "status": r["status"]} for r in raw if r["geo"] in keep]
    out.sort(key=lambda r: (r["geo"], r["age"], r["period"]))
    return out, ea


def series(data: list[dict], geo: str, age: str = "TOTAL") -> list[dict]:
    return [r for r in data if r["geo"] == geo and r["age"] == age]


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    for g in ("BG", "EA", "EU27_2020"):
        if not series(data, g):
            raise ValidationError(f"No 15-74 data for {g}.")
    if not series(data, "BG", "Y_LT25"):
        raise ValidationError("No under-25 data for BG.")
    for r in data:
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible value {r}.")
    bg = series(data, "BG")
    y, m = map(int, bg[-1]["period"].split("-"))
    age = (today - date(y, m, 1)).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG month {bg[-1]['period']} is {age} days old.")
    notes = []
    stored = {(o["geo"], o["age"], o["period"]) for o in old}
    for g in ("BG", "EA", "EU27_2020"):
        s = series(data, g)
        recent = {r["period"] for r in s[-3:]}
        for a, b in zip(s, s[1:]):
            if abs(b["value"] - a["value"]) <= MAX_JUMP:
                continue
            msg = f"{g} moved {a['value']} -> {b['value']} ({a['period']} -> {b['period']})."
            is_new = (g, "TOTAL", b["period"]) not in stored if old else b["period"] in recent
            if is_new:
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {(r["geo"], r["age"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["age"], o["period"]))
        if n is None:
            if o["geo"] in ("BG", "EA", "EU27_2020"):
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9:
            if diff > MAX_REVISION and o["geo"] == "BG":
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            if o["geo"] in ("BG", "EA", "EU27_2020"):
                notes.append(f"Revised {o['geo']} {o['age']} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data, ea = select(es.rows(doc))
    notes = validate(data, es.load_csv(CSV_PATH), now.date())
    es.write_csv(CSV_PATH, data, FIELDS)
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "Seasonally adjusted (SA), both sexes (T), % of the labour force (PC_ACT); "
                  "ages 15-74 (TOTAL) and under 25 (Y_LT25)",
        "euro_area_code": ea,
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = series(data, "BG")
    notes.append(f"BG 15-74: {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']}. "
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
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
