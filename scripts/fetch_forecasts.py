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

4. Bulgarian National Bank, "Macroeconomic Forecast" (PDF, four editions a year, Bulgarian file
   because the English one comes weeks later): the table of main indicators, for real GDP
   growth, HICP inflation (average and end of year), unemployment and the current account
   (% of GDP). The first year in the table is the last actual one.

Exit codes: 0 = data OK, 1 = every source failed, 2 = validation failed.
On a non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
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
# The other EU countries, for inflation only (the ranking on the page).
AMECO_MEMBERS = {"AUT": "AT", "BEL": "BE", "CYP": "CY", "CZE": "CZ", "DEU": "DE", "DNK": "DK", "EST": "EE", "GRC": "EL",
                 "ESP": "ES", "FIN": "FI", "FRA": "FR", "HRV": "HR", "HUN": "HU", "IRL": "IE", "ITA": "IT", "LTU": "LT",
                 "LUX": "LU", "LVA": "LV", "MLT": "MT", "NLD": "NL", "POL": "PL", "PRT": "PT", "ROM": "RO", "SWE": "SE",
                 "SVN": "SI", "SVK": "SK"}

IMF_INDICATORS = {"NGDP_RPCH": "gdp_growth", "PCPIPCH": "inflation", "LUR": "unemployment",
                  "GGXCNL_NGDP": "balance", "GGXWDG_NGDP": "debt", "BCA_NGDPD": "current_account"}
IMF_URL = ("https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/BGR."
           + "+".join(IMF_INDICATORS) + ".A")
IMF_PAGE = "https://data.imf.org/en/datasets/IMF.RES:WEO"

WB_URL = "https://api.worldbank.org/v2/country/BGR/indicator/NYGDPMKTPKDZ?source=27&format=json&per_page=100"
WB_PAGE = "https://www.worldbank.org/en/publication/global-economic-prospects"

# The "e" of "forecast" in BNB's file names is a Cyrillic letter (%D0%B5).
BNB_URL = ("https://www.bnb.bg/bnbweb/groups/public/documents/bnb_publication/"
           "pub_mac_for%D0%B5cast_{year}_{no:02d}_bg.pdf")
BNB_PAGE = ("https://www.bnb.bg/AboutUs/ResearchAndPublications/PubPeriodical/"
            "PubP_MacroeconomicForecast/index.htm?toLang=_EN")
BNB_ROWS = {"gdp_growth": r"БВП по постоянни цени", "inflation": r"ХИПЦ \(?средно за периода",
            "inflation_end": r"ХИПЦ \(?в края на периода", "unemployment": r"Равнище на безработица",
            "current_account": r"Текуща сметка на платежния баланс"}
BNB_MONTHS = ["януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември",
              "октомври", "ноември", "декември"]

RANGES = {"gdp_growth": (-15.0, 15.0), "inflation": (-5.0, 40.0), "inflation_end": (-5.0, 40.0), "unemployment": (1.0, 25.0),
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
    wanted.update({f"{c}.{AMECO_CODES['inflation'][0]}": (geo, "inflation", "growth") for c, geo in AMECO_MEMBERS.items()})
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
        if geo in AMECO_GEOS.values():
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


def pdf_text(blob: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(blob)
        f.flush()
        return subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", f.name, "-"], capture_output=True,
                              check=True).stdout.decode("utf-8")


def parse_bnb(text: str) -> tuple[list[dict], dict]:
    m = re.search(r"\b(" + "|".join(BNB_MONTHS) + r")\s+(20\d\d)\b", text, re.I)
    if not m:
        raise ValidationError("BNB: no edition date on the title page.")
    edition = f"{m[2]}-{BNB_MONTHS.index(m[1].lower()) + 1:02d}"
    as_of = re.search(r"изготвена\s+към\s+(\d{1,2})\s+(" + "|".join(BNB_MONTHS) + r")\s+(20\d\d)", text, re.I)
    pages = [p for p in text.split("\f") if all(re.search(rx, p) for rx in BNB_ROWS.values())
             and len(re.findall(r"\d\.\d", p)) > 60]
    if len(pages) != 1:
        raise ValidationError(f"BNB: {len(pages)} pages look like the table of main indicators.")
    lines = [ln for ln in pages[0].splitlines() if ln.strip()]
    years = next((y for y in (re.findall(r"(20\d\d) г\.", ln) for ln in lines) if len(y) >= 3), None)
    if not years or [int(y) for y in years] != list(range(int(years[0]), int(years[0]) + len(years))):
        raise ValidationError(f"BNB: unexpected years in the table: {years}.")
    rows = []
    for ind, rx in BNB_ROWS.items():
        at = [i for i, ln in enumerate(lines) if re.search(rx, ln)]
        if len(at) != 1:
            raise ValidationError(f"BNB: {len(at)} rows for {ind}.")
        # A raised footnote mark can push the figures to the line below the name.
        for ln in lines[at[0]: at[0] + 2]:
            vals = re.findall(r"[-−–]?\d+\.\d", ln)
            if vals:
                break
        if len(vals) != len(years):
            raise ValidationError(f"BNB: {len(vals)} figures for {ind}, {len(years)} years.")
        rows += [{"source": "bnb", "geo": "BG", "indicator": ind, "period": y,
                  "value": float(re.sub("[−–]", "-", v)), "projection": "1" if i else ""}
                 for i, (y, v) in enumerate(zip(years, vals))]
    if years[1] != edition[:4]:
        raise ValidationError(f"BNB: edition of {edition}, but the first forecast year is {years[1]}.")
    info = {"edition": edition}
    if as_of:
        info["prepared"] = f"{as_of[3]}-{BNB_MONTHS.index(as_of[2].lower()) + 1:02d}-{int(as_of[1]):02d}"
    return rows, info


def newest_bnb(today: date) -> tuple[bytes, dict]:
    """The newest edition: they are numbered 01 to 04 within a year."""
    for year in (today.year, today.year - 1):
        for no in (4, 3, 2, 1):
            url = BNB_URL.format(year=year, no=no)
            for i in range(3):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        stamp = parsedate_to_datetime(r.headers["Last-Modified"]).date().isoformat()
                        return r.read(), {"file_date": stamp, "query_url": url}
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        break
                    if i == 2:
                        raise
                    time.sleep(10)
    raise ValidationError("BNB: no edition found for this year or last year.")


def read_bnb(today: date) -> tuple[list[dict], dict]:
    blob, where = newest_bnb(today)
    rows, info = parse_bnb(pdf_text(blob))
    return rows, {**info, **where}


def vintage(src: str, info: dict) -> str:
    return {"bnb": info.get("file_date", ""), "ec": info.get("files_dated", ""), "imf": info.get("publication_date", ""),
            "wb": info.get("last_updated", "")}[src]


def validate(rows: list[dict], infos: dict, today: date) -> None:
    # The BNB forecast was added later; a run that has never read it goes on without it.
    have_bnb = any(r["source"] == "bnb" for r in rows)
    for src in ("ec", "imf", "wb") + (("bnb",) if have_bnb else ()):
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
               ("bnb", lambda: read_bnb(now.date()), BNB_PAGE),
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
    if "bnb" in infos:
        infos["bnb"]["page"] = BNB_PAGE
    meta = {"sources": infos, "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for src in failed:
        print(f"::warning::{src} forecasts could not be read; kept the last stored copy.")
    for src in infos:
        nxt = [r for r in rows if r["source"] == src and r["geo"] == "BG" and r["indicator"] == "gdp_growth"
               and r["period"] == str(now.year + 1)]
        print(f"{src} GDP growth forecast {now.year + 1}: {nxt[0]['value'] if nxt else 'n/a'} "
              f"(published {vintage(src, infos[src])})")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
