"""Fetch GDP per person in purchasing power standards (PPS) from Eurostat, validate, store.

Sources:
1. Eurostat prc_ppp_ind (Purchasing power parities, price level indices and real
   expenditures for ESA 2010 aggregates), na_item VI_PPS_EU27_2020_HAB: volume index of
   real expenditure per person in PPS, EU27_2020 = 100. Two aggregates (ppp_cat):
     GDP  gross domestic product
     A01  actual individual consumption (AIC), the goods and services households use
   This is the series behind Eurostat's table tec00114. All 27 EU members.
2. Eurostat nama_10_pc (Main GDP aggregates per capita), na_item B1GQ, for Bulgaria and
   the EU: CP_EUR_HAB (current prices, euros per person) and CP_PPS_EU27_2020_HAB
   (current prices, PPS per person). Used to show the same comparison in money terms.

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

DATA_DIR = ROOT / "data" / "gdp"
INDEX_CSV = DATA_DIR / "gdp_aic_pps_index.csv"
MONEY_CSV = DATA_DIR / "gdp_per_person.csv"
META_PATH = DATA_DIR / "meta.json"
INDEX_DATASET = "prc_ppp_ind"
MONEY_DATASET = "nama_10_pc"
INDEX_PARAMS = ([("na_item", "VI_PPS_EU27_2020_HAB"), ("ppp_cat", "GDP"), ("ppp_cat", "A01")]
                + [("geo", g) for g in es.EU_MEMBERS + ["EU27_2020"]]
                + [("sinceTimePeriod", "2000"), ("lang", "EN")])
MONEY_PARAMS = [("na_item", "B1GQ"), ("unit", "CP_EUR_HAB"), ("unit", "CP_PPS_EU27_2020_HAB"),
                ("geo", "BG"), ("geo", "EU27_2020"), ("sinceTimePeriod", "2000"), ("lang", "EN")]
INDEX_FIELDS = ["geo", "ppp_cat", "period", "value", "status"]
MONEY_FIELDS = ["geo", "unit", "period", "value", "status"]

INDEX_RANGE = (10.0, 400.0)
MAX_JUMP = 8.0            # index points, year on year, new years only (BG)
MAX_REVISION = 5.0        # index points, change to a stored BG value
MAX_STALENESS_YEARS = 3


class ValidationError(Exception):
    pass


def select_index(raw: list[dict]) -> list[dict]:
    keep = set(es.EU_MEMBERS) | {"EU27_2020"}
    out = [{"geo": r["geo"], "ppp_cat": r["ppp_cat"], "period": r["period"], "value": r["value"],
            "status": r["status"]} for r in raw if r["geo"] in keep and r["ppp_cat"] in ("GDP", "A01")]
    out.sort(key=lambda r: (r["geo"], r["ppp_cat"], r["period"]))
    return out


def select_money(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "unit": r["unit"], "period": r["period"], "value": r["value"],
            "status": r["status"]} for r in raw if r["geo"] in ("BG", "EU27_2020")]
    out.sort(key=lambda r: (r["geo"], r["unit"], r["period"]))
    return out


def series(data: list[dict], geo: str, key: str, code: str) -> list[dict]:
    return [r for r in data if r["geo"] == geo and r[key] == code]


def validate(index: list[dict], money: list[dict], old_index: list[dict], today: date) -> list[str]:
    for cat in ("GDP", "A01"):
        if not series(index, "BG", "ppp_cat", cat):
            raise ValidationError(f"No BG index for {cat}.")
    for r in index:
        if not INDEX_RANGE[0] <= r["value"] <= INDEX_RANGE[1]:
            raise ValidationError(f"Implausible index value {r}.")
    eu = series(index, "EU27_2020", "ppp_cat", "GDP")
    if eu and any(abs(r["value"] - 100) > 1e-6 for r in eu):
        raise ValidationError("EU27_2020 is not 100 in the GDP index; the base may have changed.")
    bg = series(index, "BG", "ppp_cat", "GDP")
    if today.year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG GDP index is for {bg[-1]['period']}.")
    for g in ("BG", "EU27_2020"):
        for u in ("CP_EUR_HAB", "CP_PPS_EU27_2020_HAB"):
            s = series(money, g, "unit", u)
            if not s:
                raise ValidationError(f"No {u} for {g}.")
            if not 1_000 <= s[-1]["value"] <= 200_000:
                raise ValidationError(f"Implausible GDP per person {s[-1]}.")
    notes = []
    stored = {(o["geo"], o["ppp_cat"], o["period"]) for o in old_index}
    for a, b in zip(bg, bg[1:]):
        if abs(b["value"] - a["value"]) <= MAX_JUMP:
            continue
        msg = f"BG GDP index moved {a['value']} -> {b['value']} ({a['period']} -> {b['period']})."
        if old_index and ("BG", "GDP", b["period"]) not in stored:
            raise ValidationError(msg)
        if not old_index:
            notes.append("CHECK: " + msg)
    new = {(r["geo"], r["ppp_cat"], r["period"]): r for r in index}
    for o in old_index:
        n = new.get((o["geo"], o["ppp_cat"], o["period"]))
        if n is None:
            if o["geo"] == "BG":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9 and o["geo"] == "BG":
            if diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {o['ppp_cat']} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(index_doc: dict, money_doc: dict, queries: tuple[str, str], now: datetime) -> list[str]:
    index = select_index(es.rows(index_doc))
    money = select_money(es.rows(money_doc))
    notes = validate(index, money, es.load_csv(INDEX_CSV), now.date())
    es.write_csv(INDEX_CSV, index, INDEX_FIELDS)
    es.write_csv(MONEY_CSV, money, MONEY_FIELDS)
    meta = {
        "institution": "Eurostat",
        "index": {"dataset": INDEX_DATASET, "dataset_label": index_doc.get("label", ""),
                  "series": "VI_PPS_EU27_2020_HAB, ppp_cat GDP and A01",
                  "eurostat_updated": index_doc.get("updated", ""), "query_url": queries[0]},
        "money": {"dataset": MONEY_DATASET, "dataset_label": money_doc.get("label", ""),
                  "series": "B1GQ, CP_EUR_HAB and CP_PPS_EU27_2020_HAB",
                  "eurostat_updated": money_doc.get("updated", ""), "query_url": queries[1]},
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = series(index, "BG", "ppp_cat", "GDP")
    aic = series(index, "BG", "ppp_cat", "A01")
    eur = series(money, "BG", "unit", "CP_EUR_HAB")
    notes.append(f"BG GDP index {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']} "
                 f"({bg[-1]['status'] or 'no flag'}); AIC latest {aic[-1]['period']} {aic[-1]['value']}; "
                 f"EUR per person latest {eur[-1]['period']} {eur[-1]['value']}. "
                 f"Countries: {len({r['geo'] for r in index})}.")
    return notes


def main() -> int:
    queries = (es.url(INDEX_DATASET, INDEX_PARAMS), es.url(MONEY_DATASET, MONEY_PARAMS))
    try:
        docs = [es.download(q) for q in queries]
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURLs: {queries}", file=sys.stderr)
        return 1
    try:
        notes = run(docs[0], docs[1], queries, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        for d in docs:
            print("Dimensions:", {k: list(d["dimension"][k]["category"]["index"])[:12] for k in d.get("id", [])},
                  file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
