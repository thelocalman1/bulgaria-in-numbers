"""Fetch HICP price index levels by category, validate them, store history.

Feeds the "prices since the euro" page. Bulgaria adopted the euro on January 1, 2026, so
the page compares index levels with December 2025, the last month with the lev. Croatia
adopted the euro on January 1, 2023, so its comparison month is December 2022.

Source: Eurostat dataset prc_hicp_minr (HICP, ECOICOP ver. 2, monthly data). We take the
index level unit (the one whose label starts with "Index", base 2025=100 at the time of
writing), all items (TOTAL) and the 13 top-level spending categories (CP01 to CP13), for
Bulgaria, the euro area (EA, changing composition) and Croatia.

The index unit code is looked up from the dataset itself on every run, so a rebasing does
not silently break the page. A rebasing changes every stored value, which the revision
check below catches and stops on, so a person looks at it before anything is published.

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
from common import ROOT, drop_flash  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "euro-prices"
CSV_PATH = DATA_DIR / "hicp_index.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "prc_hicp_minr"
GEOS = ["BG", "EA", "HR"]
SINCE = "2022-01"
CATEGORY = re.compile(r"^(TOTAL|CP\d\d)$")
FIELDS = ["geo", "coicop", "period", "value", "status"]

# The month before each changeover: index levels are compared with this month.
CHANGEOVER = {"BG": {"adopted": "2026-01-01", "base": "2025-12"},
              "HR": {"adopted": "2023-01-01", "base": "2022-12"}}

RANGE = (20.0, 300.0)       # index level, base year = 100
MAX_MONTHLY_MOVE = 5.0      # % change in the all-items index from one month to the next, new months
MAX_REVISION = 1.0          # % change to a stored index level that was not a flash estimate
MAX_STALENESS_DAYS = 100


class ValidationError(Exception):
    pass


def index_unit(doc: dict) -> tuple[str, str]:
    """Find the index-level unit in a response that was not filtered by unit."""
    cat = doc["dimension"]["unit"]["category"]
    labels = cat.get("label", {})
    found = [(c, labels.get(c, "")) for c in cat["index"] if labels.get(c, "").lower().startswith("index")]
    if not found:
        raise ValidationError(f"No index unit in {DATASET}: units are {labels or list(cat['index'])}.")
    # Prefer the newest base year if there are several (I25 over I15).
    found.sort(key=lambda u: u[0], reverse=True)
    return found[0]


def select(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "coicop": r["coicop18"], "period": r["period"],
            "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in GEOS and CATEGORY.match(r["coicop18"]) and r["period"] >= SINCE]
    out.sort(key=lambda r: (r["geo"], r["coicop"], r["period"]))
    out = drop_flash(out, keys=("geo", "coicop"))
    return out


def change(a: float, b: float) -> float:
    return 100 * (b / a - 1)


def validate(data: list[dict], old: list[dict], today: date) -> list[str]:
    idx = {(r["geo"], r["coicop"], r["period"]): r for r in data}
    for g in ("BG", "EA"):
        if (g, "TOTAL", CHANGEOVER["BG"]["base"]) not in idx:
            raise ValidationError(f"No all-items index for {g} in {CHANGEOVER['BG']['base']}.")
    for r in data:
        if not RANGE[0] <= r["value"] <= RANGE[1]:
            raise ValidationError(f"Implausible index level {r}.")
    bg = [r for r in data if r["geo"] == "BG" and r["coicop"] == "TOTAL"]
    y, m = map(int, bg[-1]["period"].split("-"))
    if (today - date(y, m, 1)).days > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG month {bg[-1]['period']} is too old.")
    notes = []
    stored = {(o["geo"], o["coicop"], o["period"]) for o in old}
    for g in ("BG", "EA"):
        s = [r for r in data if r["geo"] == g and r["coicop"] == "TOTAL"]
        for a, b in zip(s, s[1:]):
            mv = change(a["value"], b["value"])
            if abs(mv) <= MAX_MONTHLY_MOVE:
                continue
            msg = f"{g} all-items index moved {mv:.1f}% ({a['period']} -> {b['period']})."
            if old and (g, "TOTAL", b["period"]) not in stored:
                raise ValidationError(msg)
            notes.append("CHECK: " + msg)
    if "HR" in {r["geo"] for r in data} and ("HR", "TOTAL", CHANGEOVER["HR"]["base"]) not in idx:
        notes.append(f"NOTE: no Croatian index for {CHANGEOVER['HR']['base']}, the Croatia comparison is left out.")
    for o in old:
        n = idx.get((o["geo"], o["coicop"], o["period"]))
        if n is None:
            if o["coicop"] == "TOTAL" and o["geo"] in ("BG", "EA"):
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            continue
        rev = change(o["value"], n["value"])
        if abs(rev) > 1e-9 and o["geo"] == "BG":
            if o["status"] != "e" and abs(rev) > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']} ({rev:.2f}%). "
                                      f"If Eurostat rebased the index, check the page and clear the stored CSV.")
            if o["coicop"] == "TOTAL":
                notes.append(f"Revised BG {o['period']}: {o['value']} -> {n['value']}")
    return notes


def run(meta_doc: dict, doc: dict, unit: tuple[str, str], query: str, now: datetime) -> list[str]:
    data = select(es.rows(doc))
    old = es.load_csv(CSV_PATH)
    notes = validate(data, old, now.date())
    path = CSV_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        f.write(",".join(FIELDS) + "\n")
        for r in data:
            f.write(f"{r['geo']},{r['coicop']},{r['period']},{r['value']:.2f},{r['status']}\n")
    cat = doc["dimension"]["coicop18"]["category"]
    labels = {c: cat.get("label", {}).get(c, c) for c in sorted({r["coicop"] for r in data})}
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "unit": unit[0],
        "unit_label": unit[1],
        "categories": labels,
        "changeover": CHANGEOVER,
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = [r for r in data if r["geo"] == "BG" and r["coicop"] == "TOTAL"]
    base = next(r for r in bg if r["period"] == CHANGEOVER["BG"]["base"])
    notes.append(f"Index unit {unit[0]} ({unit[1]}). Categories: {', '.join(labels)}.")
    notes.append(f"BG all items: {base['period']} {base['value']} -> {bg[-1]['period']} {bg[-1]['value']} "
                 f"({change(base['value'], bg[-1]['value']):+.2f}%).")
    hr = [r for r in data if r["geo"] == "HR" and r["coicop"] == "TOTAL"]
    if hr:
        notes.append(f"HR all items: {hr[0]['period']} to {hr[-1]['period']}.")
    return notes


def main() -> int:
    # 1. One small request without a unit filter, to find the index unit's current code.
    probe = es.url(DATASET, [("geo", "BG"), ("coicop18", "TOTAL"), ("lastTimePeriod", "1"), ("lang", "EN")])
    try:
        meta_doc = es.download(probe)
        unit = index_unit(meta_doc)
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {probe}", file=sys.stderr)
        return 1
    # 2. Every category for the three geos since 2022, at that unit. The categories are
    # picked from the response, so a code change in ECOICOP does not break the request.
    query = es.url(DATASET, [("unit", unit[0]), ("sinceTimePeriod", SINCE), ("lang", "EN")]
                   + [("geo", g) for g in GEOS])
    try:
        doc = es.download(query)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {query}", file=sys.stderr)
        return 1
    try:
        notes = run(meta_doc, doc, unit, query, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError, StopIteration) as e:
        print(f"VALIDATION FAILED: {e!r}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
