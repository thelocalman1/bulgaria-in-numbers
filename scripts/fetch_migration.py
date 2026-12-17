"""Fetch Bulgaria's international migration from NSI, validate, store.

Sources (National Statistical Institute, page "Migration",
https://www.nsi.bg/en/statistical-data/208):
1. Pop_5.7_Migration_DR_EN.xlsx, "International migration by age and sex", 2010 on. Three
   columns a year: immigrants, emigrants, migration increase (net). We keep the totals for
   both sexes, men and women, and the age groups of the latest year.
2. Pop_5.8_Migration_DR_EN.xlsx, "International migration by age and citizenship of migrants",
   one sheet a year from 2012. We keep the "Total" row: immigrants and emigrants who are
   Bulgarian citizens, citizens of other EU countries and of non-EU countries.

NSI counts a person as a migrant when they declare that their present address moves from
Bulgaria to abroad, or from abroad to Bulgaria. People who leave without declaring it are
not counted, which is why NSI's emigration figures are low.

The EU comparison on the page uses Eurostat demo_gind (CNMIGRATRT), already stored by
fetch_population.py, so nothing is fetched from Eurostat here.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "migration"
YEARS_CSV = DATA_DIR / "international_migration.csv"
AGE_CSV = DATA_DIR / "international_migration_by_age.csv"
CIT_CSV = DATA_DIR / "international_migration_by_citizenship.csv"
META_PATH = DATA_DIR / "meta.json"
BASE = "https://www.nsi.bg/sites/default/files/files/data/timeseries/"
AGE_FILE = "Pop_5.7_Migration_DR_EN.xlsx"
CIT_FILE = "Pop_5.8_Migration_DR_EN.xlsx"
NSI_PAGE = "https://www.nsi.bg/en/statistical-data/208"
AGE_PAGE = "https://www.nsi.bg/en/statistical-data/208/657"
CIT_PAGE = "https://www.nsi.bg/en/statistical-data/208/656"

YEAR_FIELDS = ["year", "sex", "immigrants", "emigrants", "net"]
AGE_FIELDS = ["year", "age", "immigrants", "emigrants", "net"]
CIT_FIELDS = ["year", "flow", "total", "bulgarian", "other", "eu", "non_eu"]

# Validation.
FLOW_RANGE = (1_000, 200_000)      # immigrants or emigrants in a year, both sexes
MAX_REVISION = 0.05                # share of a stored yearly total
MAX_STALENESS_YEARS = 2            # latest year may be at most this many years before today


class ValidationError(Exception):
    pass


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(" ", "").replace(",", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", s):
            return float(s)
    return None


def _label(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _age(v) -> str:
    return re.sub(r"\s*([-+])\s*", r"\1", _label(v))


def parse_by_age(rows: list[list]) -> tuple[list[dict], list[dict]]:
    """Return (yearly totals by sex, age groups for every year) from Pop_5.7."""
    head = next((i for i, r in enumerate(rows)
                 if sum(1 for c in r if _num(c) and 1990 < _num(c) < 2100) >= 2), None)
    if head is None:
        raise ValidationError(f"No row of years found in {AGE_FILE}.")
    cols = {int(_num(c)): j for j, c in enumerate(rows[head]) if _num(c) and 1990 < _num(c) < 2100}
    sub = [_label(c).lower() for c in rows[head + 1]]
    for y, j in cols.items():
        if not (sub[j].startswith("immigrants") and sub[j + 1].startswith("emigrants")
                and sub[j + 2].startswith("migration")):
            raise ValidationError(f"Unexpected column labels for {y} in {AGE_FILE}: {sub[j:j + 3]}.")
    totals, ages, sex = [], [], None
    for r in rows[head + 2:]:
        if not r or not _label(r[0]):
            continue
        lab = _label(r[0])
        if lab.lower() in ("total", "male", "female"):
            sex = lab.lower()
            age = None
        elif sex and re.fullmatch(r"\d+\s*-\s*\d+|\d+\s*\+", lab):
            age = _age(lab)
        else:
            continue
        for y, j in cols.items():
            vals = [_num(r[j + k]) if j + k < len(r) else None for k in range(3)]
            if None in vals:
                continue
            rec = {"year": y, "immigrants": vals[0], "emigrants": vals[1], "net": vals[2]}
            if age is None:
                totals.append({**rec, "sex": sex})
            elif sex == "total":
                ages.append({**rec, "age": age})
    if not totals:
        raise ValidationError(f"No totals read from {AGE_FILE}.")
    totals.sort(key=lambda r: (r["year"], YEAR_ORDER[r["sex"]]))
    ages.sort(key=lambda r: (r["year"], int(re.match(r"\d+", r["age"])[0])))
    return totals, ages


YEAR_ORDER = {"total": 0, "male": 1, "female": 2}


def parse_citizenship(book: dict[str, list[list]]) -> list[dict]:
    """The 'Total' row of each yearly sheet of Pop_5.8: immigrants then emigrants, each
    split into total, Bulgarian, other, of which EU and non-EU."""
    out = []
    for name, rows in book.items():
        m = re.fullmatch(r"\s*(\d{4})\s*", name)
        if not m:
            continue
        y = int(m[1])
        tot = next((r for r in rows if r and _label(r[0]).lower() == "total"), None)
        if tot is None:
            raise ValidationError(f"No 'Total' row in sheet {name} of {CIT_FILE}.")
        vals = [_num(c) for c in tot[1:11]]
        if len(vals) < 10 or None in vals:
            raise ValidationError(f"Incomplete 'Total' row in sheet {name} of {CIT_FILE}: {tot}.")
        for flow, v in (("immigrants", vals[:5]), ("emigrants", vals[5:10])):
            if abs(v[1] + v[2] - v[0]) > 1 or abs(v[3] + v[4] - v[2]) > 1:
                raise ValidationError(f"Citizenship parts do not add up, {flow} {y}: {v}.")
            out.append({"year": y, "flow": flow, "total": v[0], "bulgarian": v[1], "other": v[2],
                        "eu": v[3], "non_eu": v[4]})
    if not out:
        raise ValidationError(f"No yearly sheets read from {CIT_FILE}.")
    out.sort(key=lambda r: (r["year"], r["flow"] != "immigrants"))
    return out


def load_years() -> list[dict]:
    if not YEARS_CSV.exists():
        return []
    with YEARS_CSV.open(newline="") as f:
        return [{**r, "year": int(r["year"]), **{k: float(r[k]) for k in ("immigrants", "emigrants", "net")}}
                for r in csv.DictReader(f)]


def validate(totals: list[dict], cit: list[dict], old: list[dict], today: date) -> list[str]:
    notes = []
    both = [r for r in totals if r["sex"] == "total"]
    if not both:
        raise ValidationError("No totals for both sexes.")
    for r in both:
        for k in ("immigrants", "emigrants"):
            if not FLOW_RANGE[0] <= r[k] <= FLOW_RANGE[1]:
                raise ValidationError(f"{k} outside {FLOW_RANGE}: {r}.")
        if abs(r["immigrants"] - r["emigrants"] - r["net"]) > 1:
            raise ValidationError(f"Net migration is not immigrants minus emigrants: {r}.")
    by_year = {r["year"]: r for r in both}
    for y in by_year:
        parts = [r for r in totals if r["year"] == y and r["sex"] != "total"]
        if len(parts) == 2 and abs(sum(p["immigrants"] for p in parts) - by_year[y]["immigrants"]) > 1:
            raise ValidationError(f"Men and women do not add up to the total in {y}.")
    for c in cit:
        t = by_year.get(c["year"])
        if t and abs(t[c["flow"]] - c["total"]) > 1:
            raise ValidationError(f"{CIT_FILE} and {AGE_FILE} disagree on {c['flow']} in {c['year']}: "
                                  f"{c['total']} vs {t[c['flow']]}.")
    latest = max(by_year)
    if today.year - latest > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest year {latest} is too old.")
    for o in old:
        if o["sex"] != "total" or o["year"] not in by_year:
            continue
        n = by_year[o["year"]]
        for k in ("immigrants", "emigrants"):
            if o[k] and abs(n[k] - o[k]) / o[k] > MAX_REVISION:
                raise ValidationError(f"{k} for {o['year']} revised from {o[k]:.0f} to {n[k]:.0f}.")
    old_years = {o["year"] for o in old}
    if old and latest not in old_years:
        notes.append(f"NEW YEAR {latest}: immigrants {by_year[latest]['immigrants']:.0f}, "
                     f"emigrants {by_year[latest]['emigrants']:.0f}.")
    return notes


def download_bytes(url: str, tries: int = 4) -> tuple[bytes, str]:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read(), r.headers.get("Last-Modified", "")
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))
    raise RuntimeError("unreachable")


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.0f}" if isinstance(r[k], float) else r[k]) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        age_blob, age_mod = download_bytes(BASE + AGE_FILE)
        cit_blob, cit_mod = download_bytes(BASE + CIT_FILE)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        totals, ages = parse_by_age(next(iter(read_workbook(age_blob).values())))
        cit = parse_citizenship(read_workbook(cit_blob))
        notes = validate(totals, cit, load_years(), now.date())
    except (ValidationError, KeyError, ValueError, IndexError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _write(YEARS_CSV, totals, YEAR_FIELDS)
    _write(AGE_CSV, ages, AGE_FIELDS)
    _write(CIT_CSV, cit, CIT_FIELDS)
    meta = {
        "institution": "National Statistical Institute (NSI)",
        "page": NSI_PAGE,
        "age": {"file": AGE_FILE, "url": BASE + AGE_FILE, "page": AGE_PAGE,
                "title": "International migration by age and sex", "file_last_modified": age_mod},
        "citizenship": {"file": CIT_FILE, "url": BASE + CIT_FILE, "page": CIT_PAGE,
                        "title": "International migration by age and citizenship of migrants",
                        "file_last_modified": cit_mod},
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    t = [r for r in totals if r["sex"] == "total"][-1]
    print(f"BG international migration {totals[0]['year']} to {t['year']}: immigrants {t['immigrants']:.0f}, "
          f"emigrants {t['emigrants']:.0f}, net {t['net']:+.0f}. Citizenship years: "
          f"{len({c['year'] for c in cit})}.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
