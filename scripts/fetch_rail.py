"""Fetch rail safety statistics from Eurostat and NSI, validate, store.

Sources:
1. Eurostat tran_sf_railac (Rail accidents by type of accident), unit NR. Significant accidents
   as reported to the European Union Agency for Railways under the Railway Safety Directive.
   All accident types, all EU countries and the EU.
2. Eurostat tran_sf_railvi (Rail accidents victims by type of accident and category of persons
   involved), accident TOTAL, victim KIL (killed) and INJ_SRL (seriously injured), unit NR.
3. Eurostat rail_tf_trainmv (Goods and passenger train traffic performance), train TOTAL,
   unit THS_TRKM (thousand train-kilometres). Accidents per million train-km are our
   calculation, the same one Eurostat uses in its railway safety articles.
4. NSI workbooks Transport_2.1.2.6_en.xlsx (railway accidents by category, persons killed and
   injured, https://www.nsi.bg/en/statistical-data/367/1043) and Transport_2.1.2.5_en.xlsx
   (train-kilometres, 367/1044). We keep the "Total" row of the first and both train rows of
   the second.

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
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "rail"
ACC_CSV = DATA_DIR / "rail_accidents.csv"
VIC_CSV = DATA_DIR / "rail_victims.csv"
TKM_CSV = DATA_DIR / "train_km.csv"
NSI_CSV = DATA_DIR / "nsi_rail_accidents.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
SINCE = "2010"
ACC_DS, VIC_DS, TKM_DS = "tran_sf_railac", "tran_sf_railvi", "rail_tf_trainmv"
ACC_PARAMS = ([("unit", "NR"), ("sinceTimePeriod", SINCE)] + [("geo", g) for g in GEOS]
              + [("lang", "EN")])
VIC_PARAMS = ([("unit", "NR"), ("accident", "TOTAL"), ("victim", "KIL"), ("victim", "INJ_SRL"),
               ("sinceTimePeriod", SINCE)] + [("geo", g) for g in GEOS] + [("lang", "EN")])
# No geo filter: the API answers 500 when a requested country is missing from the table
# (Cyprus and Malta have no railways). The table is small; _rows keeps EU countries only.
TKM_PARAMS = [("unit", "THS_TRKM"), ("train", "TOTAL"), ("sinceTimePeriod", SINCE), ("lang", "EN")]
NSI_BASE = "https://www.nsi.bg/sites/default/files/files/data/timeseries/"
NSI_ACC = "Transport_2.1.2.6_en.xlsx"
NSI_TKM = "Transport_2.1.2.5_en.xlsx"
NSI_PAGES = {NSI_ACC: "https://www.nsi.bg/en/statistical-data/367/1043",
             NSI_TKM: "https://www.nsi.bg/en/statistical-data/367/1044"}
ACC_FIELDS = ["geo", "accident", "period", "value", "status"]
VIC_FIELDS = ["geo", "victim", "pers_cat", "period", "value", "status"]
TKM_FIELDS = ["geo", "period", "value", "status"]
NSI_FIELDS = ["period", "accidents", "killed", "injured", "goods_train_km", "passenger_train_km"]

BG_ACC_RANGE = (0, 500)
BG_TKM_RANGE = (5_000, 100_000)    # thousand train-km a year
MAX_STALENESS_YEARS = 3
MAX_REVISION = 0.25                 # share, change to a stored BG accident count above 4


class ValidationError(Exception):
    pass


def _rows(doc: dict, keys: list[str]) -> list[dict]:
    out = [{**{k: r[k] for k in keys}, "value": r["value"], "status": r["status"]}
           for r in es.rows(doc) if r["geo"] in GEOS]
    return sorted(out, key=lambda r: tuple(r[k] for k in keys))


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def _num(v) -> float | None:
    if _text(v) in ("-", "–"):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _years(row: list) -> dict[int, int]:
    """Column -> year for a header row with a year at the start of each group."""
    out, year = {}, None
    for j, v in enumerate(row):
        m = re.match(r"(\d{4})(\.0)?\*?$", _text(v))
        if m:
            year = int(m[1])
        if year and j > 0:
            out[j] = year
    return out


def parse_nsi(acc_rows: list[list], tkm_rows: list[list]) -> list[dict]:
    head = next(i for i, r in enumerate(acc_rows) if len(_years(r)) >= 3)
    cols, kinds = _years(acc_rows[head]), acc_rows[head + 1]
    total = next(r for r in acc_rows[head + 2:] if r and _text(r[0]) == "Total")
    by: dict[int, dict] = {}
    for j, y in cols.items():
        kind = _text(kinds[j] if j < len(kinds) else None).lower()
        key = ("accidents" if kind.startswith("accident") else "killed" if "killed" in kind
               else "injured" if kind.startswith("injur") else None)
        v = _num(total[j] if j < len(total) else None)
        if key and v is not None:
            by.setdefault(y, {"period": str(y)})[key] = v
    thead = next(i for i, r in enumerate(tkm_rows) if len(_years(r)) >= 3)
    tcols = _years(tkm_rows[thead])
    current = None
    for r in tkm_rows[thead + 1:]:
        label = _text(r[0] if r else None).lower()
        if label.startswith("goods"):
            current = "goods_train_km"
        elif label.startswith("passenger"):
            current = "passenger_train_km"
        elif label.startswith("trainkilomet") and current:
            for j, y in tcols.items():
                v = _num(r[j] if j < len(r) else None)
                if v is not None and y in by:
                    by[y][current] = v
    data = [r for r in by.values() if all(k in r for k in ("accidents", "killed", "injured"))]
    if not data:
        raise ValidationError("No years read from the NSI rail accident workbook.")
    return sorted(data, key=lambda r: r["period"])


def validate(acc: list[dict], tkm: list[dict], vic: list[dict], old_acc: list[dict],
             year: int) -> list[str]:
    tot = [r for r in acc if r["accident"] == "TOTAL"]
    bg = [r for r in tot if r["geo"] == "BG"]
    if not bg or not [r for r in tot if r["geo"] == "EU27_2020"]:
        raise ValidationError("No Bulgarian or EU accident total.")
    if not [r for r in tkm if r["geo"] == "BG"]:
        raise ValidationError("No Bulgarian train-km.")
    if not [r for r in vic if r["geo"] == "BG" and r["victim"] == "KIL"]:
        raise ValidationError("No Bulgarian rail deaths.")
    for r in bg:
        if not BG_ACC_RANGE[0] <= r["value"] <= BG_ACC_RANGE[1]:
            raise ValidationError(f"BG accidents outside {BG_ACC_RANGE}: {r}.")
    for r in tkm:
        if r["geo"] == "BG" and not BG_TKM_RANGE[0] <= r["value"] <= BG_TKM_RANGE[1]:
            raise ValidationError(f"BG train-km outside {BG_TKM_RANGE}: {r}.")
    if year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG accident figure is for {bg[-1]['period']}.")
    notes = []
    new = {(r["geo"], r["accident"], r["period"]): r for r in acc}
    for o in old_acc:
        if o["geo"] != "BG" or o["accident"] != "TOTAL":
            continue
        n = new.get((o["geo"], o["accident"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        if n["value"] != o["value"]:
            if o["value"] > 4 and abs(n["value"] - o["value"]) / o["value"] > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG accidents {o['period']}: {o['value']} -> {n['value']}")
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


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.10g}" if isinstance(r.get(k), float) else r.get(k, "")) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    queries = {name: es.url(ds, p) for name, ds, p in
               (("acc", ACC_DS, ACC_PARAMS), ("vic", VIC_DS, VIC_PARAMS), ("tkm", TKM_DS, TKM_PARAMS))}
    docs = {}
    try:
        for name, q in queries.items():
            docs[name] = es.download(q)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {queries.get(name)}", file=sys.stderr)
        return 1
    nsi, nsi_stamp, nsi_error = [], "", ""
    try:
        acc_blob, nsi_stamp = download_bytes(NSI_BASE + NSI_ACC)
        tkm_blob, _ = download_bytes(NSI_BASE + NSI_TKM)
        nsi = parse_nsi(next(iter(read_workbook(acc_blob).values())),
                        next(iter(read_workbook(tkm_blob).values())))
    except Exception as e:  # noqa: BLE001
        nsi_error = str(e)
        print(f"NSI FAILED: {e}", file=sys.stderr)
    try:
        acc = _rows(docs["acc"], ["geo", "accident", "period"])
        vic = _rows(docs["vic"], ["geo", "victim", "pers_cat", "period"])
        tkm = _rows(docs["tkm"], ["geo", "period"])
        notes = validate(acc, tkm, vic, es.load_csv(ACC_CSV), now.year)
    except (ValidationError, KeyError, ValueError, StopIteration) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    write(ACC_CSV, acc, ACC_FIELDS)
    write(VIC_CSV, vic, VIC_FIELDS)
    write(TKM_CSV, tkm, TKM_FIELDS)
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    if nsi:
        write(NSI_CSV, nsi, NSI_FIELDS)
        nsi_meta = {"institution": "National Statistical Institute (NSI)",
                    "files": [NSI_ACC, NSI_TKM], "urls": [NSI_BASE + NSI_ACC, NSI_BASE + NSI_TKM],
                    "pages": [NSI_PAGES[NSI_ACC], NSI_PAGES[NSI_TKM]],
                    "file_last_modified": nsi_stamp, "retrieved": now.strftime("%Y-%m-%d")}
    else:
        nsi_meta = old_meta.get("nsi", {})
    meta = {
        "institution": "Eurostat",
        "accidents": {"dataset": ACC_DS, "dataset_label": docs["acc"].get("label", ""),
                      "eurostat_updated": docs["acc"].get("updated", ""), "query_url": queries["acc"]},
        "victims": {"dataset": VIC_DS, "dataset_label": docs["vic"].get("label", ""),
                    "eurostat_updated": docs["vic"].get("updated", ""), "query_url": queries["vic"]},
        "train_km": {"dataset": TKM_DS, "dataset_label": docs["tkm"].get("label", ""),
                     "eurostat_updated": docs["tkm"].get("updated", ""), "query_url": queries["tkm"]},
        "eurostat_updated": docs["acc"].get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "nsi": nsi_meta,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = [r for r in acc if r["geo"] == "BG" and r["accident"] == "TOTAL"]
    print(f"BG rail accidents {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']:g}. "
          f"NSI years: {[r['period'] for r in nsi]}")
    if nsi_error:
        print("::warning::NSI rail workbooks could not be read; kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
