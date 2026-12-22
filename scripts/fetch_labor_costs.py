"""Fetch labor costs from Eurostat, check them and store them.

Series, whole economy except farming (NACE B to S), all EU countries and the EU unless noted:
- lci_total, lci_wages, lci_other: lc_lci_r2_q, labor cost index in nominal terms, % change on the
  same quarter a year earlier, calendar adjusted: total (D1_D4_MD5), wages and salaries (D11) and
  other costs (D12_D4_MD5, Bulgaria and the EU only).
- lci_{industry,construction,services,public}: the total by part of the economy, Bulgaria only.
- hourly_cost: lc_lci_lev, labor cost per hour worked in euros, yearly, NACE B to S without public
  administration (B-S_X_O), the coverage Eurostat uses in its yearly release.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "labor-costs"
CSV_PATH = DATA_DIR / "labor-costs.csv"
META_PATH = DATA_DIR / "meta.json"

CHANGE_RANGE = (-40.0, 100.0)  # % change on a year earlier, any country (early 2000s inflation included)
MAX_REVISION = 5.0             # percentage points, change to a stored Bulgarian rate
MAX_AGE = 0.75                 # years the newest Bulgarian quarter may lag
SECTORS = {"industry": ("B-E", "Industry except construction"), "construction": ("F", "Construction"),
           "services": ("G-N", "Business services, trade and transport"),
           "public": ("O-S", "Public administration, education, health and other services")}


def _lci(key: str, part: str, nace: str, label: str, geos=None) -> Series:
    kw = {"geos": geos} if geos else {}
    return Series(key, "lc_lci_r2_q",
                  [("unit", "PCH_SM"), ("s_adj", "CA"), ("nace_r2", nace), ("lcstruct", part)],
                  label + ", percentage change on the same quarter of the previous year, calendar adjusted",
                  CHANGE_RANGE, since="2001", max_age=MAX_AGE, max_revision=MAX_REVISION, **kw)


SERIES = [
    _lci("lci_total", "D1_D4_MD5", "B-S", "Labor cost index, total labor costs, industry, construction and services (B-S)"),
    _lci("lci_wages", "D11", "B-S", "Labor cost index, wages and salaries, B-S"),
    _lci("lci_other", "D12_D4_MD5", "B-S", "Labor cost index, labor costs other than wages and salaries, B-S",
         ["BG", "EU27_2020"]),
    *[_lci(f"lci_{k}", "D1_D4_MD5", nace, f"Labor cost index, total labor costs, {name} ({nace})", ["BG"])
      for k, (nace, name) in SECTORS.items()],
    Series("hourly_cost", "lc_lci_lev", [("unit", "EUR"), ("nace_r2", "B-S_X_O"), ("lcstruct", "D1_D4_MD5")],
           "Labor cost per hour worked in euros, industry, construction and services except public "
           "administration (B-S_X_O)", (1.0, 100.0), since="2008", max_age=2, max_revision=2.0),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
