"""Fetch electricity prices for Bulgaria and the EU, validate, store.

Sources:
1. Eurostat nrg_pc_204 (Electricity prices for household consumers, half-yearly), siec E7000,
   nrg_cons KWH2500-4999 (band DC, 2,500 to 4,999 kWh a year, Eurostat's usual comparison band),
   unit KWH, tax I_TAX (all taxes and levies included), currency EUR. All EU countries and EU27_2020.
2. Eurostat nrg_pc_205 (Electricity prices for non-household consumers, half-yearly),
   nrg_cons MWH500-1999 (band IC), tax X_VAT (excluding VAT and other recoverable taxes),
   currency EUR. Same countries.
3. Ember, European wholesale electricity price data, monthly CSV (CC BY 4.0), day-ahead prices
   from ENTSO-E averaged by Ember. Used for the history of Bulgaria's wholesale price before our
   own IBEX files start, and to compare with neighbors. Ember is an energy think tank, not an
   official statistics body, and the page says so. If Ember fails, the last stored copy stays.

Our own IBEX figures come from files dropped into inbox/ibex/ (read_ibex_inbox.py).

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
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

DATA_DIR = ROOT / "data" / "electricity"
HOUSE_CSV = DATA_DIR / "household_prices.csv"
BUSINESS_CSV = DATA_DIR / "business_prices.csv"
EMBER_CSV = DATA_DIR / "wholesale_monthly_ember.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
HOUSE = ("nrg_pc_204", [("siec", "E7000"), ("nrg_cons", "KWH2500-4999"), ("unit", "KWH"), ("tax", "I_TAX"),
                        ("currency", "EUR"), ("sinceTimePeriod", "2015-S1")] + [("geo", g) for g in GEOS])
BUSINESS = ("nrg_pc_205", [("siec", "E7000"), ("nrg_cons", "MWH500-1999"), ("unit", "KWH"), ("tax", "X_VAT"),
                           ("currency", "EUR"), ("sinceTimePeriod", "2015-S1")] + [("geo", g) for g in GEOS])
EMBER_URL = ("https://files.ember-energy.org/public-downloads/price/outputs/"
             "european_wholesale_electricity_price_data_monthly.csv")
EMBER_PAGE = "https://ember-energy.org/data/european-wholesale-electricity-price-data"
# ISO3 codes in Ember's file -> Eurostat's two-letter codes, for Bulgaria and its neighbors.
EMBER_COUNTRIES = {"BGR": "BG", "ROU": "RO", "GRC": "EL", "HUN": "HU", "DEU": "DE", "HRV": "HR",
                   "SRB": "RS", "MKD": "MK", "ITA": "IT", "AUT": "AT", "SVN": "SI", "SVK": "SK"}
FIELDS = ["geo", "period", "value", "status"]
EMBER_FIELDS = ["geo", "period", "value"]
PRICE_RANGE = (0.01, 1.5)          # EUR per kWh, Eurostat prices
WHOLESALE_RANGE = (-50.0, 1000.0)  # EUR per MWh, monthly average
MAX_STALENESS_DAYS = 600           # half-years come out about four months after they end


class ValidationError(Exception):
    pass


def half_start(p: str) -> date:
    y, s = p.split("-S")
    return date(int(y), 1 if s == "1" else 7, 1)


def select(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in GEOS]
    return sorted(out, key=lambda r: (r["geo"], r["period"]))


def parse_ember(text: str) -> list[dict]:
    rd = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    cols = rd.fieldnames or []
    iso = next((c for c in cols if "iso" in c.lower()), None)
    when = next((c for c in cols if c.lower().startswith("date")), None)
    price = next((c for c in cols if "price" in c.lower()), None)
    if not (iso and when and price):
        raise ValidationError(f"Unexpected Ember columns: {cols}")
    out = []
    for r in rd:
        g = EMBER_COUNTRIES.get((r.get(iso) or "").strip())
        if not g or not r.get(price):
            continue
        out.append({"geo": g, "period": r[when].strip()[:7], "value": round(float(r[price]), 2)})
    if not any(r["geo"] == "BG" for r in out):
        raise ValidationError("No Bulgaria rows in Ember's file.")
    return sorted(out, key=lambda r: (r["geo"], r["period"]))


def validate(house: list[dict], business: list[dict], today: date) -> None:
    for name, rows in (("household", house), ("business", business)):
        bg = [r for r in rows if r["geo"] == "BG"]
        if not bg or not [r for r in rows if r["geo"] == "EU27_2020"]:
            raise ValidationError(f"No {name} price for BG or the EU.")
        for r in rows:
            if not PRICE_RANGE[0] <= r["value"] <= PRICE_RANGE[1]:
                raise ValidationError(f"{name} price outside {PRICE_RANGE}: {r}.")
        age = (today - half_start(bg[-1]["period"])).days
        if age > MAX_STALENESS_DAYS:
            raise ValidationError(f"Latest BG {name} price {bg[-1]['period']} is {age} days old.")


def download_text(url: str, tries: int = 4) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read().decode("utf-8")
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def main() -> int:
    now = datetime.now(timezone.utc)
    urls = {"house": es.url(*HOUSE), "business": es.url(*BUSINESS)}
    try:
        docs = {k: es.download(u) for k, u in urls.items()}
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    ember, ember_error = [], ""
    try:
        # The current month is still running in Ember's file; keep finished months only.
        ember = [r for r in parse_ember(download_text(EMBER_URL)) if r["period"] < now.strftime("%Y-%m")]
        for r in ember:
            if not WHOLESALE_RANGE[0] <= r["value"] <= WHOLESALE_RANGE[1]:
                raise ValidationError(f"Ember price outside {WHOLESALE_RANGE}: {r}.")
    except Exception as e:  # noqa: BLE001
        ember, ember_error = [], str(e)
        print(f"EMBER FAILED: {e}\nURL: {EMBER_URL}", file=sys.stderr)
    try:
        house, business = select(es.rows(docs["house"])), select(es.rows(docs["business"]))
        validate(house, business, now.date())
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for path, rows in ((HOUSE_CSV, house), (BUSINESS_CSV, business)):
        # Four decimals: prices per kWh (es.write_csv rounds to two, which would cut 0.1341 to 0.13).
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in rows:
                w.writerow({**r, "value": f"{r['value']:.4f}"})
    old = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    if ember:
        with EMBER_CSV.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=EMBER_FIELDS)
            w.writeheader()
            for r in ember:
                w.writerow({**r, "value": f"{r['value']:g}"})
        ember_meta = {"institution": "Ember", "dataset": "European wholesale electricity price data (monthly)",
                      "url": EMBER_URL, "page": EMBER_PAGE, "license": "CC BY 4.0",
                      "retrieved": now.strftime("%Y-%m-%d")}
    else:
        ember_meta = old.get("ember", {})

    def m(k, spec):
        d = docs[k]
        return {"dataset": spec[0], "dataset_label": d.get("label", ""), "eurostat_updated": d.get("updated", ""),
                "query_url": urls[k]}

    meta = {"institution": "Eurostat", "retrieved": now.strftime("%Y-%m-%d"),
            "household": m("house", HOUSE), "business": m("business", BUSINESS), "ember": ember_meta,
            "eurostat_updated": max(d.get("updated", "") for d in docs.values())}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bh = [r for r in house if r["geo"] == "BG"][-1]
    print(f"BG household price {bh['period']}: {bh['value']} EUR/kWh. Ember rows: {len(ember)}"
          + (f", BG {min(r['period'] for r in ember if r['geo'] == 'BG')} to "
             f"{max(r['period'] for r in ember if r['geo'] == 'BG')}" if ember else ""))
    if ember_error:
        print("::warning::Ember wholesale prices could not be read; kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
