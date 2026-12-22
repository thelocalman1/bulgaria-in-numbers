"""Fetch poverty and living-standards figures from Eurostat (EU-SILC), validate, store.

Source: Eurostat, EU statistics on income and living conditions (EU-SILC), carried out in
Bulgaria by the National Statistical Institute. One row per indicator, country and survey year.
Indicators (dataset: fixed dimensions):
- poverty      ilc_li02: at-risk-of-poverty rate, below 60% of median income (B_60), %, all ages
- poverty_child, poverty_65  the same for people under 18 and aged 65 or over
- arope        ilc_peps01n: at risk of poverty or social exclusion, %
- deprivation  ilc_mdsd11: severe material and social deprivation rate, %
- gini         ilc_di12: Gini coefficient of disposable income (0 to 100)
- s80s20       ilc_di11: income quintile share ratio S80/S20
- cold_home    ilc_mdes01: share of people who cannot keep their home adequately warm, %
- meal         ilc_mdes03: share of people who cannot afford a meal with meat, chicken, fish or a
               vegetarian equivalent every second day, %
- threshold_single, threshold_family  ilc_li01: poverty line in euros a year for one adult,
               and for two adults with two children under 14 (Bulgaria only)
- median_income  ilc_di03: median equivalised net income, euros a year (Bulgaria and the EU)
The survey year is the year the survey is carried out; incomes refer to the year before.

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

DATA_DIR = ROOT / "data" / "poverty"
CSV_PATH = DATA_DIR / "poverty_living_standards.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
SINCE = "2007"
FIELDS = ["indicator", "geo", "period", "value", "status"]

# indicator -> (dataset, filters, all EU countries?, allowed range)
SPECS = {
    "poverty": ("ilc_li02", {"rskpovth": "B_60", "unit": "PC", "sex": "T", "age": "TOTAL", "statinfo": "MED_EI"}, True, (3, 45)),
    "poverty_child": ("ilc_li02", {"rskpovth": "B_60", "unit": "PC", "sex": "T", "age": "Y_LT18", "statinfo": "MED_EI"}, True, (3, 50)),
    "poverty_65": ("ilc_li02", {"rskpovth": "B_60", "unit": "PC", "sex": "T", "age": "Y_GE65", "statinfo": "MED_EI"}, True, (3, 70)),
    "arope": ("ilc_peps01n", {"unit": "PC", "sex": "T", "age": "TOTAL"}, True, (5, 65)),
    "deprivation": ("ilc_mdsd11", {"unit": "PC", "sex": "T", "age": "TOTAL"}, True, (0, 60)),
    "gini": ("ilc_di12", {"age": "TOTAL", "statinfo": "GINI_HND"}, True, (15, 50)),
    "s80s20": ("ilc_di11", {"unit": "RAT", "sex": "T", "age": "TOTAL"}, True, (2, 12)),
    "cold_home": ("ilc_mdes01", {"unit": "PC", "hhcomp": "TOTAL", "rskpovth": "TOTAL"}, True, (0, 80)),
    "meal": ("ilc_mdes03", {"unit": "PC", "hhcomp": "TOTAL", "rskpovth": "TOTAL"}, True, (0, 80)),
    "threshold_single": ("ilc_li01", {"unit": "EUR", "hhcomp": "A1", "statinfo": "MED_EI"}, False, (500, 40000)),
    "threshold_family": ("ilc_li01", {"unit": "EUR", "hhcomp": "A2_CH2_LT14", "statinfo": "MED_EI"}, False, (1000, 90000)),
    "median_income": ("ilc_di03", {"unit": "EUR", "statinfo": "MED_EI", "sex": "T", "age": "TOTAL"}, None, (500, 60000)),
}
# The poverty line is 60% of the median; ilc_li01 lists it under one of these codes.
THRESHOLD_CODES = ("B_60", "A_60")
MAX_STALENESS_YEARS = 3
MAX_REVISION = {"gini": 2.0, "s80s20": 0.5}   # other percentages: 3 points; euros: 10%
MAX_REVISION_PC = 3.0


class ValidationError(Exception):
    pass


def geos_for(all_eu) -> list[str]:
    return GEOS if all_eu else (["BG", "EU27_2020"] if all_eu is None else ["BG"])


def params(name: str) -> list[tuple[str, str]]:
    ds, flt, all_eu, _ = SPECS[name]
    p = [(k, v) for k, v in flt.items()] + [("sinceTimePeriod", SINCE)]
    if ds == "ilc_li01":
        p += [("rskpovth", c) for c in THRESHOLD_CODES]
    return p + [("geo", g) for g in geos_for(all_eu)] + [("lang", "EN")]


def pick(name: str, raw: list[dict]) -> list[dict]:
    ds, flt, all_eu, _ = SPECS[name]
    keep = [r for r in raw if all(r.get(k) == v for k, v in flt.items()) and r["geo"] in geos_for(all_eu)]
    if ds == "ilc_li01":
        for c in THRESHOLD_CODES:
            sub = [r for r in keep if r.get("rskpovth") == c]
            if sub:
                keep = sub
                break
    return sorted(({"indicator": name, "geo": r["geo"], "period": r["period"], "value": r["value"],
                    "status": r["status"]} for r in keep), key=lambda r: (r["geo"], r["period"]))


def validate(rows: list[dict], old: list[dict], year: int) -> list[str]:
    for name, (_ds, _f, all_eu, (lo, hi)) in SPECS.items():
        sub = [r for r in rows if r["indicator"] == name]
        bg = [r for r in sub if r["geo"] == "BG"]
        if not bg:
            raise ValidationError(f"No Bulgarian figure for {name}.")
        if all_eu is not False and not [r for r in sub if r["geo"] == "EU27_2020"]:
            raise ValidationError(f"No EU figure for {name}.")
        for r in sub:
            if not lo <= r["value"] <= hi:
                raise ValidationError(f"{name} outside {lo}..{hi}: {r}.")
        if year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
            raise ValidationError(f"Newest BG {name} is for {bg[-1]['period']}.")
    new = {(r["indicator"], r["geo"], r["period"]): r for r in rows}
    notes = []
    for o in old:
        if o["geo"] != "BG":
            continue
        n = new.get((o["indicator"], o["geo"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        d = abs(n["value"] - o["value"])
        if d < 1e-9:
            continue
        limit = (abs(o["value"]) * 0.10 if o["indicator"].startswith(("threshold", "median"))
                 else MAX_REVISION.get(o["indicator"], MAX_REVISION_PC))
        if d > limit:
            raise ValidationError(f"Large revision {o} -> {n['value']}.")
        notes.append(f"Revised BG {o['indicator']} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def main() -> int:
    now = datetime.now(timezone.utc)
    docs, urls, rows = {}, {}, []
    try:
        for name, (ds, *_rest) in SPECS.items():
            urls[name] = es.url(ds, params(name))
            docs[name] = es.download(urls[name])
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {urls.get(name)}", file=sys.stderr)
        return 1
    try:
        for name, doc in docs.items():
            rows += pick(name, es.rows(doc))
        old = []
        if CSV_PATH.exists():
            import csv
            with CSV_PATH.open(newline="") as f:
                old = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
        notes = validate(rows, old, now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    es.write_csv(CSV_PATH, rows, FIELDS)
    meta = {"institution": "Eurostat",
            "datasets": {name: {"dataset": SPECS[name][0], "dataset_label": d.get("label", ""),
                                "eurostat_updated": d.get("updated", ""), "query_url": urls[name]}
                         for name, d in docs.items()},
            "eurostat_updated": max(d.get("updated", "") for d in docs.values()),
            "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = [r for r in rows if r["indicator"] == "poverty" and r["geo"] == "BG"][-1]
    print(f"BG at-risk-of-poverty rate {bg['period']}: {bg['value']}%")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
