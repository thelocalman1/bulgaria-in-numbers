"""Fetch fatal accidents at work by cause from Eurostat, validate, store history.

Source: Eurostat dataset hsw_ph3_06 (Accidents at work by sex, age, severity, NACE Rev. 2
activity and deviation), from the European Statistics on Accidents at Work (ESAW). Bulgaria's
figures come from the National Social Security Institute's register of work accidents.
"Deviation" is the event that went wrong just before the accident. DEV_1 is "deviation due to
electrical problems, explosion, fire", the group that covers blasts at plants.

We keep fatal accidents (severity FAT), both sexes, all ages, for:
  nace_r2  TOTAL (all activities), C (manufacturing)
  unit     NR (number of deaths), RT_INC (deaths per 100,000 workers)
  deviatn  every deviation group and TOTAL
  geo      the 27 EU members and EU27_2020

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "accidents"
CSV_PATH = DATA_DIR / "fatal_accidents_by_cause.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "hsw_ph3_06"
NACE = ["TOTAL", "C"]
UNITS = ["NR", "RT_INC"]
PARAMS = ([("geo", g) for g in es.EU_MEMBERS + ["EU27_2020"]]
          + [("severity", "FAT"), ("sex", "T"), ("age", "TOTAL")]
          + [("nace_r2", n) for n in NACE] + [("unit", u) for u in UNITS]
          + [("lang", "EN")])
FIELDS = ["geo", "nace_r2", "deviation", "unit", "period", "value", "status"]

BG_TOTAL_RANGE = (20, 400)   # fatal accidents at work in Bulgaria in a year, all activities
MAX_STALENESS_YEARS = 5


class ValidationError(Exception):
    pass


def deviation_dim(doc: dict) -> str:
    for d in doc["id"]:
        if d.startswith("devia"):
            return d
    raise ValidationError(f"No deviation dimension in {doc['id']}.")


def select(doc: dict) -> list[dict]:
    dev = deviation_dim(doc)
    keep = set(es.EU_MEMBERS) | {"EU27_2020"}
    out = [{"geo": r["geo"], "nace_r2": r["nace_r2"], "deviation": r[dev], "unit": r["unit"],
            "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in es.rows(doc)
           if r["geo"] in keep and r["nace_r2"] in NACE and r["unit"] in UNITS
           and r.get("severity", "FAT") == "FAT" and r.get("sex", "T") == "T" and r.get("age", "TOTAL") == "TOTAL"]
    out.sort(key=lambda r: (r["geo"], r["nace_r2"], r["deviation"], r["unit"], r["period"]))
    return out


def validate(data: list[dict], now: datetime) -> None:
    tot = [r for r in data if r["geo"] == "BG" and r["nace_r2"] == "TOTAL" and r["deviation"] == "TOTAL"
           and r["unit"] == "NR"]
    if not tot:
        raise ValidationError("No Bulgarian total of fatal accidents.")
    for r in tot:
        if not BG_TOTAL_RANGE[0] <= r["value"] <= BG_TOTAL_RANGE[1]:
            raise ValidationError(f"Implausible BG total {r}.")
    if now.year - int(tot[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG figure is for {tot[-1]['period']}.")
    if not any(r["geo"] == "BG" and r["deviation"] == "DEV_1" for r in data):
        raise ValidationError("No Bulgarian figures for DEV_1 (explosion, fire, electrical).")


def main() -> int:
    query = es.url(DATASET, PARAMS)
    try:
        doc = es.download(query)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {query}", file=sys.stderr)
        return 1
    try:
        data = select(doc)
        validate(data, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        print("Dimensions:", {d: list(doc["dimension"][d]["category"]["index"])[:12] for d in doc.get("id", [])},
              file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc)
    es.write_csv(CSV_PATH, data, FIELDS)
    dev = deviation_dim(doc)
    meta = {
        "institution": "Eurostat, European Statistics on Accidents at Work (ESAW)",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "deviation_labels": doc["dimension"][dev]["category"].get("label", {}),
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for r in data:
        if r["geo"] in ("BG", "EU27_2020") and r["deviation"] in ("TOTAL", "DEV_1"):
            print(r)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
