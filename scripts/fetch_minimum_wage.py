"""Fetch monthly minimum wages from Eurostat, check them against the Bulgarian
decrees, store history.

Sources
- Eurostat dataset earn_mw_cur (Monthly minimum wages, bi-annual data), in euros
  (EUR) and purchasing power standards (PPS), for the EU member states. Periods are
  half-years: 2026-S1 is January to June 2026, 2026-S2 is July to December.
- data/minimum-wage/decrees.csv: the amounts set by Council of Ministers decrees,
  with the decree number, State Gazette issue and a news report. This is the only
  hand-kept file on the site. Eurostat publishes a new year only after it starts, so
  the decree file lets the page show a rate that has been adopted but is not in force
  yet. Every decree that Eurostat already covers must match Eurostat within one euro,
  or the run stops.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "minimum-wage"
CSV_PATH = DATA_DIR / "minimum_wage_eurostat.csv"
DECREES = DATA_DIR / "decrees.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "earn_mw_cur"
PARAMS = ([("currency", "EUR"), ("currency", "PPS"), ("sinceTimePeriod", "2008-S1"), ("lang", "EN")]
          + [("geo", g) for g in es.EU_MEMBERS])
FIELDS = ["geo", "currency", "period", "value", "status"]

RANGE = (50, 5000)              # euros or PPS per month
MAX_STEP = 0.30                 # BG change between half-years, new periods only
MAX_REVISION = 0.02             # relative change to a stored BG value
MAX_STALENESS_DAYS = 400        # start of latest BG half-year
DECREE_TOLERANCE = 1.0          # euros, Eurostat vs decree


class ValidationError(Exception):
    pass


def half_start(period: str) -> date:
    return date(int(period[:4]), 1 if period.endswith("S1") else 7, 1)


def half_of(d: date) -> str:
    return f"{d.year}-S{1 if d.month <= 6 else 2}"


def load_decrees(path: Path = DECREES) -> list[dict]:
    with path.open(newline="") as f:
        out = [{**r, "monthly_eur": float(r["monthly_eur"]), "hourly_eur": float(r["hourly_eur"])}
               for r in csv.DictReader(f)]
    for r in out:
        date.fromisoformat(r["effective_from"])
        for k in ("act", "gazette", "source_url"):
            if not r[k].strip():
                raise ValidationError(f"Decree row without {k}: {r}")
    return sorted(out, key=lambda r: r["effective_from"])


def series(data: list[dict], geo: str, currency: str = "EUR") -> list[dict]:
    return sorted((r for r in data if r["geo"] == geo and r["currency"] == currency),
                  key=lambda r: r["period"])


def validate(data: list[dict], old: list[dict], decrees: list[dict], today: date) -> list[str]:
    bg = series(data, "BG")
    if not bg or not series(data, "BG", "PPS"):
        raise ValidationError("No Bulgarian minimum wage in EUR and PPS.")
    if len({r["geo"] for r in data}) < 15:
        raise ValidationError("Fewer than 15 EU countries with a minimum wage.")
    for r in data:
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible value {r}.")
    age = (today - half_start(bg[-1]["period"])).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG half-year {bg[-1]['period']} started {age} days ago.")
    notes = []
    stored = {(o["geo"], o["currency"], o["period"]) for o in old}
    for a, b in zip(bg, bg[1:]):
        step = b["value"] / a["value"] - 1
        if abs(step) > MAX_STEP:
            msg = f"BG minimum wage moved {a['value']} -> {b['value']} ({a['period']} -> {b['period']})."
            if (old and ("BG", "EUR", b["period"]) not in stored) or (not old and b is bg[-1]):
                raise ValidationError(msg)
            if not old:
                notes.append("CHECK: " + msg)
    new = {(r["geo"], r["currency"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["currency"], o["period"]))
        if n is None:
            if o["geo"] == "BG":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        if abs(n["value"] - o["value"]) > 1e-9:
            if o["geo"] == "BG" and o["currency"] == "EUR" and abs(n["value"] / o["value"] - 1) > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            if o["geo"] == "BG":
                notes.append(f"Revised BG {o['currency']} {o['period']}: {o['value']} -> {n['value']}")
    by_p = {r["period"]: r for r in bg}
    for d in decrees:
        r = by_p.get(half_of(date.fromisoformat(d["effective_from"])))
        if r is None:
            notes.append(f"Decree from {d['effective_from']} ({d['monthly_eur']}) not in Eurostat yet.")
        elif abs(r["value"] - d["monthly_eur"]) > DECREE_TOLERANCE:
            raise ValidationError(f"Decree from {d['effective_from']} says {d['monthly_eur']}, "
                                  f"Eurostat {r['period']} says {r['value']}.")
        else:
            notes.append(f"Decree from {d['effective_from']} ({d['monthly_eur']}) matches Eurostat "
                         f"{r['period']} ({r['value']}).")
    return notes


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data = [{"geo": r["geo"], "currency": r["currency"], "period": r["period"], "value": r["value"],
             "status": r["status"]} for r in es.rows(doc) if r["geo"] in es.EU_MEMBERS]
    data.sort(key=lambda r: (r["geo"], r["currency"], r["period"]))
    decrees = load_decrees()
    notes = validate(data, es.load_csv(CSV_PATH), decrees, now.date())
    es.write_csv(CSV_PATH, data, FIELDS)
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "Monthly minimum wage, euros (EUR) and purchasing power standards (PPS), by half-year",
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
        "status_labels": doc.get("extension", {}).get("status", {}).get("label", {}),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = series(data, "BG")
    notes.append(f"BG EUR: {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']} "
                 f"(raw value as sent by Eurostat). Countries: {sorted({r['geo'] for r in data})}.")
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
