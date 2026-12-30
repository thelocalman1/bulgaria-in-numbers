"""Fetch births and family figures for Bulgaria and the EU from Eurostat, check and store them.

Series (all EU countries and the EU unless noted):
- fertility: demo_find, total fertility rate (TOTFERRT), live births per woman.
- first_birth_age: demo_find, mean age of women at the birth of their first child (AGEMOTH1).
- outside_marriage: demo_find, live births outside marriage (NMARPCT), % of all live births.
- marriages: demo_nind, marriages per 1,000 people (GNUPRT).
- births: demo_gind, live births (LBIRTH), Bulgaria only.
- births_all, births_10_14, births_15_19: demo_fasec, live births by the mother's age. The page
  adds up the two young groups and divides by all births.
- women_15 ... women_45: demo_pjangroup, women on January 1 in five-year age groups, Bulgaria only.
  The page adds them up to women aged 15 to 49.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "births"
CSV_PATH = DATA_DIR / "births.csv"
META_PATH = DATA_DIR / "meta.json"

WOMEN_GROUPS = [15, 20, 25, 30, 35, 40, 45]
_AGES = [("unit", "NR"), ("sex", "T")]

SERIES = [
    Series("fertility", "demo_find", [("indic_de", "TOTFERRT")],
           "Total fertility rate (TOTFERRT), live births per woman", (0.7, 6.0), since="1960",
           max_revision=0.2),
    Series("first_birth_age", "demo_find", [("indic_de", "AGEMOTH1")],
           "Mean age of women at birth of first child (AGEMOTH1), years", (18.0, 40.0), since="1995",
           max_revision=1.0),
    Series("outside_marriage", "demo_find", [("indic_de", "NMARPCT")],
           "Live births outside marriage (NMARPCT), % of all live births", (0.0, 90.0), since="1960",
           max_revision=3.0),
    Series("marriages", "demo_nind", [("indic_de", "GNUPRT")],
           "Crude marriage rate (GNUPRT), marriages per 1,000 people", (0.0, 20.0), since="1990",
           max_revision=0.6),
    Series("births", "demo_gind", [("indic_de", "LBIRTH")], "Live births (LBIRTH), number",
           (20000, 200000), geos=["BG"], since="1960", max_revision=3000),
    Series("births_all", "demo_fasec", _AGES + [("age", "TOTAL")],
           "Live births, mothers of all ages (TOTAL), number", (1000, 6000000), since="2005"),
    Series("births_10_14", "demo_fasec", _AGES + [("age", "Y10-14")],
           "Live births, mothers aged 10 to 14 (Y10-14), number", (0, 20000), since="2005"),
    Series("births_15_19", "demo_fasec", _AGES + [("age", "Y15-19")],
           "Live births, mothers aged 15 to 19 (Y15-19), number", (0, 500000), since="2005"),
    *[Series(f"women_{a}", "demo_pjangroup", [("unit", "NR"), ("sex", "F"), ("age", f"Y{a}-{a + 4}")],
             f"Women aged {a} to {a + 4} on January 1 (Y{a}-{a + 4}), number", (50000, 500000),
             geos=["BG"], since="1990") for a in WOMEN_GROUPS],
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
