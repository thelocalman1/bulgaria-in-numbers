"""Fetch waste and recycling figures from Eurostat, check them and store them.

Series (all EU countries and the EU, yearly):
- municipal_recycling: cei_wm011, share of municipal waste that is recycled or composted, %.
- circular_use: env_ac_cur, circular material use rate, the share of all materials used in the
  economy that comes from recycled waste, %.
- municipal_waste, municipal_landfill: env_wasmun, municipal waste generated (GEN) and waste sent
  to landfill (DSP_L_OTH), kilograms per person.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "waste"
CSV_PATH = DATA_DIR / "waste.csv"
META_PATH = DATA_DIR / "meta.json"

MAX_REVISION = 10.0            # percentage points, change to a stored Bulgarian share

SERIES = [
    Series("municipal_recycling", "cei_wm011", [("unit", "PC"), ("wst_oper", "RCY")],
           "Recycling rate of municipal waste, % of municipal waste generated", (0.0, 100.0),
           since="2004", max_revision=MAX_REVISION),
    Series("circular_use", "env_ac_cur", [("unit", "PC")],
           "Circular material use rate, % of all material use", (0.0, 60.0), since="2010",
           max_revision=MAX_REVISION),
    Series("municipal_waste", "env_wasmun", [("unit", "KG_HAB"), ("wst_oper", "GEN")],
           "Municipal waste generated, kilograms per person", (100.0, 1200.0), since="2004"),
    Series("municipal_landfill", "env_wasmun", [("unit", "KG_HAB"), ("wst_oper", "DSP_L_OTH")],
           "Municipal waste sent to landfill or other disposal (D1-D7, D12), kilograms per person",
           (0.0, 1200.0), since="2004"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
