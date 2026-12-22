"""Fetch figures for Bulgaria's 28 provinces and six regions from Eurostat, validate, store.

Bulgaria's 28 provinces (oblasti) are Eurostat's NUTS 3 regions BG311 to BG425; the six
planning regions are NUTS 2 (BG31 to BG42). Sources:
1. demo_r_pjanaggr3: population on 1 January by NUTS 3 region (sex T, age TOTAL).
2. demo_r_gind3: population change by NUTS 3 region: crude rates of total change (GROWRT),
   natural change (NATGROWRT) and net migration plus statistical adjustment (CNMIGRATRT),
   per 1,000 people.
3. nama_10r_3gdp: GDP at current market prices by NUTS 3 region, in euros per inhabitant
   (EUR_HAB), in purchasing power standards per inhabitant (PPS_EU27_2020_HAB) and in PPS per
   inhabitant as a percentage of the EU average (PPS_HAB_EU27_2020).
4. lfst_r_lfu3rt: unemployment rate by NUTS 2 region, age 15 to 74 (Labour Force Survey).
5. lfst_r_lfe2emprt: employment rate by NUTS 2 region, age 20 to 64 (Labour Force Survey).
Eurostat does not publish the Labour Force Survey rates for NUTS 3 regions.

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

DATA_DIR = ROOT / "data" / "regions"
POP_CSV = DATA_DIR / "province_population.csv"
CHANGE_CSV = DATA_DIR / "province_population_change.csv"
GDP_CSV = DATA_DIR / "province_gdp.csv"
LABOUR_CSV = DATA_DIR / "region_labour.csv"
META_PATH = DATA_DIR / "meta.json"

# NUTS 2024 codes. Names come from Eurostat's labels; these lists fix which codes we expect.
PROVINCES = ["BG311", "BG312", "BG313", "BG314", "BG315", "BG321", "BG322", "BG323", "BG324",
             "BG325", "BG331", "BG332", "BG333", "BG334", "BG341", "BG342", "BG343", "BG344",
             "BG411", "BG412", "BG413", "BG414", "BG415", "BG421", "BG422", "BG423", "BG424",
             "BG425"]
REGIONS = ["BG31", "BG32", "BG33", "BG34", "BG41", "BG42"]

POP_DS, CHANGE_DS, GDP_DS = "demo_r_pjanaggr3", "demo_r_gind3", "nama_10r_3gdp"
UNEMP_DS, EMP_DS = "lfst_r_lfu3rt", "lfst_r_lfe2emprt"
CHANGE_CODES = ["GROWRT", "NATGROWRT", "CNMIGRATRT"]
GDP_UNITS = ["EUR_HAB", "PPS_EU27_2020_HAB", "PPS_HAB_EU27_2020"]

P3 = [("geo", g) for g in PROVINCES + ["BG"]]
P2 = [("geo", g) for g in REGIONS + ["BG", "EU27_2020"]]
QUERIES = {
    "population": (POP_DS, [("sex", "T"), ("age", "TOTAL"), ("sinceTimePeriod", "2000")] + P3),
    # From 2005: the 2001 census correction put rates near -120 per 1,000 in some provinces.
    "change": (CHANGE_DS, [("indic_de", c) for c in CHANGE_CODES] + [("sinceTimePeriod", "2005")] + P3),
    "gdp": (GDP_DS, [("unit", u) for u in GDP_UNITS] + [("sinceTimePeriod", "2000")] + P3),
    "unemployment": (UNEMP_DS, [("sex", "T"), ("age", "Y15-74"), ("isced11", "TOTAL"), ("unit", "PC"),
                                ("sinceTimePeriod", "2005")] + P2),
    "employment": (EMP_DS, [("sex", "T"), ("age", "Y20-64"), ("unit", "PC"),
                            ("sinceTimePeriod", "2005")] + P2),
}

POP_RANGE = (20_000, 2_000_000)       # one province
POP_SUM_TOLERANCE = 0.01              # provinces must add up to the national total within 1%
RATE_RANGE = (-150.0, 150.0)          # per 1,000; census corrections reach -120 (2001) and -75 (2021)
GDP_PCT_RANGE = (10.0, 250.0)         # PPS per person, % of EU average
GDP_EUR_RANGE = (1_000.0, 100_000.0)
LABOUR_RANGE = (0.0, 100.0)
MAX_POP_REVISION = 0.03               # 3% change to a stored province population
MAX_GDP_REVISION = 0.15               # 15% change to a stored GDP per person figure
MAX_POP_AGE_YEARS = 2                 # newest population year at most two years behind today
MAX_GDP_AGE_YEARS = 4
MAX_LABOUR_AGE_YEARS = 3

POP_FIELDS = ["geo", "period", "value", "status"]
CHANGE_FIELDS = ["geo", "indic_de", "period", "value", "status"]
GDP_FIELDS = ["geo", "unit", "period", "value", "status"]
LABOUR_FIELDS = ["geo", "indicator", "period", "value", "status"]


class ValidationError(Exception):
    pass


def labels(doc: dict) -> dict[str, str]:
    return dict(doc["dimension"]["geo"]["category"]["label"])


def tidy(raw: list[dict], extra: str | None = None, rename: str | None = None) -> list[dict]:
    out = []
    for r in raw:
        if r["status"] == "c":   # confidential: no value to show
            continue
        row = {"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
        if extra:
            row[rename or extra] = r[extra]
        out.append(row)
    key = rename or extra
    return sorted(out, key=lambda r: (r["geo"], r.get(key, ""), r["period"]))


def labour_rows(unemp: list[dict], emp: list[dict]) -> list[dict]:
    rows = [{**r, "indicator": "unemployment_rate"} for r in tidy(unemp)]
    rows += [{**r, "indicator": "employment_rate"} for r in tidy(emp)]
    return sorted(rows, key=lambda r: (r["geo"], r["indicator"], r["period"]))


def latest_year(rows: list[dict], **match) -> str:
    ys = [r["period"] for r in rows if all(r.get(k) == v for k, v in match.items())]
    if not ys:
        raise ValidationError(f"No rows for {match}.")
    return max(ys)


def complete_year(rows: list[dict], geos: list[str], **match) -> str:
    """The newest year in which every geo in geos has a value."""
    have: dict[str, set] = {}
    for r in rows:
        if all(r.get(k) == v for k, v in match.items()):
            have.setdefault(r["period"], set()).add(r["geo"])
    full = [y for y, g in have.items() if set(geos) <= g]
    if not full:
        raise ValidationError(f"No year with all of {len(geos)} areas for {match}.")
    return max(full)


def _check_revisions(new: list[dict], old: list[dict], keys: tuple, limit: float, what: str) -> list[str]:
    notes = []
    stored = {tuple(o[k] for k in keys): o for o in old}
    fresh = {tuple(r[k] for k in keys): r for r in new}
    for key, o in stored.items():
        n = fresh.get(key)
        if n is None:
            notes.append(f"Dropped by Eurostat: {what} {o}")
            continue
        if o["value"] and abs(n["value"] / o["value"] - 1) > limit:
            raise ValidationError(f"Large revision to {what} {o} -> {n['value']}.")
        if abs(n["value"] - o["value"]) > 1e-9:
            notes.append(f"Revised {what} {key}: {o['value']} -> {n['value']}")
    return notes


def validate(pop, change, gdp, labour, old: dict, year: int) -> list[str]:
    py = complete_year(pop, PROVINCES)
    if year - int(py) > MAX_POP_AGE_YEARS:
        raise ValidationError(f"Newest complete province population year {py} is too old.")
    for r in pop:
        if r["geo"] != "BG" and not POP_RANGE[0] <= r["value"] <= POP_RANGE[1]:
            raise ValidationError(f"Province population outside {POP_RANGE}: {r}.")
    total = next((r["value"] for r in pop if r["geo"] == "BG" and r["period"] == py), None)
    if total is None:
        raise ValidationError(f"No national population for {py}.")
    s = sum(r["value"] for r in pop if r["geo"] in PROVINCES and r["period"] == py)
    if abs(s / total - 1) > POP_SUM_TOLERANCE:
        raise ValidationError(f"Provinces add up to {s:.0f}, national total {total:.0f} in {py}.")
    complete_year(change, PROVINCES, indic_de="GROWRT")
    for r in change:
        if not RATE_RANGE[0] <= r["value"] <= RATE_RANGE[1]:
            raise ValidationError(f"Population change rate outside {RATE_RANGE}: {r}.")
    gy = complete_year(gdp, PROVINCES, unit="PPS_HAB_EU27_2020")
    if year - int(gy) > MAX_GDP_AGE_YEARS:
        raise ValidationError(f"Newest complete province GDP year {gy} is too old.")
    for r in gdp:
        rng = GDP_PCT_RANGE if r["unit"] == "PPS_HAB_EU27_2020" else GDP_EUR_RANGE
        if not rng[0] <= r["value"] <= rng[1]:
            raise ValidationError(f"GDP per person outside {rng}: {r}.")
    for ind in ("unemployment_rate", "employment_rate"):
        ly = complete_year(labour, REGIONS, indicator=ind)
        if year - int(ly) > MAX_LABOUR_AGE_YEARS:
            raise ValidationError(f"Newest complete {ind} year {ly} is too old.")
    for r in labour:
        if not LABOUR_RANGE[0] <= r["value"] <= LABOUR_RANGE[1]:
            raise ValidationError(f"Labour rate outside {LABOUR_RANGE}: {r}.")
    notes = []
    notes += _check_revisions(pop, old.get("pop", []), ("geo", "period"), MAX_POP_REVISION, "population")
    notes += _check_revisions([r for r in gdp if r["unit"] == "PPS_HAB_EU27_2020"],
                              [o for o in old.get("gdp", []) if o["unit"] == "PPS_HAB_EU27_2020"],
                              ("geo", "unit", "period"), MAX_GDP_REVISION, "GDP")
    return notes


def main() -> int:
    now = datetime.now(timezone.utc)
    docs, urls = {}, {}
    for name, (ds, params) in QUERIES.items():
        u = es.url(ds, params + [("lang", "EN")])
        urls[name] = u
        try:
            docs[name] = es.download(u)
        except Exception as e:  # noqa: BLE001
            print(f"FETCH FAILED: {e}\nURL: {u}", file=sys.stderr)
            return 1
    try:
        pop = tidy(es.rows(docs["population"]))
        change = tidy(es.rows(docs["change"]), "indic_de")
        gdp = tidy(es.rows(docs["gdp"]), "unit")
        labour = labour_rows(es.rows(docs["unemployment"]), es.rows(docs["employment"]))
        old = {"pop": es.load_csv(POP_CSV), "gdp": es.load_csv(GDP_CSV)}
        notes = validate(pop, change, gdp, labour, old, now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        for name, doc in docs.items():
            print(name, {k: list(doc["dimension"][k]["category"]["index"])[:12]
                         for k in doc.get("id", [])}, file=sys.stderr)
        return 2
    es.write_csv(POP_CSV, pop, POP_FIELDS)
    es.write_csv(CHANGE_CSV, change, CHANGE_FIELDS)
    es.write_csv(GDP_CSV, gdp, GDP_FIELDS)
    es.write_csv(LABOUR_CSV, labour, LABOUR_FIELDS)
    names = {**labels(docs["population"]), **labels(docs["unemployment"])}
    meta = {
        "institution": "Eurostat",
        "retrieved": now.strftime("%Y-%m-%d"),
        "names": {g: names.get(g, g) for g in PROVINCES + REGIONS + ["BG", "EU27_2020"]},
        "datasets": {
            name: {"dataset": QUERIES[name][0], "dataset_label": doc.get("label", ""),
                   "eurostat_updated": doc.get("updated", ""), "query_url": urls[name]}
            for name, doc in docs.items()},
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    print(f"Population {complete_year(pop, PROVINCES)}, change {complete_year(change, PROVINCES, indic_de='GROWRT')}, "
          f"GDP {complete_year(gdp, PROVINCES, unit='PPS_HAB_EU27_2020')}, "
          f"unemployment {complete_year(labour, REGIONS, indicator='unemployment_rate')}, "
          f"employment {complete_year(labour, REGIONS, indicator='employment_rate')}.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
