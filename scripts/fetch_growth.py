"""Fetch quarterly economic growth and employment from Eurostat, check them and store them.

Series (all EU countries and the EU unless noted), seasonally and calendar adjusted (SCA):
- gdp_yoy, gdp_qoq: namq_10_gdp, GDP at market prices (B1GQ), chain linked volumes, % change on
  the same quarter a year earlier and on the previous quarter.
- gdp_meur: namq_10_gdp, GDP at current prices, million euro, not adjusted (Bulgaria only).
- employment_yoy: namq_10_pe, people employed in the country (EMP_DC), % change on a year earlier.
- employment_ths: the same in thousand persons (Bulgaria only).

Eurostat's early GDP estimates come out before Bulgaria's full national accounts. Bulgaria's
newest quarters stay marked "p" (provisional) for a long time and are labeled on the page.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "growth"
CSV_PATH = DATA_DIR / "growth.csv"
META_PATH = DATA_DIR / "meta.json"

CHANGE_RANGE = (-30.0, 40.0)   # % change, any country (Ireland's GDP has swung by more than 25%)
MAX_REVISION = 4.0             # percentage points, change to a stored Bulgarian growth rate
MAX_AGE = 0.75                 # years the newest Bulgarian quarter may lag

_GDP = [("na_item", "B1GQ")]
_EMP = [("na_item", "EMP_DC"), ("s_adj", "SCA")]
SERIES = [
    Series("gdp_yoy", "namq_10_gdp", _GDP + [("unit", "CLV_PCH_SM"), ("s_adj", "SCA")],
           "Gross domestic product at market prices (B1GQ), chain linked volumes, percentage change "
           "on the same quarter of the previous year, seasonally and calendar adjusted",
           CHANGE_RANGE, max_age=MAX_AGE, max_revision=MAX_REVISION),
    Series("gdp_qoq", "namq_10_gdp", _GDP + [("unit", "CLV_PCH_PRE"), ("s_adj", "SCA")],
           "Gross domestic product at market prices (B1GQ), chain linked volumes, percentage change "
           "on the previous quarter, seasonally and calendar adjusted",
           CHANGE_RANGE, max_age=MAX_AGE, max_revision=MAX_REVISION),
    Series("gdp_meur", "namq_10_gdp", _GDP + [("unit", "CP_MEUR"), ("s_adj", "NSA")],
           "Gross domestic product at market prices (B1GQ), current prices, million euro, unadjusted",
           (1000.0, 200000.0), geos=["BG"], max_age=MAX_AGE),
    Series("employment_yoy", "namq_10_pe", _EMP + [("unit", "PCH_SM_PER")],
           "Total employment, domestic concept (EMP_DC), persons, percentage change on the same "
           "quarter of the previous year, seasonally and calendar adjusted",
           CHANGE_RANGE, max_age=MAX_AGE, max_revision=MAX_REVISION),
    Series("employment_ths", "namq_10_pe", _EMP + [("unit", "THS_PER")],
           "Total employment, domestic concept (EMP_DC), thousand persons, seasonally and calendar adjusted",
           (1000.0, 6000.0), geos=["BG"], max_age=MAX_AGE),
    Series("gdp_index", "nama_10_gdp", [("na_item", "B1GQ"), ("unit", "CLV_I20")],
           "Gross domestic product at market prices (B1GQ), yearly, chain linked volumes, index, 2020 = 100",
           (20.0, 250.0), since="2006", max_age=2),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
