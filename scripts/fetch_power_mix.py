"""Fetch monthly electricity generation by source from Eurostat, check it and store it.

Dataset nrg_cb_pem, net electricity generation in GWh. All EU countries and the EU: the total and
renewables. Bulgaria and the EU only: solar, wind, hydro (with and without pumped storage),
renewable fuels, nuclear and fossil fuels. The site shows quarters, which power_mix.py adds up.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "power-mix"
CSV_PATH = DATA_DIR / "power-mix.csv"
META_PATH = DATA_DIR / "meta.json"

SINCE = "2017-01"              # first month with a renewables total
GWH_RANGE = (-100.0, 400000.0)  # one month; the whole EU makes about 200,000 to 270,000 GWh
MAX_AGE = 0.5                  # years the newest Bulgarian month may lag
MAX_REVISION = 700.0           # GWh, change to a stored Bulgarian month
PAIR = ["BG", "EU27_2020"]


def _series(key: str, siec: str, label: str, geos=None) -> Series:
    kw = {"geos": geos} if geos else {}
    return Series(key, "nrg_cb_pem", [("unit", "GWH"), ("siec", siec)],
                  f"{label} ({siec}), net electricity generation, GWh a month",
                  GWH_RANGE, since=SINCE, max_age=MAX_AGE, max_revision=MAX_REVISION, **kw)


SERIES = [
    _series("total", "TOTAL", "All sources"),
    _series("renewables", "RA000", "Renewables and biofuels, without pumped storage"),
    _series("solar", "RA400", "Solar", PAIR),
    _series("wind", "RA300", "Wind", PAIR),
    _series("hydro_all", "RA100", "Hydro, with pumped storage", PAIR),
    _series("pumped", "RA130", "Pumped storage", PAIR),
    _series("biofuels", "CF_R", "Renewable combustible fuels", PAIR),
    _series("nuclear", "N9000", "Nuclear", PAIR),
    _series("fossil", "FE", "Fossil fuels", PAIR),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
