"""Fetch Bulgaria's population and its yearly change from Eurostat, validate, store history.

Source: Eurostat dataset demo_gind (Population change - demographic balance and crude rates
at national level). Eurostat receives these figures from Bulgaria's National Statistical
Institute (NSI). Population on January 1 of a year (JAN) equals NSI's figure for December 31
of the year before. We keep the 27 EU members and EU27_2020, from 1960 on, for:
  JAN         population on January 1
  LBIRTH      live births            DEATH      deaths
  NATGROW     natural change (births minus deaths)
  CNMIGRAT    net migration plus statistical adjustment
  NATGROWRT   crude rate of natural change, per 1,000 people
  CNMIGRATRT  crude rate of net migration plus adjustment, per 1,000 people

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

DATA_DIR = ROOT / "data" / "population"
CSV_PATH = DATA_DIR / "population_change.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "demo_gind"
INDICATORS = ["JAN", "LBIRTH", "DEATH", "NATGROW", "CNMIGRAT", "NATGROWRT", "CNMIGRATRT"]
PARAMS = ([("indic_de", i) for i in INDICATORS]
          + [("geo", g) for g in es.EU_MEMBERS + ["EU27_2020"]]
          + [("sinceTimePeriod", "1960"), ("lang", "EN")])
FIELDS = ["geo", "indic_de", "period", "value", "status"]

# Validation.
BG_POP_RANGE = (4_000_000, 10_000_000)
MAX_POP_CHANGE = 0.03     # share of the population, year on year, new years only
MAX_REVISION = 0.02       # share of a stored population figure
MAX_STALENESS_YEARS = 2   # latest January 1 figure may be at most this many years old


class ValidationError(Exception):
    pass


def select(raw: list[dict]) -> list[dict]:
    keep = set(es.EU_MEMBERS) | {"EU27_2020"}
    out = [{"geo": r["geo"], "indic_de": r["indic_de"], "period": r["period"], "value": r["value"],
            "status": r["status"]} for r in raw if r["geo"] in keep and r["indic_de"] in INDICATORS]
    out.sort(key=lambda r: (r["geo"], r["indic_de"], r["period"]))
    return out


def series(data: list[dict], geo: str, indic: str) -> list[dict]:
    return [r for r in data if r["geo"] == geo and r["indic_de"] == indic]


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    for ind in ("JAN", "LBIRTH", "DEATH", "NATGROW", "CNMIGRAT", "NATGROWRT"):
        if not series(data, "BG", ind):
            raise ValidationError(f"No BG data for {ind}.")
    pop = series(data, "BG", "JAN")
    for r in pop:
        if not BG_POP_RANGE[0] <= r["value"] <= BG_POP_RANGE[1]:
            raise ValidationError(f"Implausible BG population {r}.")
    if today.year - int(pop[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG population is for January 1, {pop[-1]['period']}.")
    for r in series(data, "BG", "LBIRTH") + series(data, "BG", "DEATH"):
        if not 20_000 <= r["value"] <= 200_000:
            raise ValidationError(f"Implausible BG births or deaths {r}.")
    notes = []
    stored = {(o["geo"], o["indic_de"], o["period"]) for o in old}
    for a, b in zip(pop, pop[1:]):
        change = abs(b["value"] - a["value"]) / a["value"]
        if change <= MAX_POP_CHANGE:
            continue
        msg = f"BG population moved {a['value']:,.0f} -> {b['value']:,.0f} ({a['period']} -> {b['period']})."
        if old and ("BG", "JAN", b["period"]) not in stored:
            raise ValidationError(msg)
        if not old:
            notes.append("CHECK: " + msg)
    new = {(r["geo"], r["indic_de"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["indic_de"], o["period"]))
        if n is None:
            if o["geo"] == "BG" and o["indic_de"] == "JAN":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        if abs(n["value"] - o["value"]) > 1e-9 and o["geo"] == "BG":
            if o["indic_de"] == "JAN" and abs(n["value"] - o["value"]) / o["value"] > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {o['indic_de']} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data = select(es.rows(doc))
    notes = validate(data, es.load_csv(CSV_PATH), now.date())
    es.write_csv(CSV_PATH, data, FIELDS)
    meta = {
        "institution": "Eurostat, from National Statistical Institute data",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": ", ".join(INDICATORS),
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    pop = series(data, "BG", "JAN")
    births = series(data, "BG", "LBIRTH")
    flags = sorted({r["status"] for r in data if r["geo"] == "BG" and r["status"]})
    notes.append(f"BG population: {pop[0]['period']} to {pop[-1]['period']}, latest {pop[-1]['value']:,.0f}. "
                 f"Births to {births[-1]['period']}. BG status flags: {flags}. "
                 f"Countries: {len({r['geo'] for r in data})}.")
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
        print("Dimensions:", {d: list(doc["dimension"][d]["category"]["index"])[:12] for d in doc.get("id", [])},
              file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
