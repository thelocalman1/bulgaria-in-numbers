"""Fetch recorded crime statistics from Eurostat and the Ministry of Interior, validate, store.

Sources:
1. Eurostat crim_off_cat (Police-recorded offences by offence category), every EU country,
   number (NR) and per hundred thousand inhabitants (P_HTHAB), for a few offence groups of the
   International Classification of Crime for Statistical Purposes (ICCS). Yearly.
2. Ministry of Interior (MVR), yearly "Полицейска статистика" workbook (STAT_<year>.xlsx) on
   https://www.mvr.bg/dkiad/статистически-данни/статистика/годишен-бюлетин-полицейска-статистика
   Sheets used: "Общо състояние" (crimes registered and solved each year since 2000),
   "Т1-крим" (crimes against the person and property of citizens by kind) and "Т2-крим"
   (the same by province).
3. MVR monthly bulletin on the state of crime (PDF, one a month) on
   https://www.mvr.bg/dkiad/статистически-данни/статистика/месечен-бюлетин
   We read the registered total, the share solved, the rate per 100,000 people and the
   counts for the kinds of crime the bulletin always reports.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published. A failure of an MVR part
keeps the last stored copy of that part and prints a warning.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402
import mvr  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "crime"
EU_CSV = DATA_DIR / "recorded_offences_eu.csv"
YEARS_CSV = DATA_DIR / "mvr_crimes_by_year.csv"
TYPES_CSV = DATA_DIR / "mvr_crimes_by_kind.csv"
PROV_CSV = DATA_DIR / "mvr_crimes_by_province.csv"
MONTHLY_CSV = DATA_DIR / "mvr_crimes_monthly.csv"
META_PATH = DATA_DIR / "meta.json"
DS = "crim_off_cat"
ICCS = {"ICCS0101": "Intentional homicide", "ICCS020111": "Serious assault",
        "ICCS0301": "Sexual violence", "ICCS0401": "Robbery", "ICCS0501": "Burglary",
        "ICCS05012": "Burglary of homes", "ICCS0502": "Theft",
        "ICCS05021": "Theft of motor vehicles", "ICCS0701": "Fraud",
        "ICCS0601": "Drug offences"}
EU_PARAMS = ([("unit", "NR"), ("unit", "P_HTHAB"), ("sinceTimePeriod", "2008")]
             + [("iccs", c) for c in ICCS] + [("geo", g) for g in es.EU_MEMBERS] + [("lang", "EN")])
YEAR_PAGE = mvr.BASE + "/dkiad/статистически-данни/статистика/годишен-бюлетин-полицейска-статистика"
MONTH_PAGE = mvr.BASE + "/dkiad/статистически-данни/статистика/месечен-бюлетин"

# Rows of sheet Т1-крим: our key, English name, how the row label starts (after any number)
KINDS = [
    ("total", "All crimes against people and property", "Общ брой"),
    ("person", "Crimes against the person", "Престъпления против личността"),
    ("murder", "Murder", "· Умишлено убийство (чл.115-116,118 НК) - довършено"),
    ("murder_attempt", "Attempted murder", "· Умишлено убийство (чл.115-116,118 НК) - опит"),
    ("rape", "Rape", "· Изнасилване (чл.152 НК) - довършено"),
    ("injury", "Bodily harm", "Телесна повреда"),
    ("property", "Crimes against property", "Престъпления против собствеността"),
    ("robbery", "Robbery", "Грабеж"),
    ("theft", "Theft", "Кражба"),
    ("burglary", "Break-in theft", "· взломна"),
    ("home_theft", "Theft from homes", "· домова"),
    ("shop_theft", "Shoplifting", "· от магазини"),
    ("car_parts", "Theft of car parts and items from cars", "· на части и вещи от МПС"),
    ("farm_theft", "Theft of farm produce and animals", "· на селскостопанска продукция"),
    ("fraud", "Fraud", "Измама"),
    ("damage", "Damage to property", "Унищожаване и повреждане"),
]
YEARS_FIELDS = ["year", "registered", "solved"]
TYPES_FIELDS = ["year", "kind", "name", "registered", "rate", "solved", "solved_pct"]
PROV_FIELDS = ["year", "province", "registered", "rate", "solved", "solved_pct"]
MONTHLY_FIELDS = ["period", "registered", "solved", "solved_pct", "rate", "murders", "robberies",
                  "thefts", "car_crimes", "drunk_driving", "drugged_driving", "drug_crimes",
                  "domestic_violence", "upload_id", "url"]
# Monthly bulletin sentences: column -> pattern on the bulletin text (one line, single spaces)
N = r"(\d[\d ]*\d|\d)"
MONTHLY_PATTERNS = {
    "registered": r"регистрирани общо " + N + r" престъпления",
    "solved": r"Разкрити са " + N + r" престъпления, или",
    "solved_pct": r"престъпления, или ([\d,]+) ?% от регистрираните",
    "rate": r"на 100 хил\. души е ([\d,]+)",
    "murders": r"умишлени убийства \(довършени и опити\) са " + N,
    "robberies": r"регистрирани " + N + r" грабеж",
    "thefts": r"кражби са " + N,
    "car_crimes": r"посегателства спрямо МПС са " + N,
    "drunk_driving": r"1,2 промила са " + N,
    "drugged_driving": r"след употреба на наркотици за \w+ са " + N,
    "drug_crimes": r"свързани с наркотици, регистрирани през \w+, са " + N,
    "domestic_violence": r"регистрирани " + N + r" случая на домашно насилие",
}
# Province names in the MVR workbook -> English
PROVINCES = {"Град София": "Sofia (city)", "Благоевград": "Blagoevgrad", "Бургас": "Burgas",
             "Варна": "Varna", "Велико Търново": "Veliko Tarnovo", "Видин": "Vidin", "Враца": "Vratsa",
             "Габрово": "Gabrovo", "Добрич": "Dobrich", "Кърджали": "Kardzhali", "Кюстендил": "Kyustendil",
             "Ловеч": "Lovech", "Монтана": "Montana", "Пазарджик": "Pazardzhik", "Перник": "Pernik",
             "Плевен": "Pleven", "Пловдив": "Plovdiv", "Разград": "Razgrad", "Русе": "Ruse",
             "Силистра": "Silistra", "Сливен": "Sliven", "Смолян": "Smolyan", "Софийска": "Sofia (province)",
             "Стара Загора": "Stara Zagora", "Търговище": "Targovishte", "Хасково": "Haskovo",
             "Шумен": "Shumen", "Ямбол": "Yambol"}

BG_TOTAL_RANGE = (20_000, 200_000)     # crimes against people and property a year
BG_MONTH_RANGE = (1_000, 20_000)       # all crimes registered in a month
MAX_REVISION = 0.05
MAX_STALENESS_YEARS = 3
FIRST_RUN_BULLETINS = 24               # monthly bulletins read on the first run
MAX_NEW_BULLETINS = 6                  # on later runs


class ValidationError(Exception):
    pass


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- yearly workbook

def parse_series(rows: list[list]) -> list[dict]:
    out = []
    for r in rows:
        r = [c for c in r if _text(c) != ""]
        m = re.match(r"(\d{4}) г", _text(r[0] if r else None))
        if m and len(r) > 2 and _num(r[1]) is not None and _num(r[2]) is not None:
            out.append({"year": int(m[1]), "registered": float(r[1]), "solved": float(r[2])})
    if len(out) < 5:
        raise ValidationError("Fewer than five years in the MVR sheet 'Общо състояние'.")
    return out


def _label_and_values(r: list) -> tuple[str, list[float]]:
    cells = [c for c in r if _text(c) != ""]
    label_i = next((i for i, c in enumerate(cells) if _num(c) is None and not re.fullmatch(r"[\d.]+", _text(c))), None)
    if label_i is None:
        return "", []
    vals = [_num(c) for c in cells[label_i + 1:]]
    return _text(cells[label_i]), [v for v in vals if v is not None]


def parse_kinds(rows: list[list], year: int) -> list[dict]:
    """Т1-крим columns: registered, of them unknown offender, per 100,000, solved, % solved, ..."""
    out, seen = [], set()
    for r in rows:
        label, vals = _label_and_values(r)
        if len(vals) < 5:
            continue
        for key, name, start in KINDS:
            if key not in seen and label.startswith(start):
                seen.add(key)
                out.append({"year": year, "kind": key, "name": name, "registered": vals[0],
                            "rate": vals[2], "solved": vals[3], "solved_pct": vals[4]})
                break
    if "total" not in seen:
        raise ValidationError("No 'Общ брой' row in MVR sheet Т1-крим.")
    return out


def parse_provinces(rows: list[list], year: int) -> list[dict]:
    out = []
    for r in rows:
        label, vals = _label_and_values(r)
        if label in PROVINCES and len(vals) >= 5:
            out.append({"year": year, "province": PROVINCES[label], "registered": vals[0],
                        "rate": vals[2], "solved": vals[3], "solved_pct": vals[4]})
    if len(out) != len(PROVINCES):
        raise ValidationError(f"Read {len(out)} of {len(PROVINCES)} provinces from MVR sheet Т2-крим.")
    return out


def workbooks(page: bytes) -> list[tuple[int, str]]:
    """(year, url) of every yearly .xlsx workbook listed, newest first."""
    found = []
    for href, label in mvr.links(page):
        m = re.search(r"Полицейска статистика (\d{4})", label)
        if m and href.lower().endswith(".xlsx"):
            found.append((int(m[1]), href))
    if not found:
        raise ValidationError("No yearly police statistics workbook (.xlsx) listed by MVR.")
    return sorted(set(found), reverse=True)


def read_year(url: str, year: int) -> tuple[list, list, list]:
    blob, _ = mvr.get(url)
    wb = read_workbook(blob)
    sheet = lambda name: next(v for k, v in wb.items() if k.strip() == name)  # noqa: E731
    series = parse_series(sheet("Общо състояние"))
    kinds = parse_kinds(sheet("Т1-крим"), year)
    provinces = parse_provinces(sheet("Т2-крим"), year)
    total = next(k for k in kinds if k["kind"] == "total")
    last = next((s for s in series if s["year"] == year), None)
    if last is None or last["registered"] != total["registered"]:
        raise ValidationError(f"MVR {year} total {total['registered']:g} does not match its own series.")
    return series, kinds, provinces


def fetch_yearly(stored_years: set[int]) -> tuple[list, list, list, dict]:
    """The newest workbook every run, and the one before it once, for the year-on-year columns."""
    page, _ = mvr.get(YEAR_PAGE)
    books = workbooks(page)
    year, url = books[0]
    series, kinds, provinces = read_year(url, year)
    for y2, url2 in books[1:2]:
        if y2 not in stored_years:
            _s, k2, p2 = read_year(url2, y2)
            kinds, provinces = k2 + kinds, p2 + provinces
    return series, kinds, provinces, {"year": year, "url": url}


# ---------------------------------------------------------------- monthly bulletins

def bulletin_links(page: bytes) -> list[tuple[int, str]]:
    out = []
    for href, label in mvr.links(page):
        if href.lower().endswith(".pdf") and label.lower().startswith("бюлетин"):
            out.append((mvr.upload_id(href), href))
    return sorted(set(out), reverse=True)


def parse_bulletin(text: str) -> dict:
    t = mvr.flat(text)
    my = re.search(r"ПРЕЗ (\w+) (\d{4}) ?г", t)
    if not my or my[1].lower() not in mvr.MONTHS_BG:
        raise ValidationError("No 'ПРЕЗ <month> <year> г.' in the bulletin title.")
    row = {"period": f"{my[2]}-{mvr.MONTHS_BG[my[1].lower()]:02d}"}
    for col, pat in MONTHLY_PATTERNS.items():
        m = re.search(pat, t)
        row[col] = mvr.num(m[1]) if m else ""
    if row["registered"] == "":
        raise ValidationError(f"No registered total in the bulletin for {row['period']}.")
    return row


def fetch_monthly(old: list[dict]) -> list[dict]:
    page, _ = mvr.get(MONTH_PAGE)
    links = bulletin_links(page)
    if not links:
        raise ValidationError("No monthly bulletins listed by MVR.")
    have = {int(r["upload_id"]) for r in old if r.get("upload_id")}
    todo = [lk for lk in links if lk[0] not in have][:MAX_NEW_BULLETINS if old else FIRST_RUN_BULLETINS]
    rows = {r["period"]: r for r in old}
    for uid, url in sorted(todo):
        blob, _ = mvr.get(url)
        try:
            r = parse_bulletin(mvr.pdf_text(blob))
        except ValidationError as e:
            print(f"Skipped bulletin {url}: {e}")
            continue
        r.update(upload_id=uid, url=url)
        old_r = rows.get(r["period"])
        if old_r is None or int(old_r.get("upload_id") or 0) < uid:
            rows[r["period"]] = r
    return sorted(rows.values(), key=lambda r: r["period"])


# ---------------------------------------------------------------- checks and storage

def validate_eu(rows: list[dict], old: list[dict], year: int) -> list[str]:
    bg = [r for r in rows if r["geo"] == "BG" and r["iccs"] == "ICCS0101" and r["unit"] == "P_HTHAB"]
    if not bg:
        raise ValidationError("No Bulgarian homicide rate in crim_off_cat.")
    if year - int(max(r["period"] for r in bg)) > MAX_STALENESS_YEARS:
        raise ValidationError("Bulgarian crim_off_cat figures are too old.")
    for r in bg:
        if not 0 <= r["value"] <= 20:
            raise ValidationError(f"BG homicide rate outside 0..20: {r}.")
    notes = []
    new = {(r["geo"], r["iccs"], r["unit"], r["period"]): r for r in rows}
    for o in old:
        if o["geo"] != "BG" or o["unit"] != "NR":
            continue
        n = new.get((o["geo"], o["iccs"], o["unit"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        if n["value"] != o["value"] and o["value"] > 50 and abs(n["value"] - o["value"]) / o["value"] > MAX_REVISION:
            raise ValidationError(f"Large revision {o} -> {n['value']}.")
    return notes


def validate_mvr(series: list[dict], monthly: list[dict], year: int) -> None:
    for s in series:
        if not BG_TOTAL_RANGE[0] <= s["registered"] <= BG_TOTAL_RANGE[1] or s["solved"] > s["registered"]:
            raise ValidationError(f"MVR yearly figure out of range: {s}.")
    if series and year - series[-1]["year"] > MAX_STALENESS_YEARS:
        raise ValidationError("MVR yearly workbook is too old.")
    for r in monthly:
        if not BG_MONTH_RANGE[0] <= float(r["registered"]) <= BG_MONTH_RANGE[1]:
            raise ValidationError(f"MVR monthly total out of range: {r}.")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{float(r[k]):.10g}" if isinstance(r.get(k), float) else r.get(k, "")) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    q = es.url(DS, EU_PARAMS)
    try:
        doc = es.download(q)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {q}", file=sys.stderr)
        return 1
    try:
        eu = sorted(({k: r[k] for k in ("geo", "iccs", "unit", "period", "value", "status")}
                     for r in es.rows(doc) if r["geo"] in es.EU_MEMBERS),
                    key=lambda r: (r["geo"], r["iccs"], r["unit"], r["period"]))
        notes = validate_eu(eu, es.load_csv(EU_CSV), now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    warnings = []
    yearly = None
    try:
        series, kinds, provinces, ymeta = fetch_yearly({int(r["year"]) for r in read_csv(TYPES_CSV)})
        validate_mvr(series, [], now.year)
        yearly = (series, kinds, provinces)
    except Exception as e:  # noqa: BLE001
        warnings.append(f"MVR yearly workbook: {e}")
    monthly = None
    try:
        monthly = fetch_monthly(read_csv(MONTHLY_CSV))
        validate_mvr([], monthly, now.year)
    except Exception as e:  # noqa: BLE001
        monthly = None
        warnings.append(f"MVR monthly bulletins: {e}")
    write(EU_CSV, eu, ["geo", "iccs", "unit", "period", "value", "status"])
    meta = {"institution": "Eurostat",
            "eu": {"dataset": DS, "dataset_label": doc.get("label", ""),
                   "eurostat_updated": doc.get("updated", ""), "query_url": q},
            "eurostat_updated": doc.get("updated", ""), "retrieved": now.strftime("%Y-%m-%d"),
            "mvr_yearly": old_meta.get("mvr_yearly", {}), "mvr_monthly": old_meta.get("mvr_monthly", {})}
    if yearly:
        series, kinds, provinces = yearly
        # Keep the kinds and provinces of earlier workbooks; this year's rows replace their own.
        new_years = {int(r["year"]) for r in kinds}
        keep = lambda path, rows: [r for r in read_csv(path) if int(r["year"]) not in new_years] + rows  # noqa: E731
        write(YEARS_CSV, series, YEARS_FIELDS)
        write(TYPES_CSV, sorted(keep(TYPES_CSV, kinds), key=lambda r: (int(r["year"]), r["kind"])), TYPES_FIELDS)
        write(PROV_CSV, sorted(keep(PROV_CSV, provinces), key=lambda r: (int(r["year"]), r["province"])), PROV_FIELDS)
        meta["mvr_yearly"] = {"institution": "Ministry of Interior (MVR)", "page": YEAR_PAGE,
                              **ymeta, "retrieved": now.strftime("%Y-%m-%d")}
    if monthly:
        write(MONTHLY_CSV, monthly, MONTHLY_FIELDS)
        meta["mvr_monthly"] = {"institution": "Ministry of Interior (MVR)", "page": MONTH_PAGE,
                               "latest_period": monthly[-1]["period"], "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = [r for r in eu if r["geo"] == "BG" and r["iccs"] == "ICCS0101" and r["unit"] == "NR"]
    print(f"Eurostat BG homicides latest {bg[-1]['period']}: {bg[-1]['value']:g}")
    if yearly:
        print(f"MVR yearly {ymeta['year']}: {yearly[0][-1]}")
    if monthly:
        print(f"MVR monthly: {[(r['period'], r['registered']) for r in monthly]}")
    for w in warnings:
        print(f"::warning::{w}. Kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
