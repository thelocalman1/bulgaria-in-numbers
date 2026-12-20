"""Fetch government debt, deficit, revenue and spending for Bulgaria and the EU, validate, store.

The Ministry of Finance publishes the monthly budget figures on minfin.bg, but the site sits
behind a bot check that turns away automatic downloads (tested from GitHub Actions on
Dec 20, 2026, including the PDF files). The same figures, on the EU's common method, reach
Eurostat from the Ministry of Finance and the National Statistical Institute, so this page uses
Eurostat, plus the IMF's forecasts.

Sources:
1. Eurostat gov_10q_ggdebt (Quarterly government debt), na_item GD (consolidated gross debt),
   sector S13 (general government), unit PC_GDP (% of GDP). All EU countries, EU27_2020, EA21.
2. Eurostat gov_10dd_edpt1 (Government deficit/surplus, debt and associated data), the annual
   figures the EU uses for its 3% deficit and 60% debt rules: na_item B9 (net lending (+) /
   net borrowing (-)) and GD, sector S13, unit PC_GDP. All EU countries, EU27_2020, EA21.
3. Eurostat gov_10a_main (Government revenue, expenditure and main aggregates), na_item TR
   (total revenue) and TE (total expenditure), sector S13, unit PC_GDP. Bulgaria and EU27_2020.
4. Eurostat gov_10a_exp (General government expenditure by function, COFOG), na_item TE,
   sector S13, unit PC_TOT (% of total spending), the ten main functions GF01 to GF10.
   Bulgaria and EU27_2020.
5. IMF World Economic Outlook (WEO) through the IMF SDMX API, Bulgaria (BGR):
   GGXWDG_NGDP (general government gross debt, % of GDP) and GGXCNL_NGDP (net lending /
   borrowing, % of GDP). Years after LATEST_ACTUAL_ANNUAL_DATA are IMF projections. If the IMF
   fails, the last stored copy stays and the Eurostat part still publishes.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "public-finances"
DEBT_Q_CSV = DATA_DIR / "debt_quarterly.csv"
EDP_CSV = DATA_DIR / "deficit_debt_yearly.csv"
MAIN_CSV = DATA_DIR / "revenue_spending.csv"
COFOG_CSV = DATA_DIR / "spending_by_function.csv"
IMF_CSV = DATA_DIR / "imf_forecasts.csv"
META_PATH = DATA_DIR / "meta.json"

EA = "EA21"
GEOS = es.EU_MEMBERS + ["EU27_2020", EA]
DEBT_Q = ("gov_10q_ggdebt", [("unit", "PC_GDP"), ("sector", "S13"), ("na_item", "GD"),
                             ("sinceTimePeriod", "2010-Q1")] + [("geo", g) for g in GEOS] + [("lang", "EN")])
EDP = ("gov_10dd_edpt1", [("unit", "PC_GDP"), ("sector", "S13"), ("na_item", "B9"), ("na_item", "GD"),
                          ("sinceTimePeriod", "2000")] + [("geo", g) for g in GEOS] + [("lang", "EN")])
MAIN = ("gov_10a_main", [("unit", "PC_GDP"), ("sector", "S13"), ("na_item", "TR"), ("na_item", "TE"),
                         ("sinceTimePeriod", "2000"), ("geo", "BG"), ("geo", "EU27_2020"), ("lang", "EN")])
FUNCTIONS = [f"GF{i:02d}" for i in range(1, 11)]
COFOG = ("gov_10a_exp", [("unit", "PC_TOT"), ("sector", "S13"), ("na_item", "TE"), ("lastTimePeriod", "4"),
                         ("geo", "BG"), ("geo", "EU27_2020"), ("lang", "EN")] + [("cofog99", c) for c in FUNCTIONS])
IMF_URL = "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR.GGXWDG_NGDP+GGXCNL_NGDP.A"
IMF_PAGE = "https://data.imf.org/en/datasets/IMF.RES:WEO"
IMF_INDICATORS = {"GGXWDG_NGDP": "debt", "GGXCNL_NGDP": "balance"}

FIELDS = ["geo", "item", "period", "value", "status"]
COFOG_FIELDS = ["geo", "code", "label", "period", "value", "status"]
IMF_FIELDS = ["indicator", "period", "value", "projection"]

DEBT_RANGE = (0.0, 250.0)          # % of GDP, any EU country
BALANCE_RANGE = (-35.0, 20.0)      # % of GDP
SHARE_RANGE = (0.0, 60.0)          # % of total spending, one function
MAX_DEBT_JUMP_Q = 6.0              # pp, BG quarter on quarter, new quarters only
MAX_REVISION = 2.0                 # pp, change to a stored BG value
MAX_STALENESS_DAYS = 330           # latest BG debt quarter
MAX_STALENESS_YEARS = 2            # latest BG yearly deficit


class ValidationError(Exception):
    pass


def quarter_start(period: str) -> date:
    y, q = period.split("-Q")
    return date(int(y), 3 * int(q) - 2, 1)


def pick(raw: list[dict], item_key: str = "na_item") -> list[dict]:
    out = [{"geo": r["geo"], "item": r[item_key], "period": r["period"], "value": r["value"],
            "status": r["status"]} for r in raw if r["geo"] in GEOS]
    return sorted(out, key=lambda r: (r["geo"], r["item"], r["period"]))


def cofog_rows(doc: dict) -> list[dict]:
    labels = doc["dimension"]["cofog99"]["category"]["label"]
    out = [{"geo": r["geo"], "code": r["cofog99"], "label": labels.get(r["cofog99"], r["cofog99"]),
            "period": r["period"], "value": r["value"], "status": r["status"]} for r in es.rows(doc)]
    # Keep only years where Bulgaria has all ten functions.
    years = [p for p in {r["period"] for r in out}
             if len({r["code"] for r in out if r["geo"] == "BG" and r["period"] == p}) == len(FUNCTIONS)]
    out = [r for r in out if r["period"] in years]
    return sorted(out, key=lambda r: (r["geo"], r["period"], r["code"]))


def parse_imf(text: str) -> tuple[list[dict], dict]:
    rows, info = [], {}
    for r in csv.DictReader(io.StringIO(text)):
        name = IMF_INDICATORS.get(r.get("INDICATOR", ""))
        if not name or not r.get("OBS_VALUE"):
            continue
        last = r.get("LATEST_ACTUAL_ANNUAL_DATA", "")
        rows.append({"indicator": name, "period": r["TIME_PERIOD"], "value": round(float(r["OBS_VALUE"]), 1),
                     "projection": "1" if last and r["TIME_PERIOD"] > last else ""})
        info.setdefault("latest_actual", {})[name] = last
        info["publication_date"] = (r.get("PUBLICATION_DATE") or "")[:10]
        info["series_names"] = {**info.get("series_names", {}), name: r.get("SERIES_NAME", "")}
    if not rows:
        raise ValidationError("No IMF WEO rows for Bulgaria.")
    return sorted(rows, key=lambda r: (r["indicator"], r["period"])), info


def series(rows: list[dict], geo: str, item: str) -> list[dict]:
    return [r for r in rows if r["geo"] == geo and r["item"] == item]


def check_revisions(new: list[dict], old: list[dict], label: str, notes: list[str]) -> None:
    stored = {(o["geo"], o["item"], o["period"]): o for o in old}
    now = {(r["geo"], r["item"], r["period"]): r for r in new}
    for key, o in stored.items():
        if o["geo"] != "BG":
            continue
        n = now.get(key)
        if n is None:
            raise ValidationError(f"{label}: stored BG point disappeared: {o}.")
        d = abs(n["value"] - o["value"])
        if d > MAX_REVISION:
            raise ValidationError(f"{label}: large revision {o} -> {n['value']}.")
        if d > 1e-9:
            notes.append(f"Revised {label} BG {o['item']} {o['period']}: {o['value']} -> {n['value']}")


def validate(debt_q, edp, main, cofog, old_debt_q, old_edp, today: date) -> list[str]:
    notes: list[str] = []
    for g in ("BG", "EU27_2020"):
        if not series(debt_q, g, "GD"):
            raise ValidationError(f"No quarterly debt for {g}.")
        for item in ("B9", "GD"):
            if not series(edp, g, item):
                raise ValidationError(f"No yearly {item} for {g}.")
        for item in ("TR", "TE"):
            if not series(main, g, item):
                raise ValidationError(f"No yearly {item} for {g}.")
    for r in debt_q + [r for r in edp if r["item"] == "GD"]:
        if not DEBT_RANGE[0] <= r["value"] <= DEBT_RANGE[1]:
            raise ValidationError(f"Debt outside {DEBT_RANGE}: {r}.")
    for r in edp:
        if r["item"] == "B9" and not BALANCE_RANGE[0] <= r["value"] <= BALANCE_RANGE[1]:
            raise ValidationError(f"Balance outside {BALANCE_RANGE}: {r}.")
    for r in main:
        if not 10.0 <= r["value"] <= 70.0:
            raise ValidationError(f"Revenue or spending outside 10..70% of GDP: {r}.")
    for r in cofog:
        if not SHARE_RANGE[0] <= r["value"] <= SHARE_RANGE[1]:
            raise ValidationError(f"Spending share outside {SHARE_RANGE}: {r}.")
    bg = series(debt_q, "BG", "GD")
    age = (today - quarter_start(bg[-1]["period"])).days
    if age > MAX_STALENESS_DAYS:
        raise ValidationError(f"Latest BG debt quarter {bg[-1]['period']} is {age} days old.")
    last_year = int(series(edp, "BG", "B9")[-1]["period"])
    if today.year - 1 - last_year > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG yearly deficit is for {last_year}.")
    stored = {(o["period"]) for o in old_debt_q if o["geo"] == "BG"}
    for a, b in zip(bg, bg[1:]):
        if abs(b["value"] - a["value"]) > MAX_DEBT_JUMP_Q:
            msg = f"BG debt moved {a['value']} -> {b['value']} in {b['period']}."
            if old_debt_q and b["period"] not in stored:
                raise ValidationError(msg)
            notes.append("CHECK " + msg)
    check_revisions(debt_q, old_debt_q, "quarterly debt", notes)
    check_revisions(edp, old_edp, "yearly deficit and debt", notes)
    return notes


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: r.get(k, "") for k in fields}, "value": f"{r['value']:g}"})


def download_text(url: str, tries: int = 4) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0",
                                                       "Accept": "application/vnd.sdmx.data+csv"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read().decode("utf-8")
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def main() -> int:
    now = datetime.now(timezone.utc)
    urls = {k: es.url(ds, p) for k, (ds, p) in
            {"debt_q": DEBT_Q, "edp": EDP, "main": MAIN, "cofog": COFOG}.items()}
    docs = {}
    try:
        for k, u in urls.items():
            docs[k] = es.download(u)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {urls.get(k)}", file=sys.stderr)
        return 1
    imf, imf_info, imf_error = [], {}, ""
    try:
        imf, imf_info = parse_imf(download_text(IMF_URL))
    except Exception as e:  # noqa: BLE001
        imf_error = str(e)
        print(f"IMF FAILED: {e}\nURL: {IMF_URL}", file=sys.stderr)
    try:
        debt_q = pick(es.rows(docs["debt_q"]))
        edp = pick(es.rows(docs["edp"]))
        main_rows = pick(es.rows(docs["main"]))
        cofog = cofog_rows(docs["cofog"])
        notes = validate(debt_q, edp, main_rows, cofog, load(DEBT_Q_CSV), load(EDP_CSV), now.date())
        for r in imf:
            rng = DEBT_RANGE if r["indicator"] == "debt" else BALANCE_RANGE
            if not rng[0] <= r["value"] <= rng[1]:
                raise ValidationError(f"IMF value outside {rng}: {r}.")
    except (ValidationError, KeyError, ValueError, IndexError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write(DEBT_Q_CSV, debt_q, FIELDS)
    write(EDP_CSV, edp, FIELDS)
    write(MAIN_CSV, main_rows, FIELDS)
    if cofog:
        write(COFOG_CSV, cofog, COFOG_FIELDS)
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    if imf:
        write(IMF_CSV, imf, IMF_FIELDS)
        imf_meta = {"institution": "International Monetary Fund (IMF)", "dataset": "World Economic Outlook (WEO)",
                    "indicators": list(IMF_INDICATORS), "query_url": IMF_URL, "page": IMF_PAGE,
                    "retrieved": now.strftime("%Y-%m-%d"), **imf_info}
    else:
        imf_meta = old_meta.get("imf", {})

    def m(k: str) -> dict:
        d = docs[k]
        return {"dataset": {"debt_q": DEBT_Q, "edp": EDP, "main": MAIN, "cofog": COFOG}[k][0],
                "dataset_label": d.get("label", ""), "eurostat_updated": d.get("updated", ""),
                "query_url": urls[k]}

    meta = {"institution": "Eurostat", "euro_area_code": EA, "retrieved": now.strftime("%Y-%m-%d"),
            "debt_quarterly": m("debt_q"), "deficit_debt_yearly": m("edp"), "revenue_spending": m("main"),
            "spending_by_function": m("cofog"), "imf": imf_meta,
            # The site's release dating reads the newest of the Eurostat updates.
            "eurostat_updated": max(docs[k].get("updated", "") for k in docs)}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bq = series(debt_q, "BG", "GD")[-1]
    bd = series(edp, "BG", "B9")[-1]
    print(f"BG debt {bq['period']}: {bq['value']}% of GDP. BG balance {bd['period']}: {bd['value']}% of GDP. "
          f"COFOG years: {sorted({r['period'] for r in cofog})}. IMF rows: {len(imf)}.")
    if imf_error:
        print("::warning::IMF WEO could not be read; kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
