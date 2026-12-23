"""Freeze the data for the renewable electricity article (December 25, 2026).

Writes data/analysis/renewables-q3-2026/:
- power-mix.csv: copy of data/power-mix/power-mix.csv (Eurostat nrg_cb_pem);
- extra.csv: four small Eurostat queries: coal power in Bulgaria and nuclear power in Romania,
  wind power in every EU country in the quarter, Bulgaria's electricity imports and exports
  (nrg_cb_em), and its solar and wind capacity at the end of each year (nrg_inf_epcrw).
Run once; it does nothing when meta.json exists.
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

OUT = ROOT / "data" / "analysis" / "renewables-q3-2026"
SRC = ROOT / "data" / "power-mix"
QUARTER = "2026-Q3"
MONTHS = [f"{y}-{m:02d}" for y in (2022, 2025, 2026) for m in (7, 8, 9)]
FIELDS = ["query", "item", "geo", "period", "value", "status"]
T = [("time", m) for m in MONTHS]
# name -> (dataset, query, dimension that tells the rows apart)
QUERIES = {
    "generation": ("nrg_cb_pem", [("unit", "GWH"), ("siec", "C0000"), ("siec", "N9000"), ("geo", "BG"), ("geo", "RO")] + T, "siec"),
    "wind": ("nrg_cb_pem", [("unit", "GWH"), ("siec", "RA300")] + T[-3:] + [("geo", g) for g in es.EU_MEMBERS], "siec"),
    "trade": ("nrg_cb_em", [("unit", "GWH"), ("siec", "E7000"), ("nrg_bal", "IMP"), ("nrg_bal", "EXP"), ("geo", "BG")] + T, "nrg_bal"),
    "capacity": ("nrg_inf_epcrw", [("unit", "MW"), ("plant_tec", "CAP_NET_ELC"), ("siec", "RA300"), ("siec", "RA400"),
                                   ("geo", "BG"), ("sinceTimePeriod", "2010")], "siec"),
}


def main() -> None:
    if (OUT / "meta.json").exists():
        print("renewables-q3-2026: already frozen.")
        return
    rows, info = [], {}
    for name, (ds, params, along) in QUERIES.items():
        url = es.url(ds, params + [("lang", "EN")])
        doc = es.download(url)
        got = [{"query": name, "item": r[along], "geo": r["geo"], "period": r["period"], "value": r["value"],
                "status": r["status"]} for r in es.rows(doc)]
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": doc["label"], "eurostat_updated": doc["updated"], "query_url": url}
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC / "power-mix.csv", OUT / "power-mix.csv")
    with (OUT / "extra.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    meta = {"quarter": QUARTER, "retrieved": date.today().isoformat(),
            "power_mix": json.loads((SRC / "meta.json").read_text()), "extra": info}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print("renewables-q3-2026: frozen.")


if __name__ == "__main__":
    main()
