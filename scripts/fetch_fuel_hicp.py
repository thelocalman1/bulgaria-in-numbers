"""Fetch how much fuel prices changed in a year in every EU country (Eurostat HICP).

The Weekly Oil Bulletin (fetch_fuel.py) gives prices in euros. This adds Eurostat's comparison
of how fast they moved: dataset prc_hicp_minr, annual rate of change (RCH_A), for
- fuels: CP0722, fuels and lubricants for personal transport
- diesel: CP07221
- petrol: CP07222
Flash months are left out (final figures only).

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "fuel-hicp"
CSV_PATH = DATA_DIR / "fuel-hicp.csv"
META_PATH = DATA_DIR / "meta.json"
DATASET = "prc_hicp_minr"

CHANGE_RANGE = (-70.0, 200.0)  # % change in a year, any country
MAX_REVISION = 3.0             # percentage points, change to a stored Bulgarian value
MAX_AGE = 0.35                 # years the newest Bulgarian month may lag


def _series(key: str, code: str, what: str) -> Series:
    return Series(key, DATASET, [("unit", "RCH_A"), ("coicop18", code)],
                  f"{what} ({code}), harmonised index of consumer prices, annual rate of change",
                  CHANGE_RANGE, since="2016-01", max_age=MAX_AGE, max_revision=MAX_REVISION, final_only=True)


SERIES = [_series("fuels", "CP0722", "Fuels and lubricants for personal transport"),
          _series("diesel", "CP07221", "Diesel"),
          _series("petrol", "CP07222", "Petrol")]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
