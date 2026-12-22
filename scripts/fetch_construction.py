"""Fetch construction output from Eurostat, check it and store it.

Series: sts_copr_m, volume of production in construction (PRD, NACE F), monthly, for all EU
countries and the EU:
- output_yoy: % change on the same month a year earlier, calendar adjusted (CA)
- output_mom: % change on the previous month, seasonally and calendar adjusted (SCA)
- output_index: index 2021 = 100, SCA
Several countries report quarterly or late, so rankings cover the countries with a figure.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "construction"
CSV_PATH = DATA_DIR / "construction.csv"
META_PATH = DATA_DIR / "meta.json"

CHANGE_RANGE = (-90.0, 400.0)  # % change in one month or year, any country
MAX_REVISION = 12.0            # percentage points or index points, change to a stored Bulgarian value
MAX_AGE = 0.4                  # years the newest Bulgarian month may lag

_BASE = [("indic_bt", "PRD"), ("nace_r2", "F")]
SERIES = [
    Series("output_yoy", "sts_copr_m", _BASE + [("unit", "PCH_SM"), ("s_adj", "CA")],
           "Production in construction (volume), percentage change on the same month of the previous "
           "year, calendar adjusted", CHANGE_RANGE, max_age=MAX_AGE, max_revision=MAX_REVISION),
    Series("output_mom", "sts_copr_m", _BASE + [("unit", "PCH_PRE"), ("s_adj", "SCA")],
           "Production in construction (volume), percentage change on the previous month, seasonally "
           "and calendar adjusted", CHANGE_RANGE, max_age=MAX_AGE, max_revision=MAX_REVISION),
    Series("output_index", "sts_copr_m", _BASE + [("unit", "I21"), ("s_adj", "SCA")],
           "Production in construction (volume), index 2021 = 100, seasonally and calendar adjusted",
           (5.0, 600.0), max_age=MAX_AGE, max_revision=MAX_REVISION),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
