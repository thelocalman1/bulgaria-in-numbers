"""Fetch the official data behind the analysis article on food prices, markups and regional
price gaps (analysis_food_prices.py). The article is dated, so this runs once: when its
meta.json exists the script does nothing, and the stored files stay as published.
Run with --refresh to fetch again (this would change a published article; note it as a
correction).

Sources:
1. Eurostat prc_hicp_minr, annual rate of change (RCH_A) for every food category (codes
   starting CP01) in Bulgaria, the euro area and the EU.
2. Eurostat prc_ppp_ind_1, price level index (EU27_2020 = 100) for food categories, all
   EU members.
3. NSI, EKATTE register (classification of settlements), JSON archive: settlement code ->
   province, so shop prices can be grouped by place.
4. KZP "Kolko struva" open data, the latest DAYS daily archives: median shelf price of the
   staple basket items (kzp.py rules) by province and for selected towns.

Exit codes: 0 = OK or nothing to do, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import csv
import io
import json
import re
import statistics
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402
import fetch_basket as fb  # noqa: E402
import kzp  # noqa: E402

OUT = ROOT / "data" / "analysis" / "food-prices"
META = OUT / "meta.json"
EKATTE_URL = "https://www.nsi.bg/nrnm/ekatte/archive/json/Ekatte-2025-json.zip/download"
EKATTE_PAGE = "https://www.nsi.bg/nrnm/ekatte/archive"
DAYS = 7
HICP_SINCE = "2025-01"
PLI_SINCE = "2022"
MIN_LISTINGS = 30          # price tags behind a province or town median
# Towns named in CITUB's November 2026 comparison, plus Sofia for reference (EKATTE codes).
TOWNS = {"56722": "Pleven", "07079": "Burgas", "87374": "Yambol", "10447": "Veliko Tarnovo",
         "68134": "Sofia", "56784": "Plovdiv", "10135": "Varna"}
# Frankfurters are not in the site's basket. Their KZP group is found by name in the data.
FRANKS = {"id": "franks", "name": "Frankfurters", "unit": "1 kg", "kind": "weight", "range": (0.15, 1.0)}
FRANKS_RE = re.compile(r"кренвирш", re.I)


class ValidationError(Exception):
    pass


def fetch_hicp() -> tuple[list[dict], dict]:
    params = [("unit", "RCH_A"), ("geo", "BG"), ("geo", "EA"), ("geo", "EU27_2020"),
              ("sinceTimePeriod", HICP_SINCE), ("lang", "EN")]
    u = es.url("prc_hicp_minr", params)
    doc = es.download(u)
    labels = doc["dimension"]["coicop18"]["category"].get("label", {})
    rows = [{"geo": r["geo"], "coicop": r["coicop18"], "period": r["period"], "value": r["value"],
             "status": r["status"]} for r in es.rows(doc)
            if r["coicop18"] == "TOTAL" or r["coicop18"].startswith("CP01")]
    rows.sort(key=lambda r: (r["geo"], r["coicop"], r["period"]))
    used = {r["coicop"] for r in rows}
    return rows, {"query_url": u, "updated": doc.get("updated", ""),
                  "labels": {c: labels.get(c, c) for c in sorted(used)}}


def fetch_pli() -> tuple[list[dict], dict]:
    params = ([("indic_ppp", "PLI_EU27_2020"), ("sinceTimePeriod", PLI_SINCE), ("lang", "EN")]
              + [("geo", g) for g in es.EU_MEMBERS + ["EU27_2020"]])
    u = es.url("prc_ppp_ind_1", params)
    doc = es.download(u)
    dims = [d for d in doc["id"] if d not in ("freq", "na_item", "indic_ppp", "geo", "time", "unit")]
    if len(dims) != 1:
        raise ValidationError(f"Expected one category dimension in prc_ppp_ind_1, got {dims}.")
    dim = dims[0]
    labels = doc["dimension"][dim]["category"].get("label", {})
    # Food categories: the food aggregate and everything under it, found by code prefix of the
    # aggregate whose label says food and non-alcoholic beverages.
    food = [c for c, lab in labels.items() if lab.strip().lower().startswith("food and non-alcoholic")]
    if not food:
        raise ValidationError(f"No food category in {dim}: {list(labels.items())[:40]}")
    root = min(food, key=len)
    prefix = root
    keep = {c for c in labels if c.startswith(prefix)} | {c for c, lab in labels.items()
                                                          if lab.strip().lower() in ("actual individual consumption", "gross domestic product")}
    rows = [{"geo": r["geo"], "ppp_cat": r[dim], "period": r["period"], "value": r["value"],
             "status": r["status"]} for r in es.rows(doc) if r[dim] in keep]
    rows.sort(key=lambda r: (r["geo"], r["ppp_cat"], r["period"]))
    print(f"PLI categories kept under {root}: " + "; ".join(f"{c}={labels[c]}" for c in sorted(keep)))
    return rows, {"query_url": u, "updated": doc.get("updated", ""), "dimension": dim, "food_code": root,
                  "labels": {c: labels[c] for c in sorted(keep)}}


def fetch_ekatte() -> tuple[dict, dict]:
    """{ekatte: {name_en, type, oblast, oblast_en}} and {oblast: name_en}."""
    zf = zipfile.ZipFile(io.BytesIO(fb.get(EKATTE_URL, timeout=120)))
    names = {n.lower(): n for n in zf.namelist()}
    atte = json.loads(zf.read(names["ek_atte.json"]).decode("utf-8-sig"))
    obl = json.loads(zf.read(names["ek_obl.json"]).decode("utf-8-sig"))
    oblast_en = {o["oblast"]: o["name_en"] for o in obl if o.get("oblast")}
    out = {}
    for a in atte:
        code = str(a.get("ekatte", "")).strip()
        if not code.isdigit():
            continue
        out[code] = {"name_en": a.get("name_en", ""), "type": a.get("t_v_m", ""),
                     "oblast": a.get("oblast", ""), "oblast_en": oblast_en.get(a.get("oblast", ""), "")}
    if len(out) < 5000 or len(oblast_en) != 28:
        raise ValidationError(f"EKATTE looks incomplete: {len(out)} settlements, {len(oblast_en)} provinces.")
    return out, oblast_en


def find_franks_group(zf: zipfile.ZipFile) -> int | None:
    hits = defaultdict(int)
    for n in zf.namelist():
        if not n.lower().endswith(".csv"):
            continue
        for row in kzp.read_rows(zf.read(n)):
            if FRANKS_RE.search(row[2]) and row[4].isdigit():
                hits[int(row[4])] += 1
    if not hits:
        return None
    g, k = max(hits.items(), key=lambda x: x[1])
    print(f"Frankfurters: KZP group {g} ({k} rows; all groups seen: {dict(hits)})")
    return g


def regional(archives: dict[str, bytes], ekatte: dict) -> tuple[list[dict], dict]:
    """Median unit price per item by province and for TOWNS, over all archives pooled.
    Within one day a retailer's store and product code count once."""
    items = {b["id"]: b for b in kzp.BASKET}
    by_prov = defaultdict(list)
    by_town = defaultdict(list)
    stores_prov = defaultdict(set)
    stores_town = defaultdict(set)
    national = defaultdict(list)
    unknown = 0
    franks_group = None
    for d, data in sorted(archives.items()):
        zf = zipfile.ZipFile(io.BytesIO(data))
        if franks_group is None:
            franks_group = find_franks_group(zf)
        groups = {b["group"]: b for b in kzp.BASKET}
        if franks_group and franks_group not in groups:
            groups[franks_group] = {**FRANKS, "group": franks_group}
            items["franks"] = groups[franks_group]
        for n in zf.namelist():
            if not n.lower().endswith(".csv"):
                continue
            retailer = n.rsplit("/", 1)[-1].rsplit(".", 1)[0].rsplit("_", 1)[-1] or n
            seen = set()
            for code, store, name, pcode, group, regular, _promo in kzp.read_rows(zf.read(n)):
                if not group.isdigit() or int(group) not in groups or kzp.ONLINE.search(store):
                    continue
                key = (store.lower(), pcode)
                if key in seen:
                    continue
                seen.add(key)
                price = kzp.to_float(regular)
                if price is None:
                    continue
                item = groups[int(group)]
                up = kzp.unit_price(item, name, price)
                if up is None:
                    continue
                code = code.strip().zfill(5)
                place = ekatte.get(code)
                if not place:
                    unknown += 1
                    continue
                st = (retailer, store.lower())
                national[item["id"]].append(up)
                by_prov[(place["oblast"], item["id"])].append(up)
                stores_prov[(place["oblast"], item["id"])].add(st)
                if code in TOWNS:
                    by_town[(code, item["id"])].append(up)
                    stores_town[(code, item["id"])].add(st)
    out = []

    def add(level, code, name, iid, vals, stores):
        ok = len(vals) >= MIN_LISTINGS
        out.append({"level": level, "code": code, "name": name, "item": iid,
                    "median": round(statistics.median(vals), 2) if ok else "",
                    "listings": len(vals), "stores": len(stores)})

    for iid in items:
        add("country", "BG", "Bulgaria", iid, national[iid], set())
    provs = sorted({p for p, _ in by_prov})
    names = {v["oblast"]: v["oblast_en"] for v in ekatte.values()}
    for p in provs:
        for iid in items:
            add("province", p, names.get(p, p), iid, by_prov.get((p, iid), []), stores_prov.get((p, iid), set()))
    for t, tname in TOWNS.items():
        for iid in items:
            add("town", t, tname, iid, by_town.get((t, iid), []), stores_town.get((t, iid), set()))
    return out, {"unmatched_rows": unknown, "franks_group": franks_group,
                 "items": {k: {"name": v["name"], "unit": v["unit"], "group": v.get("group")} for k, v in items.items()}}


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    if META.exists() and "--refresh" not in sys.argv:
        print(f"{META.relative_to(ROOT)} exists; the article's data is frozen. Nothing to do.")
        return 0
    now = datetime.now(timezone.utc)
    try:
        hicp, hmeta = fetch_hicp()
        pli, pmeta = fetch_pli()
        ekatte, oblasts = fetch_ekatte()
        listing = fb.get(fb.LISTING, timeout=60).decode("utf-8", errors="replace")
        avail = fb.list_archives(listing)
        days = sorted(avail)[-DAYS:]
        archives = {d: fb.get(avail[d]) for d in days}
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        if not any(r["geo"] == "BG" and r["coicop"] == "CP01" for r in hicp):
            raise ValidationError("No BG food HICP.")
        if not any(r["geo"] == "BG" for r in pli):
            raise ValidationError("No BG price level indices.")
        reg, rmeta = regional(archives, ekatte)
        provinces = {r["code"] for r in reg if r["level"] == "province" and r["median"] != ""}
        if len(provinces) < 25:
            raise ValidationError(f"Shop prices for only {len(provinces)} provinces.")
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    write(OUT / "hicp_food_rates.csv", hicp)
    write(OUT / "price_levels_food.csv", pli)
    write(OUT / "shop_prices_by_place.csv", reg)
    write(OUT / "provinces.csv", [{"oblast": k, "name_en": v} for k, v in sorted(oblasts.items())])
    meta = {
        "retrieved": now.strftime("%Y-%m-%d"),
        "hicp": {"dataset": "prc_hicp_minr", **hmeta},
        "pli": {"dataset": "prc_ppp_ind_1", **pmeta},
        "ekatte": {"institution": "National Statistical Institute (NSI)", "url": EKATTE_URL,
                   "page": EKATTE_PAGE, "settlements": len(ekatte)},
        "kzp": {"institution": "Commission for Consumer Protection (KZP)", "listing_url": fb.LISTING,
                "archives": days, "archive_urls": [avail[d] for d in days], "min_listings": MIN_LISTINGS,
                **rmeta},
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for t, n in TOWNS.items():
        print(f"Town check {t}: expected {n}, EKATTE says {ekatte.get(t)}")
    bg = [r for r in hicp if r["geo"] == "BG" and r["coicop"] == "CP01"]
    print(f"BG food HICP latest {bg[-1]['period']}: {bg[-1]['value']}")
    print(f"Archives {days[0]} to {days[-1]}; provinces with prices: {len(provinces)}; "
          f"unmatched rows {rmeta['unmatched_rows']}")
    for r in reg:
        if r["level"] in ("town", "country") or r["item"] in ("chicken", "franks"):
            print(r)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
