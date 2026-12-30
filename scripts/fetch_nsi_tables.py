"""Fetch monthly and quarterly tables that NSI publishes as small time-series workbooks.

Five groups, each stored on its own (data/<group>/<group>.csv in the long format of
eurostat_topic.py, plus meta.json), so a problem in one does not hold back the others:
- nsi-climate: business surveys (statistical-data/410): the business climate in total and in
  industry, construction, retail trade and services, and the factors that limit activity;
- nsi-trips: trips abroad by Bulgarian residents and visits by foreigners (statistical-data/280),
  by country and purpose, monthly; the current year is preliminary (status "p");
- nsi-energy: production and deliveries of coal, oil products, gas and electricity
  (statistical-data/81), monthly;
- nsi-service-prices: producer prices of services for business (statistical-data/323), quarterly
  index, 2021 = 100;
- nsi-trip-spending: what residents aged 15 and over spend on tourist trips, without packages
  (statistical-data/270), quarterly, thousand euro; the current year is preliminary (status "p").

Every table has a row of Roman numerals (months or quarters) under a row of years. NSI files hold
the last few years only; older periods we stored before are kept.

Exit codes: 0 = data OK, 1 = a fetch failed, 2 = a validation failed (that group keeps its old data).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import _age, load, write  # noqa: E402
from fetch_industry_nsi import BASE, CYR, ROMAN, _download  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA = "https://www.nsi.bg/en/statistical-data/"

SECTORS = {"industry": ("Prom_KID_en.xlsx", "410/1173"), "construction": ("STR_KID_en.xlsx", "410/1172"),
           "retail": ("TRG_KID_en.xlsx", "410/1171"), "services": ("Uslugi_KID_en.xlsx", "410/1170")}
# Survey row -> our name for the obstacle. Rows not listed ("Others") are left out on purpose.
OBSTACLES = {
    "Insufficient domestic demand": "demand_home", "Insufficient foreign demand": "demand_abroad",
    "Insufficient demand": "demand", "Demand": "demand", "Competitive import": "imports",
    "Competition in the branch": "competition", "Shortage of labour": "labor",
    "Shortage of materials and/or equipment": "materials", "Shortage of energy": "energy",
    "Costs of materials": "material_costs", "Financial problems": "finance",
    "Weakness in economic legislation": "laws", "Uncertain economic environment": "uncertainty",
    "Unfavourable weather conditions": "weather", "Supply": "supply", "No difficulties": "none",
    "Shortage of space (commercial and/or storage)": "space", "Shortage of space and/or equipment": "space",
}
COUNTRIES = {"Republic of North Macedonia": "North Macedonia", "Russian Fed.": "Russia", "Czech Rep.": "Czechia",
             "USA": "United States"}
GROUPS_OF_COUNTRIES = {"EU", "Other European countries", "Other countries", "Rest of the world",
                       "Other countries from EU"}
ENERGY = {  # file -> (page, {(block or "", row): our name})
    "Energy-1.4.Electricity_en.xlsx": ("81/293", {
        ("", "Gross production"): "power_gross", ("", "Net production"): "power_net", ("", "Import"): "power_import",
        ("", "Export"): "power_export", ("", "Total net consumption"): "power_use"}),
    "Energy-1.1.solid_fuels_en.xlsx": ("81/296", {("Lignite", "Production"): "lignite_out"}),
    "Energy-1.3.natural_gas_en.xlsx": ("81/294", {("", "Import"): "gas_import", ("", "Deliveries"): "gas_use"}),
    "Energy-1.2.oil_products_en.xlsx": ("81/295", {
        ("Motor gasoline", "Gross inland deliveries"): "petrol_use",
        ("Transport diesel", "Gross inland deliveries"): "diesel_use",
        ("Motor gasoline", "Production"): "petrol_out", ("Transport diesel", "Production"): "diesel_out"}),
}
SERVICES = {"HTNXK": "all", "H": "transport", "I": "hotels", "J": "it", "L": "realestate", "M_STS": "professional",
            "N": "admin"}


class ValidationError(Exception):
    pass


def text(v) -> str:
    return "" if v is None or str(v) == "None" else re.sub(r"\s+", " ", str(v)).strip()


def number(v) -> float | None:
    """A cell's figure; '-' (no case) is zero, 'x' and '..' (confidential) are missing."""
    s = text(v)
    if s == "-":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return None


def roman(v) -> int | None:
    return ROMAN.get(re.sub(r"[\s\d*]+$", "", text(v).translate(CYR)))


def tables(rows: list[list], last: int = 12) -> list[dict]:
    """Every table in a sheet: {block, cols: {column: (year, number, preliminary)}, rows}.
    last: the highest numeral, 12 for months and 4 for quarters."""
    heads = [i for i, r in enumerate(rows) if i and sum(1 for c in r if roman(c)) >= min(last, 8)]
    out = []
    for n, i in enumerate(heads):
        cols, year, prelim = {}, None, False
        for j in range(max(len(rows[i]), len(rows[i - 1]))):
            m = re.match(r"(20\d\d)(?:\.0)?\s*(\d?)$", text(rows[i - 1][j]) if j < len(rows[i - 1]) else "")
            if m:
                year, prelim = int(m[1]), bool(m[2])
            num = roman(rows[i][j]) if j < len(rows[i]) else None
            if year and num and num <= last:
                cols[j] = (year, num, prelim)
        end = heads[n + 1] - 1 if n + 1 < len(heads) else len(rows)
        out.append({"block": re.sub(r"\d+$", "", text(rows[i - 1][0]) if rows[i - 1] else "").strip(), "cols": cols,
                    "rows": [r for r in rows[i + 1:end] if r and text(r[0])]})
    return out


def label(v) -> str:
    return re.sub(r"\s*\d+$", "", text(v))


def cells(table: dict, row: list, quarterly: bool = False):
    for j, (y, n, p) in table["cols"].items():
        v = number(row[j]) if j < len(row) else None
        if v is not None:
            yield (f"{y}-Q{n}" if quarterly else f"{y}-{n:02d}"), v, "p" if p else ""


def climate(books: dict) -> dict:
    out = {}
    for t in tables(next(iter(books["Obsht_BKlimat_en.xlsx"].values()))):
        for r in t["rows"]:
            if text(r[0]).startswith("Total Business Climate"):
                out["total"] = list(cells(t, r))
    for sector, (f, _p) in SECTORS.items():
        for r in (t := tables(books[f]["Monthly data"])[0])["rows"]:
            name = text(r[0])
            if name.startswith("Business climate in"):
                out[sector] = list(cells(t, r))
            elif name in OBSTACLES:
                out[f"{sector}:{OBSTACLES[name]}"] = list(cells(t, r))
            elif name.startswith("Selling prices expectations"):
                out[f"{sector}_prices"] = list(cells(t, r))
            elif name.startswith("Employment expectations"):
                out[f"{sector}_jobs"] = list(cells(t, r))
    return out


def trips(books: dict) -> dict:
    out = {}
    for way, f in (("out", "TUR_1.1_Bul_pr_en.xlsx"), ("in", "TUR_1.3_For_pr_en.xlsx")):
        sheets = {k.strip().lower(): v for k, v in books[f].items()}
        t = tables(sheets["by country"])[0]
        for r in t["rows"]:
            name = text(r[0])
            if name == "TOTAL":
                out[way] = list(cells(t, r))
            elif name not in GROUPS_OF_COUNTRIES and re.match(r"[A-ZÇÖÜ]", name):
                out[f"{way}:{COUNTRIES.get(name, name)}"] = list(cells(t, r))
        rows = sheets["by purpose"]
        t = tables(rows)[0]
        kinds, total = t["rows"][0], next(r for r in t["rows"] if text(r[0]) == "TOTAL")
        # The purposes stand in the row under the months, three columns to a month.
        kinds = rows[next(i for i, r in enumerate(rows) if any(text(c).startswith("Holiday") for c in r))]
        for at, (key, start) in enumerate((("holiday", "Holiday"), ("work", "Professional"), ("other", "Others"))):
            got = []
            for j, (y, n, p) in t["cols"].items():
                if not text(kinds[j + at]).startswith(start):
                    raise ValidationError(f"{f}: unexpected purpose {kinds[j + at]!r}.")
                v = number(total[j + at]) if j + at < len(total) else None
                if v is not None:
                    got.append((f"{y}-{n:02d}", v, "p" if p else ""))
            out[f"{way}_{key}"] = got
    return out


def energy(books: dict) -> dict:
    out = {}
    for f, (_p, want) in ENERGY.items():
        for rows in books[f].values():
            done = set()   # the gas file repeats its rows in terajoules below the cubic meters
            for t in tables(rows):
                for r in t["rows"]:
                    key = next((k for (b, n), k in want.items() if n == label(r[0]) and b in ("", t["block"])), None)
                    if key and key not in done:
                        done.add(key)
                        have = {p for p, _v, _s in out.get(key, [])}
                        out[key] = out.get(key, []) + [c for c in cells(t, r) if c[0] not in have]
    return out


def service_prices(books: dict) -> dict:
    out = {}
    for rows in books["Services_2.1.2_en.xlsx"].values():
        for t in tables_quarterly(rows):
            for r in t["rows"]:
                key = SERVICES.get(text(r[1]) if len(r) > 1 else "")
                if key:
                    have = {p for p, _v, _s in out.get(key, [])}
                    out[key] = out.get(key, []) + [c for c in cells(t, r, True) if c[0] not in have]
    return out


def tables_quarterly(rows: list[list]) -> list[dict]:
    """The services file: numerals I to IV under a row reading 'Quarters 2023' or years."""
    for i in range(1, len(rows)):
        nums = [roman(c) for c in rows[i]]
        if [n for n in nums if n][:4] == [1, 2, 3, 4]:
            years = next(([m for c in rows[k] if (m := re.search(r"20\d\d", text(c)))]
                          for k in (i - 1, i - 2) if any(re.search(r"20\d\d", text(c)) for c in rows[k])), [])
            cols, y = {}, -1
            for j, n in enumerate(nums):
                if n == 1:
                    y += 1
                if n and y < len(years):
                    cols[j] = (int(years[y][0]), n, False)
            return [{"block": "", "cols": cols, "rows": [r for r in rows[i + 1:] if r and text(r[0])]}]
    raise ValidationError("No row of quarters.")


SPENDING = {"Total": "total", "Food": "food", "Accommodation": "accommodation", "Transport": "transport", "Others": "others"}


def trip_spending(books: dict) -> dict:
    """One sheet with three blocks (all trips, in the country, abroad) under rows of years and Q1 to Q4."""
    rows = next(iter(books["TUR_3.1.1_HSS_EUR_en.xlsx"].items()))[1]
    at = next(i for i, r in enumerate(rows) if [text(c) for c in r][1:5] == ["Q1", "Q2", "Q3", "Q4"])
    years, cols, y = rows[at - 1], {}, None
    for j, c in enumerate(rows[at]):
        m = re.match(r"20\d\d", text(years[j]) if j < len(years) else "")
        y = int(m[0]) if m else y
        if y and re.fullmatch(r"Q[1-4]", text(c)):
            cols[j] = f"{y}-{text(c)}"
    newest = max(p[:4] for p in cols.values())
    out, block = {}, ""
    for r in rows[at + 1:]:
        name = label(r[0]) if r else ""
        if name in ("In the country", "Abroad"):
            block = "home" if name == "In the country" else "abroad"
            key = block
        elif name in SPENDING:
            key = f"{block}_{SPENDING[name]}" if block else SPENDING[name]
        else:
            continue
        out[key] = [(p, v, "p" if p[:4] == newest else "") for j, p in cols.items()
                    if (v := number(r[j]) if j < len(r) else None) is not None]
    for p, v, _s in out.get("total", []):
        parts = [dict((q, x) for q, x, _t in out[k])[p] for k in ("home", "abroad")]
        if abs(sum(parts) - v) > 50:
            raise ValidationError(f"Trip spending in {p}: {parts} do not add up to {v}.")
    return out


GROUPS = {
    "nsi-trip-spending": {
        "read": trip_spending, "range": (0.0, 20_000_000.0), "max_age": 0.75, "main": "total",
        "need": ["total", "home", "abroad", *(f"{b}{k}" for b in ("", "home_", "abroad_") for k in
                                             ("food", "accommodation", "transport", "others"))],
        "files": {"TUR_3.1.1_HSS_EUR_en.xlsx": "270/824"}},
    "nsi-climate": {
        "read": climate, "range": (-100.0, 100.0), "max_age": 0.3, "main": "total",
        "need": ["total", *SECTORS, "industry:uncertainty", "services:competition"],
        "files": {"Obsht_BKlimat_en.xlsx": "410/1174", **{f: p for f, p in SECTORS.values()}}},
    "nsi-trips": {
        "read": trips, "range": (0.0, 10_000_000.0), "max_age": 0.4, "main": "out",
        "need": ["out", "in", "out:Greece", "in:Romania", "out_holiday", "in_other"],
        "files": {"TUR_1.1_Bul_pr_en.xlsx": "280", "TUR_1.3_For_pr_en.xlsx": "280"}},
    "nsi-energy": {
        "read": energy, "range": (0.0, 20_000.0), "max_age": 0.5, "main": "power_gross",
        "need": [k for _p, want in ENERGY.values() for k in want.values()],
        "files": {f: p for f, (p, _w) in ENERGY.items()}},
    "nsi-service-prices": {
        "read": service_prices, "range": (50.0, 500.0), "max_age": 0.75, "main": "all",
        "need": list(SERVICES.values()), "files": {"Services_2.1.2_en.xlsx": "323/940"}},
}


def check(name: str, got: dict, old: list[dict], now: datetime) -> list[dict]:
    g = GROUPS[name]
    lo, hi = g["range"]
    rows = []
    for key in g["need"]:
        if not got.get(key):
            raise ValidationError(f"{name}: no data for {key}.")
    for key, points in got.items():
        for period, v, status in points:
            if not lo <= v <= hi:
                raise ValidationError(f"{name}: {key} {period} is {v}, outside {lo}..{hi}.")
            rows.append({"series": key, "geo": "BG", "period": period, "value": v, "status": status})
    main = sorted(p for p, _v, _s in got[g["main"]])
    if _age(main[-1], now) > g["max_age"]:
        raise ValidationError(f"{name}: latest period is {main[-1]}.")
    have = {(r["series"], r["period"]) for r in rows}
    for o in old:
        if (o["series"], o["period"]) in have:
            continue
        if o["period"] >= main[0] and o["series"] in g["need"]:
            raise ValidationError(f"{name}: previously stored point disappeared: {o}.")
        rows.append(o)
    rows.sort(key=lambda r: (r["series"], r["period"]))
    return rows


def run(name: str, now: datetime, download=_download) -> int:
    g = GROUPS[name]
    folder = ROOT / "data" / name
    try:
        got = {f: download(BASE + f) for f in g["files"]}
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED for {name}: {e}", file=sys.stderr)
        return 1
    try:
        rows = check(name, g["read"]({f: read_workbook(x["data"]) for f, x in got.items()}),
                     load(folder / f"{name}.csv"), now)
    except (ValidationError, KeyError, ValueError, IndexError, StopIteration) as e:
        print(f"VALIDATION FAILED for {name}: {e!r}", file=sys.stderr)
        return 2
    write(folder / f"{name}.csv", rows)
    meta_path = folder / "meta.json"
    latest = max(r["period"] for r in rows if r["series"] == g["main"])
    old = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    seen = {**{latest: now.strftime("%Y-%m-%d")}, **old.get("first_seen", {})}
    meta = {"institution": "National Statistical Institute (NSI)",
            "files": {f: {"url": BASE + f, "page": DATA + p, "file_last_modified": got[f].get("modified", "")}
                      for f, p in g["files"].items()},
            "first_seen": dict(sorted(seen.items())[-6:]), "retrieved": now.strftime("%Y-%m-%d")}
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"{name}, latest {latest}: {next(r['value'] for r in rows if r['series'] == g['main'] and r['period'] == latest):g}")
    return 0


def main() -> int:
    now = datetime.now(timezone.utc)
    codes = [run(name, now) for name in GROUPS]
    if not any(codes):
        print("OK")
    return max(codes)


if __name__ == "__main__":
    sys.exit(main())
