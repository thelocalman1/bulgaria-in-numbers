"""Freeze the data for the article on overcrowded homes (January 6, 2027).

Writes data/analysis/overcrowded-homes-2025/homes.csv (series, geo, period, value, status) and
meta.json, all from Eurostat (EU-SILC). The series start in 2016, when Bulgaria's figures have a break.
Run once; it does nothing when meta.json exists.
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

OUT = ROOT / "data" / "analysis" / "overcrowded-homes-2025"
FIELDS = ["series", "geo", "period", "value", "status"]
ALL = es.EU_MEMBERS + ["EU27_2020"]
TWO = ["BG", "EU27_2020"]
PEOPLE = [("rskpovth", "TOTAL"), ("sex", "T"), ("unit", "PC")]
HOMES = [("hhcomp", "TOTAL"), ("rskpovth", "TOTAL"), ("unit", "PC")]
PC = [("unit", "PC")]
CROWDED = "People living in overcrowded homes, %"

# series -> (dataset, query, countries, what it is)
QUERIES = {
    "crowded": ("ilc_lvho05a", PEOPLE + [("age", "TOTAL")], ALL, CROWDED),
    **{f"age_{a}": ("ilc_lvho05a", PEOPLE + [("age", a)], TWO, f"{CROWDED}, age group {a}")
       for a in ("Y_LT18", "Y18-64", "Y_GE65")},
    **{f"family_{h}": ("ilc_lvho05b", PC + [("hhcomp", h)], TWO, f"{CROWDED}, household type {h}")
       for h in ("A2", "A2_DCH1", "A2_DCH2", "A2_DCH_GE3")},
    **{f"tenure_{t}": ("ilc_lvho05c", PC + [("tenure", t)], TWO, f"{CROWDED}, tenure {t}")
       for t in ("OWN_L", "OWN_NL", "RENT_MKT", "RENT_FR")},
    **{f"place_{d}": ("ilc_lvho05d", PC + [("deg_urb", d)], TWO, f"{CROWDED}, type of area {d}")
       for d in ("DEG1", "DEG2", "DEG3")},
    "owner": ("ilc_lvho02", HOMES + [("tenure", "OWN")], ALL, "People living in a home their household owns, %"),
    "mortgage": ("ilc_lvho02", HOMES + [("tenure", "OWN_L")], ALL, "People living in an owned home with a mortgage or loan, %"),
    "rent": ("ilc_lvho02", HOMES + [("tenure", "RENT_MKT")], TWO, "People living in a home rented at market price, %"),
    "parents": ("ilc_lvps08", [("age", "Y25-34"), ("sex", "T"), ("unit", "PC")], TWO, "People aged 25 to 34 who live with their parents, %"),
}


def main() -> None:
    if (OUT / "meta.json").exists():
        print("overcrowded-homes-2025: already frozen.")
        return
    rows, info = [], {}
    for name, (ds, params, geos, what) in QUERIES.items():
        url = es.url(ds, params + [("sinceTimePeriod", "2016")] + [("geo", g) for g in geos] + [("lang", "EN")])
        doc = es.download(url)
        got = [{"series": name, "geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
               for r in es.rows(doc)]
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": doc["label"], "what": what, "eurostat_updated": doc["updated"],
                      "query_url": url}
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "homes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "meta.json").write_text(json.dumps({"retrieved": date.today().isoformat(), "series": info},
                                              ensure_ascii=False, indent=1) + "\n")
    print(f"overcrowded-homes-2025: frozen, {len(rows)} values.")


if __name__ == "__main__":
    main()
