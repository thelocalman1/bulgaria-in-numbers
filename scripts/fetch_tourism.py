"""Fetch tourism figures for Bulgaria from Eurostat, check them and store them.

Series:
- nights_{TOTAL,FOR,DOM}: tour_occ_nim, nights spent at tourist accommodation (hotels,
  holiday homes, campsites: NACE I551-I553), monthly, Bulgaria, by residence of the guest.
- arrivals_{TOTAL,FOR,DOM}: tour_occ_arm, guests arriving at the same places, monthly.
- nights_year_{TOTAL,FOR,DOM}: tour_occ_ninat, nights spent per year, Bulgaria. Eurostat keeps
  some monthly figures for 2019 to 2023 confidential (flag c), but the yearly totals are complete.
- arrivals_year_TOTAL: tour_occ_arnat, guests arriving per year, Bulgaria.
- nights_per_1000: tour_occ_ninat, nights spent per 1,000 inhabitants (P_THAB), yearly,
  all EU countries and the EU.

Bulgaria's National Statistical Institute collects the monthly survey and sends it to
Eurostat about two months after the month ends.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "tourism"
CSV_PATH = DATA_DIR / "tourism.csv"
META_PATH = DATA_DIR / "meta.json"

MONTHLY_RANGE = (1_000.0, 20_000_000.0)
YEARLY_RANGE = (100_000.0, 100_000_000.0)
NAMES = {"TOTAL": "all guests", "FOR": "guests from abroad", "DOM": "guests from Bulgaria"}

SERIES = [
    *[Series(f"{what}_{res}", ds, [("unit", "NR"), ("nace_r2", "I551-I553"), ("c_resid", res)],
             f"{label} at tourist accommodation (NACE I551-I553), {NAMES[res]}, number per month",
             MONTHLY_RANGE, geos=["BG"], since="2015-01", max_age=0.75)
      for what, ds, label in (("nights", "tour_occ_nim", "Nights spent"), ("arrivals", "tour_occ_arm", "Arrivals"))
      for res in ("TOTAL", "FOR", "DOM")],
    *[Series(f"nights_year_{res}", "tour_occ_ninat", [("unit", "NR"), ("nace_r2", "I551-I553"), ("c_resid", res)],
             f"Nights spent at tourist accommodation (NACE I551-I553), {NAMES[res]}, number per year",
             YEARLY_RANGE, geos=["BG"], since="2012", max_age=2) for res in ("TOTAL", "FOR", "DOM")],
    Series("arrivals_year_TOTAL", "tour_occ_arnat", [("unit", "NR"), ("nace_r2", "I551-I553"), ("c_resid", "TOTAL")],
           "Arrivals at tourist accommodation (NACE I551-I553), all guests, number per year",
           YEARLY_RANGE, geos=["BG"], since="2012", max_age=2),
    Series("nights_per_1000", "tour_occ_ninat", [("unit", "P_THAB"), ("nace_r2", "I551-I553"), ("c_resid", "TOTAL")],
           "Nights spent at tourist accommodation (NACE I551-I553) per 1,000 inhabitants, yearly",
           (100.0, 100_000.0), since="2012"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
