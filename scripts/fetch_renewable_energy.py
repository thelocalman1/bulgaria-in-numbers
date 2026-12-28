"""Fetch the yearly share of renewables in all energy use from Eurostat (nrg_ind_ren), check, store.

This is the measure behind the EU's renewable energy target: renewables as a share of gross final
energy consumption, overall and in electricity, heating and cooling, and transport.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "renewable-energy"


def _series(key: str, code: str, label: str, geos=None) -> Series:
    kw = {"geos": geos} if geos else {}
    return Series(key, "nrg_ind_ren", [("unit", "PC"), ("nrg_bal", code)], f"{label} ({code}), percent",
                  (0.0, 120.0), since="2004", max_age=2.2, max_revision=5.0, **kw)


PAIR = ["BG", "EU27_2020"]
SERIES = [
    _series("overall", "REN", "Renewables in gross final energy consumption"),
    _series("electricity", "REN_ELC", "Renewables in electricity consumption", PAIR),
    _series("heating", "REN_HEAT_CL", "Renewables in heating and cooling", PAIR),
    _series("transport", "REN_TRA", "Renewables in transport", PAIR),
]


def main() -> int:
    return run(SERIES, DATA_DIR / "renewable-energy.csv", DATA_DIR / "meta.json")


if __name__ == "__main__":
    sys.exit(main())
