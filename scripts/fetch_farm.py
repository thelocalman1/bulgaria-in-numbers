"""Fetch agricultural income and output from Eurostat's economic accounts, validate, store.

Sources:
1. Eurostat aact_eaa06 (Economic accounts for agriculture, agricultural income indicators),
   indic_agr IND_A (Indicator A: index of the real income of factors in agriculture per annual
   work unit, which Eurostat's news releases call agricultural labour productivity), units I15
   (2015 = 100) and I_N_1 (previous year = 100). All EU countries and the EU.
2. Eurostat aact_eaa01 (values at current prices), Bulgaria and the EU, indic_agr PRD_BP
   (production value at basic price), unit MIO_EUR, items AM180000 (output of the agricultural
   industry), AM260000 (gross value added at basic prices) and AM320000 (factor income).

Each December Eurostat publishes a first estimate for the current year (status "e"); it is
revised in spring and again in autumn of the next year.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "farm"
IND_CSV = DATA_DIR / "farm_income_per_worker.csv"
VAL_CSV = DATA_DIR / "farm_accounts_values.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
SINCE = "2005"
IND_DS, VAL_DS = "aact_eaa06", "aact_eaa01"
IND_PARAMS = ([("indic_agr", "IND_A"), ("unit", "I15"), ("unit", "I_N_1"), ("sinceTimePeriod", SINCE)]
              + [("geo", g) for g in GEOS] + [("lang", "EN")])
ITEMS = {"AM180000": "output", "AM260000": "gva", "AM320000": "factor_income"}
VAL_PARAMS = ([("indic_agr", "PRD_BP"), ("unit", "MIO_EUR"), ("sinceTimePeriod", SINCE),
               ("geo", "BG"), ("geo", "EU27_2020")] + [("am_item", i) for i in ITEMS] + [("lang", "EN")])
IND_FIELDS = ["geo", "unit", "period", "value", "status"]
VAL_FIELDS = ["geo", "item", "period", "value", "status"]

INDEX_RANGE = (5.0, 1000.0)       # I15
CHANGE_RANGE = (20.0, 400.0)      # I_N_1
BG_OUTPUT_RANGE = (1_000.0, 30_000.0)   # million euro
MAX_STALENESS_YEARS = 2
MAX_REVISION = 40.0               # index points (2015 = 100), change to a stored BG value


class ValidationError(Exception):
    pass


def validate(ind: list[dict], val: list[dict], old: list[dict], year: int) -> list[str]:
    for g in ("BG", "EU27_2020"):
        for u in ("I15", "I_N_1"):
            if not [r for r in ind if r["geo"] == g and r["unit"] == u]:
                raise ValidationError(f"No {u} index for {g}.")
    for r in ind:
        lo, hi = INDEX_RANGE if r["unit"] == "I15" else CHANGE_RANGE
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"Index outside {lo}..{hi}: {r}.")
    out = [r for r in val if r["geo"] == "BG" and r["item"] == "output"]
    if not out:
        raise ValidationError("No Bulgarian agricultural output.")
    for r in out:
        if not BG_OUTPUT_RANGE[0] <= r["value"] <= BG_OUTPUT_RANGE[1]:
            raise ValidationError(f"BG output outside {BG_OUTPUT_RANGE}: {r}.")
    bg = [r for r in ind if r["geo"] == "BG" and r["unit"] == "I15"]
    if year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG index is for {bg[-1]['period']}.")
    notes = []
    new = {(r["geo"], r["unit"], r["period"]): r for r in ind}
    for o in old:
        if o["geo"] != "BG" or o["unit"] != "I15":
            continue
        n = new.get((o["geo"], o["unit"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9:
            if diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG index {o['period']}: {o['value']} -> {n['value']}")
    return notes


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.10g}" if k == "value" else r[k]) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    iq, vq = es.url(IND_DS, IND_PARAMS), es.url(VAL_DS, VAL_PARAMS)
    try:
        idoc = es.download(iq)
        vdoc = es.download(vq)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURLs: {iq} {vq}", file=sys.stderr)
        return 1
    try:
        ind = sorted(({"geo": r["geo"], "unit": r["unit"], "period": r["period"], "value": r["value"],
                       "status": r["status"]} for r in es.rows(idoc) if r["geo"] in GEOS),
                     key=lambda r: (r["geo"], r["unit"], r["period"]))
        val = sorted(({"geo": r["geo"], "item": ITEMS[r["am_item"]], "period": r["period"],
                       "value": r["value"], "status": r["status"]} for r in es.rows(vdoc)
                      if r["am_item"] in ITEMS),
                     key=lambda r: (r["geo"], r["item"], r["period"]))
        old = []
        if IND_CSV.exists():
            with IND_CSV.open(newline="") as f:
                old = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
        notes = validate(ind, val, old, now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    write(IND_CSV, ind, IND_FIELDS)
    write(VAL_CSV, val, VAL_FIELDS)
    meta = {
        "institution": "Eurostat",
        "index": {"dataset": IND_DS, "dataset_label": idoc.get("label", ""),
                  "series": "Indicator A (IND_A), index 2015 = 100 (I15) and previous year = 100 (I_N_1)",
                  "eurostat_updated": idoc.get("updated", ""), "query_url": iq},
        "values": {"dataset": VAL_DS, "dataset_label": vdoc.get("label", ""),
                   "series": "Production value at basic price (PRD_BP), million euro: output of the "
                             "agricultural industry (AM180000), gross value added (AM260000), "
                             "factor income (AM320000)",
                   "eurostat_updated": vdoc.get("updated", ""), "query_url": vq},
        "eurostat_updated": idoc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = [r for r in ind if r["geo"] == "BG" and r["unit"] == "I_N_1"]
    print(f"BG farm income per worker, latest {bg[-1]['period']}: {bg[-1]['value']} (previous year = 100).")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
