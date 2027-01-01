"""Freeze the data for the article on satisfaction with life (January 4, 2027).

Writes data/analysis/life-satisfaction-2025/life.csv (series, geo, period, value, status) and
meta.json, all from Eurostat. Run once; it does nothing when meta.json exists.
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

OUT = ROOT / "data" / "analysis" / "life-satisfaction-2025"
FIELDS = ["series", "geo", "period", "value", "status"]
ALL = es.EU_MEMBERS + ["EU27_2020"]
TWO = ["BG", "EU27_2020"]
PEOPLE = [("isced11", "TOTAL"), ("sex", "T")]
ADULTS = PEOPLE + [("age", "Y_GE16")]


def home(income: str = "TOTAL", place: str = "TOTAL") -> list:
    return [("quant_inc", income), ("deg_urb", place), ("hhcomp", "TOTAL")]


# series -> (dataset, query, countries, what it is)
QUERIES = {
    "life": ("ilc_pw01", ADULTS, ALL, "Satisfaction with life, people aged 16 and over, average from 0 to 10"),
    "low": ("ilc_pw05", ADULTS + [("lev_satis", "LOW")], TWO, "People with low satisfaction with life, %"),
    "high": ("ilc_pw05", ADULTS + [("lev_satis", "HIGH")], TWO, "People with high satisfaction with life, %"),
    **{f"age_{a}": ("ilc_pw01", PEOPLE + [("age", a)], TWO, f"Satisfaction with life, age group {a}")
       for a in ("Y16-29", "Y25-34", "Y35-49", "Y50-64", "Y65-74", "Y_GE65", "Y_GE75")},
    **{f"income_{q}": ("ilc_pw02", home(income=q), TWO, f"Satisfaction with life, income group {q}")
       for q in ("QU1", "QU2", "QU3", "QU4", "QU5")},
    **{f"place_{d}": ("ilc_pw02", home(place=d), TWO, f"Satisfaction with life, type of area {d}")
       for d in ("DEG1", "DEG2", "DEG3")},
}


def main() -> None:
    if (OUT / "meta.json").exists():
        print("life-satisfaction-2025: already frozen.")
        return
    rows, info = [], {}
    for name, (ds, params, geos, what) in QUERIES.items():
        url = es.url(ds, params + [("sinceTimePeriod", "2013")] + [("geo", g) for g in geos] + [("lang", "EN")])
        doc = es.download(url)
        got = [{"series": name, "geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
               for r in es.rows(doc)]
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": doc["label"], "what": what, "eurostat_updated": doc["updated"],
                      "query_url": url}
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "life.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "meta.json").write_text(json.dumps({"retrieved": date.today().isoformat(), "series": info},
                                              ensure_ascii=False, indent=1) + "\n")
    print(f"life-satisfaction-2025: frozen, {len(rows)} values.")


if __name__ == "__main__":
    main()
