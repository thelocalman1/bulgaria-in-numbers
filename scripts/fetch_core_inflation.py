"""Fetch core inflation (HICP without energy, food, alcohol and tobacco) from Eurostat, monthly.

- core: prc_hicp_minr, TOT_X_NRG_FOOD, change on the same month a year earlier, %, for the EU countries,
  the EU and the euro area. Flash estimates are left out.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import ALL_GEOS, Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "core-inflation"
CSV_PATH = DATA_DIR / "core-inflation.csv"
META_PATH = DATA_DIR / "meta.json"

SERIES = [Series("core", "prc_hicp_minr", [("coicop18", "TOT_X_NRG_FOOD"), ("unit", "RCH_A")],
                 "HICP without energy, food, alcohol and tobacco (TOT_X_NRG_FOOD), annual rate of change (RCH_A), %",
                 (-20.0, 50.0), geos=[*ALL_GEOS, "EA"], since="2015-01", max_age=0.35, max_revision=1.0, final_only=True)]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
