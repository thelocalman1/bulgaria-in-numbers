"""Freeze the data for the labor costs article (December 24, 2026).

Writes data/analysis/labor-costs-2026/:
- labor-costs.csv: copy of data/labor-costs/labor-costs.csv (Eurostat lc_lci_r2_q, lc_lci_lev);
- inflation.csv: Bulgaria's and the EU's HICP annual rate, from data/inflation/hicp_annual_rate.csv;
- extra.csv: four small Eurostat queries: the share of labor costs that is not wages, hourly
  costs by economic activity, output per hour and unit labor costs, consumer price levels.
Run once; it does nothing when meta.json exists. With a folder as argument, saved copies of the
four API answers (share.json, sectors.json, productivity.json, prices.json) are read from it instead.
The Bulgarian and EU totals in sectors.json must match labor-costs.csv, or nothing is written.
"""
from __future__ import annotations

import csv
import itertools
import json
import shutil
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat import EU_MEMBERS  # noqa: E402

OUT = ROOT / "data" / "analysis" / "labor-costs-2026"
QUARTER, YEAR = "2026-Q3", "2025"
API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
PAIR = "&geo=BG&geo=EU27_2020"
ALL = "".join(f"&geo={g}" for g in [*EU_MEMBERS, "EU27_2020"])
# name -> (dataset, label, query, dimension that tells the rows apart)
QUERIES = {
    "share": ("lc_lci_lev", "Labour cost levels by NACE Rev. 2 activity",
              f"unit=EUR&nace_r2=B-S_X_O&lcstruct=D2-D4_MD5_RAT&time={YEAR}{ALL}", "lcstruct"),
    "sectors": ("lc_lci_lev", "Labour cost levels by NACE Rev. 2 activity",
                f"unit=EUR&lcstruct=D1_D4_MD5&time={YEAR}{PAIR}", "nace_r2"),
    "productivity": ("nama_10_lp_ulc", "Labour productivity and unit labour costs - annual data",
                     "unit=I20&na_item=RLPR_HW&na_item=NULC_HW"
                     + "".join(f"&time={y}" for y in range(2020, int(YEAR) + 1)) + PAIR, "na_item"),
    "prices": ("prc_ppp_ind_1", "Purchasing power parities, price level indices, by analytical categories",
               f"indic_ppp=PLI_EU27_2020&ppp_cat18=A01&time={YEAR}{PAIR}", "ppp_cat18"),
}


def cells(js: dict, name: str, along: str) -> list[dict]:
    """One row per stored value of a JSON-stat answer."""
    keys = [sorted(js["dimension"][d]["category"]["index"], key=js["dimension"][d]["category"]["index"].get)
            for d in js["id"]]
    rows = []
    for i, combo in enumerate(itertools.product(*keys)):
        c = dict(zip(js["id"], combo))
        if js["value"].get(str(i)) is not None:
            rows.append({"query": name, "item": c[along], "geo": c["geo"], "period": c["time"],
                         "value": js["value"][str(i)], "status": js.get("status", {}).get(str(i), "")})
    return rows


def main() -> None:
    if (OUT / "meta.json").exists():
        print("labor-costs-2026: already frozen.")
        return
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    rows, info = [], {}
    for name, (ds, label, query, along) in QUERIES.items():
        url = f"{API}{ds}?{query}&lang=EN"
        if folder:
            js = json.loads((folder / f"{name}.json").read_text())
        else:
            with urllib.request.urlopen(url, timeout=120) as r:
                js = json.load(r)
        got = cells(js, name, along)
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": label, "eurostat_updated": js["updated"], "query_url": url}

    src = ROOT / "data" / "labor-costs"
    with (src / "labor-costs.csv").open(newline="", encoding="utf-8") as f:
        stored = {(r["series"], r["geo"], r["period"]): r["value"] for r in csv.DictReader(f)}
    for g in ("BG", "EU27_2020"):
        new = next(r["value"] for r in rows if (r["query"], r["item"], r["geo"]) == ("sectors", "B-S_X_O", g))
        if abs(new - float(stored[("hourly_cost", g, YEAR)])) > 0.001:
            raise SystemExit(f"{g}: the hourly cost differs from data/labor-costs.")

    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy(src / "labor-costs.csv", OUT / "labor-costs.csv")
    with (ROOT / "data" / "inflation" / "hicp_annual_rate.csv").open(newline="", encoding="utf-8") as f:
        hicp = [r for r in csv.DictReader(f) if r["geo"] in ("BG", "EU27_2020") and r["period"] >= "2025-01"]
    for file, data in (("inflation.csv", hicp), ("extra.csv", rows)):
        with (OUT / file).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    meta = {"quarter": QUARTER, "year": YEAR, "retrieved": "2026-12-23",
            "labor_costs": json.loads((src / "meta.json").read_text()),
            "inflation": json.loads((ROOT / "data" / "inflation" / "meta.json").read_text()), "extra": info}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print("labor-costs-2026: frozen.")


if __name__ == "__main__":
    main()
