"""Fetch how much households spend on food, per person, from Eurostat.

Source: Eurostat dataset nama_10_co3_p3, final consumption expenditure of households by
consumption purpose, category CP01 "Food and non-alcoholic beverages", annual data. We keep
euros per person, PPS per person and the share of all household spending (CP01 / TOTAL,
both in current prices). Monthly figures on the page are the annual figure divided by 12.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed. Nothing is written on failure.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "basket"
CSV_PATH = DATA_DIR / "food_spending.csv"
META_PATH = DATA_DIR / "food_spending_meta.json"
DATASET = "nama_10_co3_p3"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
UNITS = {"CP_EUR_HAB": "eur", "CP_PPS_EU27_2020_HAB": "pps", "CP_MEUR": "meur"}
FIELDS = ["geo", "period", "eur_person", "pps_person", "share"]
MAX_REVISION = 0.15     # relative change to a stored euro-per-person figure


class ValidationError(Exception):
    pass


def params(dim: str) -> list[tuple[str, str]]:
    return ([("sinceTimePeriod", "2015"), ("lang", "EN"), (dim, "CP01"), (dim, "TOTAL")]
            + [("unit", u) for u in UNITS] + [("geo", g) for g in GEOS])


def select(raw: list[dict]) -> list[dict]:
    dim = "coicop18" if "coicop18" in (raw[0] if raw else {}) else "coicop"
    got = {}
    for r in raw:
        if r["geo"] in GEOS and r.get("unit") in UNITS:
            got[(r["geo"], r["period"], UNITS[r["unit"]], r[dim])] = r["value"]
    out = []
    for geo, period in sorted({(g, p) for g, p, _, _ in got}):
        eur, pps = got.get((geo, period, "eur", "CP01")), got.get((geo, period, "pps", "CP01"))
        food, tot = got.get((geo, period, "meur", "CP01")), got.get((geo, period, "meur", "TOTAL"))
        if eur is None:
            continue
        share = round(100 * food / tot, 1) if food and tot else ""
        out.append({"geo": geo, "period": period, "eur_person": eur,
                    "pps_person": "" if pps is None else pps, "share": share})
    return out


def validate(data: list[dict], old: list[dict]) -> list[str]:
    for g in ("BG", "EU27_2020"):
        if not any(r["geo"] == g for r in data):
            raise ValidationError(f"No food spending for {g}.")
    for r in data:
        if not 200 <= float(r["eur_person"]) <= 10000:
            raise ValidationError(f"Implausible value {r}.")
        if r["share"] != "" and not 3 <= float(r["share"]) <= 40:
            raise ValidationError(f"Implausible share {r}.")
    notes = []
    new = {(r["geo"], r["period"]): r for r in data}
    for o in old:
        n = new.get((o["geo"], o["period"]))
        if n is None:
            if o["geo"] in ("BG", "EU27_2020"):
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            continue
        a, b = float(o["eur_person"]), float(n["eur_person"])
        if o["geo"] == "BG" and abs(b - a) > MAX_REVISION * a:
            raise ValidationError(f"Large revision {o} -> {b}.")
    return notes


def load_old() -> list[dict]:
    import csv
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="") as f:
        return list(csv.DictReader(f))


def write(data: list[dict]) -> None:
    import csv
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in data:
            w.writerow({k: (f"{r[k]:g}" if isinstance(r[k], float) else r[k]) for k in FIELDS})


def run(doc: dict, query: str, now: datetime) -> list[str]:
    data = select(es.rows(doc))
    notes = validate(data, load_old())
    write(data)
    META_PATH.write_text(json.dumps({
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "CP01 Food and non-alcoholic beverages; euros and PPS per person; share = CP01 / TOTAL at current prices",
        "eurostat_updated": doc.get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "query_url": query,
    }, indent=2, ensure_ascii=False) + "\n")
    for g in ("BG", "EU27_2020"):
        s = [r for r in data if r["geo"] == g]
        notes.append(f"{g} food spending: latest {s[-1]}")
    return notes


def main() -> int:
    import urllib.request
    try:  # TEMP: find the COICOP 2018 dataset
        t = urllib.request.urlopen("https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en", timeout=90).read().decode("utf-8", "replace")
        for line in t.splitlines():
            l = line.lower()
            if ("consumption expenditure" in l and ("purpose" in l or "coicop" in l)) or "nama_10_co" in l:
                print("TOC:", line[:300])
    except Exception as e:  # noqa: BLE001
        print("TOC failed", e)
    doc, query, err = None, "", None
    for dim in ("coicop18", "coicop"):
        query = es.url(DATASET, params(dim))
        try:
            doc = es.download(query)
            break
        except Exception as e:  # noqa: BLE001
            err = e
    if doc is None:
        print(f"FETCH FAILED: {err}\nURL: {query}", file=sys.stderr)
        return 1
    print("Dimensions:", doc.get("id"), {d: list(doc["dimension"][d]["category"]["index"])[:12]
                                          for d in doc.get("id", []) if d not in ("geo", "time")})
    try:
        notes = run(doc, query, datetime.now(timezone.utc))
    except (ValidationError, KeyError, ValueError, IndexError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
