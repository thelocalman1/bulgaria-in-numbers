"""Fetch house price indices from Eurostat, validate, store.

Source: Eurostat prc_hpi_q (House price index, quarterly data), compiled for Bulgaria by the
National Statistical Institute. All EU countries, the EU (EU27_2020) and the euro area (EA20).
- purchase TOTAL (all dwellings), DW_NEW (newly built) and DW_EXST (existing dwellings)
- unit RCH_A (change on the same quarter a year earlier, %), RCH_Q (change on the previous
  quarter, %) and I15_Q (index 2015 = 100)
Eurostat marks the newest quarter of some countries "p" (provisional). That is a regular
first release, not a flash estimate, so it is kept and labeled on the page.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "house-prices"
CSV_PATH = DATA_DIR / "house_price_index.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "prc_hpi_q"
GEOS = es.EU_MEMBERS + ["EU27_2020", "EA20"]
SINCE = "2010-Q1"
UNITS = ("RCH_A", "RCH_Q", "I15_Q")
PURCHASES = ("TOTAL", "DW_NEW", "DW_EXST")
PARAMS = ([("sinceTimePeriod", SINCE)] + [("unit", u) for u in UNITS]
          + [("purchase", p) for p in PURCHASES] + [("geo", g) for g in GEOS] + [("lang", "EN")])
FIELDS = ["geo", "purchase", "unit", "period", "value", "status"]

ANNUAL_RANGE = (-50.0, 100.0)     # % change on a year or quarter earlier, any country (DK new dwellings +84.5% in 2013)
INDEX_RANGE = (20.0, 600.0)       # 2015 = 100
MAX_BG_JUMP = 15.0                # pp change in BG's yearly rate from one quarter to the next (new quarters)
MAX_REVISION = 3.0                # pp, change to a stored BG yearly rate
MAX_STALENESS_DAYS = 300          # newest BG quarter (quarter start) may be at most this old


class ValidationError(Exception):
    pass


def quarter_start(p: str) -> date:
    y, q = p.split("-Q")
    return date(int(y), 3 * int(q) - 2, 1)


def series(rows: list[dict], geo: str, unit: str, purchase: str = "TOTAL") -> list[dict]:
    return [r for r in rows if r["geo"] == geo and r["unit"] == unit and r["purchase"] == purchase]


def validate(rows: list[dict], old: list[dict], today: date) -> list[str]:
    for g in ("BG", "EU27_2020"):
        for u in ("RCH_A", "I15_Q"):
            if not series(rows, g, u):
                raise ValidationError(f"No {u} series for {g}.")
    for r in rows:
        lo, hi = INDEX_RANGE if r["unit"] == "I15_Q" else ANNUAL_RANGE
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"Value outside {lo}..{hi}: {r}.")
    bg = series(rows, "BG", "RCH_A")
    if (today - quarter_start(bg[-1]["period"])).days > MAX_STALENESS_DAYS:
        raise ValidationError(f"Newest BG quarter is {bg[-1]['period']}.")
    stored = {(o["geo"], o["purchase"], o["unit"], o["period"]): o for o in old}
    notes = []
    for a, b in zip(bg, bg[1:]):
        if (b["geo"], b["purchase"], b["unit"], b["period"]) in stored:
            continue
        if abs(b["value"] - a["value"]) > MAX_BG_JUMP:
            raise ValidationError(f"BG yearly rate jumped {a['value']} -> {b['value']} in {b['period']}.")
    new = {(r["geo"], r["purchase"], r["unit"], r["period"]): r for r in rows}
    for k, o in stored.items():
        if o["geo"] != "BG" or o["unit"] != "RCH_A":
            continue
        n = new.get(k)
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        d = abs(n["value"] - o["value"])
        if d > 1e-9:
            if d > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {o['purchase']} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def main() -> int:
    now = datetime.now(timezone.utc)
    u = es.url(DATASET, PARAMS)
    try:
        doc = es.download(u)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {u}", file=sys.stderr)
        return 1
    try:
        rows = sorted(({k: r[k] for k in FIELDS} for r in es.rows(doc)
                       if r["geo"] in GEOS and r["unit"] in UNITS and r["purchase"] in PURCHASES),
                      key=lambda r: (r["geo"], r["purchase"], r["unit"], r["period"]))
        notes = validate(rows, es.load_csv(CSV_PATH), now.date())
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    es.write_csv(CSV_PATH, rows, FIELDS)
    meta = {"institution": "Eurostat", "dataset": DATASET, "dataset_label": doc.get("label", ""),
            "series": "House price index, all dwellings (TOTAL), new dwellings (DW_NEW) and existing "
                      "dwellings (DW_EXST): annual rate of change (RCH_A), quarterly rate of change "
                      "(RCH_Q) and index 2015 = 100 (I15_Q)",
            "eurostat_updated": doc.get("updated", ""), "query_url": u,
            "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = series(rows, "BG", "RCH_A")[-1]
    print(f"BG house prices {bg['period']}: {bg['value']}% on a year earlier {bg['status']}")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
