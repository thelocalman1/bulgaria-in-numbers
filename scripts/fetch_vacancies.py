"""Fetch job vacancy statistics from Eurostat and NSI, validate, store.

Sources:
1. Eurostat jvs_q_r21 (Job vacancy statistics by NACE Rev. 2.1 activity, quarterly), indic_em JVR
   (job vacancy rate), nace_r2_1 B-T (industry, construction and services), sizeclas TOTAL,
   s_adj NSA (not seasonally adjusted, the series Eurostat's quarterly news release quotes).
   All EU countries, the EU and the euro area (EA21). It replaced jvs_q_nace2, which stopped
   at 2025-Q4 when the statistics moved to NACE Rev. 2.1.
2. The same dataset for Bulgaria only, every activity, for the rate by sector.
3. NSI (National Statistical Institute) workbook Labour_1.1.3_EN.xlsx, "Job vacancies,
   occupied posts and job vacancy rate at the end of the quarter", page
   https://www.nsi.bg/en/statistical-data/177/568. We keep the "Total" rows: the number of
   vacancies, the number of occupied posts and the rate. "*" after a year marks preliminary data.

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
import eurostat as es  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "vacancies"
RATE_CSV = DATA_DIR / "job_vacancy_rate.csv"
SECTOR_CSV = DATA_DIR / "job_vacancy_rate_bg_sectors.csv"
NSI_CSV = DATA_DIR / "nsi_job_vacancies.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "jvs_q_r21"
EA = "EA21"
GEOS = es.EU_MEMBERS + ["EU27_2020", EA]
SINCE = "2010-Q1"
PARAMS = ([("indic_em", "JVR"), ("nace_r2_1", "B-T"), ("sizeclas", "TOTAL"), ("s_adj", "NSA"),
           ("sinceTimePeriod", SINCE)] + [("geo", g) for g in GEOS] + [("lang", "EN")])
SECTOR_PARAMS = [("indic_em", "JVR"), ("sizeclas", "TOTAL"), ("s_adj", "NSA"), ("geo", "BG"),
                 ("lastTimePeriod", "1"), ("lang", "EN")]
NSI_FILE = "Labour_1.1.3_EN.xlsx"
NSI_URL = "https://www.nsi.bg/sites/default/files/files/data/timeseries/" + NSI_FILE
NSI_PAGE = "https://www.nsi.bg/en/statistical-data/177/568"
NSI_BLOCKS = ["vacancies", "occupied", "rate"]   # the three "Total" rows, in sheet order
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}
CYR = str.maketrans({"І": "I", "Х": "X", "У": "V"})
FIELDS = ["geo", "period", "value", "status"]
SECTOR_FIELDS = ["code", "label", "period", "value", "status"]
NSI_FIELDS = ["period", "vacancies", "occupied", "rate", "status"]

RATE_RANGE = (0.0, 15.0)
MAX_JUMP = 1.5        # percentage points, BG quarter on quarter, new quarters only
MAX_REVISION = 1.0    # percentage points, change to a stored BG value
MAX_STALENESS_DAYS = 300
NSI_VACANCY_RANGE = (2_000, 150_000)


class ValidationError(Exception):
    pass


def quarter_start(period: str) -> date:
    y, q = period.split("-Q")
    return date(int(y), 3 * int(q) - 2, 1)


def select(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in GEOS]
    out.sort(key=lambda r: (r["geo"], r["period"]))
    return out


def sectors(doc: dict) -> list[dict]:
    labels = doc["dimension"]["nace_r2_1"]["category"]["label"]
    out = [{"code": r["nace_r2_1"], "label": labels.get(r["nace_r2_1"], r["nace_r2_1"]),
            "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in es.rows(doc) if r["status"] != "c"]
    return sorted(out, key=lambda r: r["code"])


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def parse_nsi(rows: list[list]) -> list[dict]:
    """The sheet has three blocks (vacancies, occupied posts, rate), each with a year row,
    a row of Roman quarter numerals and then one row per activity, "Total" first."""
    blocks = []
    for i, r in enumerate(rows):
        if _text(r[0] if r else None) == "Total":
            blocks.append(i)
    if len(blocks) < 3:
        raise ValidationError(f"Expected three 'Total' rows in {NSI_FILE}, found {len(blocks)}.")
    out: dict[str, dict] = {}
    for name, ti in zip(NSI_BLOCKS, blocks[:3]):
        years, quarters = rows[ti - 2], rows[ti - 1]
        year, flag = None, False
        for j in range(1, max(len(years), len(quarters))):
            y = _text(years[j] if j < len(years) else None)
            m = re.match(r"(\d{4})(\.0)?(\*?)$", y)
            if m:
                year, flag = int(m[1]), bool(m[3])
            q = _text(quarters[j] if j < len(quarters) else None).translate(CYR)
            if not year or q not in ROMAN:
                continue
            v = rows[ti][j] if j < len(rows[ti]) else None
            try:
                val = float(v)
            except (TypeError, ValueError):
                continue
            period = f"{year}-Q{ROMAN[q]}"
            rec = out.setdefault(period, {"period": period, "status": "p" if flag else ""})
            rec[name] = val
    data = [r for r in out.values() if all(k in r for k in NSI_BLOCKS)]
    if not data:
        raise ValidationError(f"No quarters read from {NSI_FILE}.")
    return sorted(data, key=lambda r: r["period"])


def load_nsi_csv() -> list[dict]:
    if not NSI_CSV.exists():
        return []
    with NSI_CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def validate(rates: list[dict], old: list[dict], nsi: list[dict], today: date) -> list[str]:
    for g in ("BG", "EU27_2020", EA):
        if not [r for r in rates if r["geo"] == g]:
            raise ValidationError(f"No job vacancy rate for {g}.")
    for r in rates:
        if not RATE_RANGE[0] <= r["value"] <= RATE_RANGE[1]:
            raise ValidationError(f"Rate outside {RATE_RANGE}: {r}.")
    bg = [r for r in rates if r["geo"] == "BG"]
    age = (today - quarter_start(bg[-1]["period"])).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG quarter {bg[-1]['period']} is {age} days old.")
    notes = []
    stored = {(o["geo"], o["period"]): o for o in old}
    for a, b in zip(bg, bg[1:]):
        if abs(b["value"] - a["value"]) > MAX_JUMP:
            msg = f"BG rate moved {a['value']} -> {b['value']} in {b['period']}."
            if old and ("BG", b["period"]) not in stored:
                raise ValidationError(msg)
            notes.append("CHECK " + msg)
    new = {(r["geo"], r["period"]): r for r in rates}
    for key, o in stored.items():
        n = new.get(key)
        if n is None:
            if o["geo"] == "BG":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9 and o["geo"] == "BG":
            if diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {o['period']}: {o['value']} -> {n['value']}")
    for r in nsi:
        if not NSI_VACANCY_RANGE[0] <= r["vacancies"] <= NSI_VACANCY_RANGE[1]:
            raise ValidationError(f"NSI vacancies outside {NSI_VACANCY_RANGE}: {r}.")
        if not RATE_RANGE[0] <= r["rate"] <= RATE_RANGE[1]:
            raise ValidationError(f"NSI rate outside {RATE_RANGE}: {r}.")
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


def main() -> int:
    now = datetime.now(timezone.utc)
    q = es.url(DATASET, PARAMS)
    sq = es.url(DATASET, SECTOR_PARAMS)
    try:
        doc = es.download(q)
        sdoc = es.download(sq)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {q}", file=sys.stderr)
        return 1
    nsi, nsi_modified, nsi_error = [], "", ""
    try:
        blob, nsi_modified = download_bytes(NSI_URL)
        wb = read_workbook(blob)
        nsi = parse_nsi(next(iter(wb.values())))
    except Exception as e:  # noqa: BLE001
        # The Eurostat part is the main series; NSI failing keeps the last stored NSI file.
        nsi_error = str(e)
        print(f"NSI FAILED: {e}\nURL: {NSI_URL}", file=sys.stderr)
    try:
        rates = select(es.rows(doc))
        sec = sectors(sdoc)
        notes = validate(rates, es.load_csv(RATE_CSV), nsi, now.date())
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        print("Dimensions:", {k: list(doc["dimension"][k]["category"]["index"])[:12]
                              for k in doc.get("id", [])}, file=sys.stderr)
        return 2
    es.write_csv(RATE_CSV, rates, FIELDS)
    if sec:
        with SECTOR_CSV.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SECTOR_FIELDS)
            w.writeheader()
            for r in sec:
                w.writerow({**r, "value": f"{r['value']:g}"})
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    if nsi:
        with NSI_CSV.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=NSI_FIELDS)
            w.writeheader()
            for r in nsi:
                w.writerow({"period": r["period"], "vacancies": f"{r['vacancies']:.0f}",
                            "occupied": f"{r['occupied']:.0f}", "rate": f"{r['rate']:g}",
                            "status": r["status"]})
        nsi_meta = {"institution": "National Statistical Institute (NSI)", "file": NSI_FILE,
                    "url": NSI_URL, "page": NSI_PAGE, "file_last_modified": nsi_modified,
                    "retrieved": now.strftime("%Y-%m-%d")}
    else:
        nsi_meta = old_meta.get("nsi", {})
    meta = {
        "institution": "Eurostat",
        "dataset": DATASET,
        "dataset_label": doc.get("label", ""),
        "series": "Job vacancy rate (JVR), industry, construction and services (B-T), all size "
                  "classes (TOTAL), not seasonally adjusted (NSA)",
        "euro_area_code": EA,
        "eurostat_updated": doc.get("updated", ""),
        "query_url": q,
        "sector_query_url": sq,
        "retrieved": now.strftime("%Y-%m-%d"),
        "nsi": nsi_meta,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = [r for r in rates if r["geo"] == "BG"]
    for n in notes:
        print(n)
    print(f"BG job vacancy rate {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']}%. "
          f"Sectors: {len(sec)}. NSI quarters: {len(nsi)}"
          + (f" (latest {nsi[-1]['period']}, {nsi[-1]['vacancies']:.0f} vacancies)" if nsi else ""))
    if nsi_error:
        print("::warning::NSI job vacancy workbook could not be read; kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
