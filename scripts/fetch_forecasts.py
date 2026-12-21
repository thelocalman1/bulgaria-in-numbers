"""Fetch official economic forecasts for Bulgaria, validate, store.

Sources (each read in full on every run; a source that cannot be read keeps its last stored
copy and the run prints a warning):
1. European Commission, AMECO database (ameco0.zip, all series as semicolon text files). AMECO
   is updated with each EC economic forecast (spring and autumn), and its last years are the
   Commission's forecast. Bulgaria (BGR) and the EU (EU27):
   OVGD (GDP at 2020 reference levels; growth is our calculation from the levels), ZCPIH
   (HICP index; inflation is our calculation from the index), ZUTN (unemployment rate),
   UBLGE .319 (general government balance, % of GDP), UDGG .319 (gross debt, % of GDP),
   UBCA .310 (current account, % of GDP, Bulgaria only).
   The forecast starts in the year the file was published (the autumn forecast of 2026 covers
   2026 to 2028); the spring forecast comes out in May, after Eurostat has published the year
   before, so the same rule holds.
2. IMF World Economic Outlook through the IMF SDMX API: NGDP_RPCH (real GDP growth), PCPIPCH
   (average consumer price inflation), LUR (unemployment rate), GGXCNL_NGDP and GGXWDG_NGDP
   (government balance and gross debt, % of GDP), BCA_NGDPD (current account, % of GDP).
   Years after LATEST_ACTUAL_ANNUAL_DATA are IMF projections.
3. World Bank Global Economic Prospects (API source 27): NYGDPMKTPKDZ (real GDP growth);
   observations with status "F" are forecasts.

Exit codes: 0 = data OK, 1 = every source failed, 2 = validation failed.
On a non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

DATA_DIR = ROOT / "data" / "forecasts"
CSV_PATH = DATA_DIR / "forecasts.csv"
META_PATH = DATA_DIR / "meta.json"
FIELDS = ["source", "geo", "indicator", "period", "value", "projection"]
SINCE = 2015

AMECO_URL = "https://ec.europa.eu/economy_finance/db_indicators/ameco/documents/ameco0.zip"
AMECO_PAGE = ("https://economy-finance.ec.europa.eu/economic-research-and-databases/"
              "economic-databases/ameco-database_en")
# indicator -> (AMECO variable code without the country, how to turn it into the figure)
AMECO_CODES = {
    "gdp_growth": ("1.1.0.0.OVGD", "growth"),
    "inflation": ("1.0.0.0.ZCPIH", "growth"),
    "unemployment": ("1.0.0.0.ZUTN", "level"),
    "balance": ("1.0.319.0.UBLGE", "level"),
    "debt": ("1.0.319.0.UDGG", "level"),
    "current_account": ("1.0.310.0.UBCA", "level"),
}
AMECO_GEOS = {"BGR": "BG", "EU27": "EU"}

IMF_INDICATORS = {"NGDP_RPCH": "gdp_growth", "PCPIPCH": "inflation", "LUR": "unemployment",
                  "GGXCNL_NGDP": "balance", "GGXWDG_NGDP": "debt", "BCA_NGDPD": "current_account"}
IMF_URL = ("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR."
           + "+".join(IMF_INDICATORS) + ".A")
IMF_PAGE = "https://data.imf.org/en/datasets/IMF.RES:WEO"

WB_URL = "https://api.worldbank.org/v2/country/BGR/indicator/NYGDPMKTPKDZ?source=27&format=json&per_page=100"
WB_PAGE = "https://www.worldbank.org/en/publication/global-economic-prospects"

RANGES = {"gdp_growth": (-15.0, 15.0), "inflation": (-5.0, 40.0), "unemployment": (1.0, 25.0),
          "balance": (-20.0, 10.0), "debt": (5.0, 200.0), "current_account": (-30.0, 20.0)}
MAX_VINTAGE_DAYS = 400   # every source must have published a forecast within this many days


class ValidationError(Exception):
    pass


def download(url: str, accept: str = "", tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            h = {"User-Agent": "bulgaria-in-numbers/1.0"}
            if accept:
                h["Accept"] = accept
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=180) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", 500)
            if i == tries - 1 or (400 <= code < 500 and code != 429):
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def _num(s: str) -> float | None:
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_ameco(blob: bytes) -> tuple[list[dict], dict]:
    z = zipfile.ZipFile(io.BytesIO(blob))
    wanted = {f"{c}.{code}": (geo, ind, how) for c, geo in AMECO_GEOS.items()
              for ind, (code, how) in AMECO_CODES.items()}
    found, stamp = {}, None
    for info in z.infolist():
        d = date(*info.date_time[:3])
        stamp = d if stamp is None or d < stamp else stamp
        lines = z.read(info).decode("utf-8", errors="replace").splitlines()
        if not lines:
            continue
        years = [h.strip() for h in lines[0].split(";")[5:]]
        for line in lines[1:]:
            parts = line.split(";")
            if parts[0] in wanted and parts[0] not in found:
                vals = {y: _num(v) for y, v in zip(years, parts[5:]) if y.isdigit()}
                found[parts[0]] = (vals, parts[3].strip(), parts[4].strip())
    if stamp is None:
        raise ValidationError("AMECO zip is empty.")
    first_forecast = stamp.year
    rows, titles = [], {}
    for key, (geo, ind, how) in wanted.items():
        if key not in found:
            continue
        vals, title, unit = found[key]
        titles[key] = f"{title} {unit}".strip()
        for y in sorted(v for v in vals if vals[v] is not None):
            if int(y) < SINCE:
                continue
            if how == "growth":
                prev = vals.get(str(int(y) - 1))
                if not prev:
                    continue
                v = (vals[y] / prev - 1) * 100
            else:
                v = vals[y]
            rows.append({"source": "ec", "geo": geo, "indicator": ind, "period": y, "value": round(v, 1),
                         "projection": "1" if int(y) >= first_forecast else ""})
    return rows, {"files_dated": stamp.isoformat(), "first_forecast_year": str(first_forecast),
                  "series": titles}


def parse_imf(text: str) -> tuple[list[dict], dict]:
    rows, info = [], {"latest_actual": {}}
    for r in csv.DictReader(io.StringIO(text)):
        ind = IMF_INDICATORS.get(r.get("INDICATOR", ""))
        v = _num(r.get("OBS_VALUE") or "")
        if not ind or v is None or int(r["TIME_PERIOD"]) < SINCE:
            continue
        last = r.get("LATEST_ACTUAL_ANNUAL_DATA", "")
        rows.append({"source": "imf", "geo": "BG", "indicator": ind, "period": r["TIME_PERIOD"],
                     "value": round(v, 1), "projection": "1" if last and r["TIME_PERIOD"] > last else ""})
        info["latest_actual"][ind] = last
        info["publication_date"] = (r.get("PUBLICATION_DATE") or "")[:10]
    return rows, info


def parse_wb(blob: bytes) -> tuple[list[dict], dict]:
    doc = json.loads(blob)
    if not isinstance(doc, list) or len(doc) < 2 or not doc[1]:
        raise ValidationError(f"World Bank answered without data: {str(doc)[:200]}")
    rows = [{"source": "wb", "geo": "BG", "indicator": "gdp_growth", "period": o["date"],
             "value": round(float(o["value"]), 1), "projection": "1" if o.get("obs_status") == "F" else ""}
            for o in doc[1] if o.get("value") is not None and int(o["date"]) >= SINCE]
    return rows, {"last_updated": doc[0].get("lastupdated", ""), "indicator_name": doc[1][0]["indicator"]["value"]}


def vintage(src: str, info: dict) -> str:
    return {"ec": info.get("files_dated", ""), "imf": info.get("publication_date", ""),
            "wb": info.get("last_updated", "")}[src]


def validate(rows: list[dict], infos: dict, today: date) -> None:
    for src in ("ec", "imf", "wb"):
        sub = [r for r in rows if r["source"] == src]
        if not sub:
            raise ValidationError(f"No rows from {src}.")
        if not [r for r in sub if r["geo"] == "BG" and r["indicator"] == "gdp_growth" and r["projection"]]:
            raise ValidationError(f"No GDP growth forecast for Bulgaria from {src}.")
        v = vintage(src, infos.get(src, {}))
        if not v or (today - date.fromisoformat(v[:10])).days > MAX_VINTAGE_DAYS:
            raise ValidationError(f"{src} forecast is dated {v or 'unknown'}.")
    for ind in ("inflation", "unemployment", "debt", "balance"):
        for src in ("ec", "imf"):
            if not [r for r in rows if r["source"] == src and r["geo"] == "BG" and r["indicator"] == ind]:
                raise ValidationError(f"No {ind} from {src}.")
    for r in rows:
        lo, hi = RANGES[r["indicator"]]
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"Value outside {lo}..{hi}: {r}.")


def load_old() -> tuple[list[dict], dict]:
    rows = []
    if CSV_PATH.exists():
        with CSV_PATH.open(newline="") as f:
            rows = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
    meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    return rows, meta


def main() -> int:
    now = datetime.now(timezone.utc)
    old_rows, old_meta = load_old()
    rows, infos, failed = [], {}, []
    readers = [("ec", lambda: parse_ameco(download(AMECO_URL)), AMECO_URL),
               ("imf", lambda: parse_imf(download(IMF_URL, "application/vnd.sdmx.data+csv").decode("utf-8")), IMF_URL),
               ("wb", lambda: parse_wb(download(WB_URL)), WB_URL)]
    for src, read, url in readers:
        try:
            got, info = read()
            rows += got
            infos[src] = {**info, "retrieved": now.strftime("%Y-%m-%d")}
        except Exception as e:  # noqa: BLE001
            print(f"{src.upper()} FAILED: {e}\nURL: {url}", file=sys.stderr)
            failed.append(src)
            rows += [r for r in old_rows if r["source"] == src]
            if src in old_meta.get("sources", {}):
                infos[src] = old_meta["sources"][src]
    if len(failed) == len(readers):
        return 1
    try:
        validate(rows, infos, now.date())
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    rows.sort(key=lambda r: (r["source"], r["geo"], r["indicator"], r["period"]))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({**r, "value": f"{r['value']:g}"})
    pages = {"ec": (AMECO_URL, AMECO_PAGE), "imf": (IMF_URL, IMF_PAGE), "wb": (WB_URL, WB_PAGE)}
    for src, (q, p) in pages.items():
        infos[src] = {**infos.get(src, {}), "query_url": q, "page": p}
    meta = {"sources": infos, "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for src in failed:
        print(f"::warning::{src} forecasts could not be read; kept the last stored copy.")
    for src in ("ec", "imf", "wb"):
        nxt = [r for r in rows if r["source"] == src and r["geo"] == "BG" and r["indicator"] == "gdp_growth"
               and r["period"] == str(now.year + 1)]
        print(f"{src} GDP growth forecast {now.year + 1}: {nxt[0]['value'] if nxt else 'n/a'} "
              f"(published {vintage(src, infos[src])})")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
