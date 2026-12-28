"""Freeze the data for the article on Bulgaria's 20 years in the EU (January 1, 2027).

Writes data/analysis/eu-20-years/eu20.csv (series, geo, period, value, status) and meta.json, all
from Eurostat. Run once; it does nothing when meta.json exists.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

OUT = ROOT / "data" / "analysis" / "eu-20-years"
FIELDS = ["series", "geo", "period", "value", "status"]
ALL = es.EU_MEMBERS + ["EU27_2020"]
THREE = ["BG", "RO", "EU27_2020"]
# series -> (dataset, query, first period, countries, what it is)
QUERIES = {
    "gdp_pps": ("prc_ppp_ind_1", [("indic_ppp", "VI_PPS_EU27_2020_HAB"), ("ppp_cat18", "GDP")], "2000", ALL,
                "GDP per person adjusted for prices, EU = 100"),
    "consumption_pps": ("prc_ppp_ind_1", [("indic_ppp", "VI_PPS_EU27_2020_HAB"), ("ppp_cat18", "A01")], "2006", ALL,
                        "Consumption per person adjusted for prices, EU = 100"),
    "price_level": ("prc_ppp_ind_1", [("indic_ppp", "PLI_EU27_2020"), ("ppp_cat18", "A01")], "2006", ALL,
                    "Price level of household consumption, EU = 100"),
    "gdp_real": ("nama_10_gdp", [("na_item", "B1GQ"), ("unit", "CLV20_MEUR")], "2006", THREE,
                 "GDP in 2020 prices, million euros"),
    "exports": ("nama_10_gdp", [("na_item", "P6"), ("unit", "PC_GDP")], "2006", THREE,
                "Exports of goods and services, percent of GDP"),
    "life": ("demo_mlexpec", [("unit", "YR"), ("age", "Y_LT1"), ("sex", "T")], "2006", ALL,
             "Life expectancy at birth, years"),
    "population": ("demo_gind", [("indic_de", "JAN")], "2007", ALL, "Population on January 1"),
    "natural": ("demo_gind", [("indic_de", "NATGROW")], "2007", ["BG"], "Births minus deaths"),
}


def main() -> None:
    if (OUT / "meta.json").exists():
        print("eu-20-years: already frozen.")
        return
    rows, info = [], {}
    for name, (ds, params, since, geos, what) in QUERIES.items():
        url = es.url(ds, params + [("sinceTimePeriod", since)] + [("geo", g) for g in geos] + [("lang", "EN")])
        doc = es.download(url)
        got = [{"series": name, "geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
               for r in es.rows(doc)]
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": doc["label"], "what": what, "eurostat_updated": doc["updated"],
                      "query_url": url}
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "eu20.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "meta.json").write_text(json.dumps({"retrieved": date.today().isoformat(), "series": info},
                                              ensure_ascii=False, indent=1) + "\n")
    print(f"eu-20-years: frozen, {len(rows)} values.")


if __name__ == "__main__":
    main()
