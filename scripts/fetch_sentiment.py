"""Fetch economic sentiment, consumer confidence and use of factory capacity from Eurostat.

All come from the European Commission's harmonized business and consumer surveys:
- sentiment: ei_bssi_m_r2, economic sentiment indicator (BS-ESI-I), seasonally adjusted, 100 is
  the long-term average;
- consumers: ei_bsco_m, consumer confidence indicator (BS-CSMCI), seasonally adjusted, balance;
- capacity: ei_bsin_q_r2, capacity utilization in industry (BS-ICU-PC), seasonally adjusted, %.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "sentiment"
CSV_PATH = DATA_DIR / "sentiment.csv"
META_PATH = DATA_DIR / "meta.json"

SERIES = [
    Series("sentiment", "ei_bssi_m_r2", [("indic", "BS-ESI-I"), ("s_adj", "SA")],
           "Economic sentiment indicator (BS-ESI-I), seasonally adjusted, long-term average = 100",
           (30.0, 150.0), since="2005-01", max_age=0.4),
    Series("consumers", "ei_bsco_m", [("indic", "BS-CSMCI"), ("s_adj", "SA"), ("unit", "BAL")],
           "Consumer confidence indicator (BS-CSMCI), seasonally adjusted, balance of answers",
           (-100.0, 60.0), since="2005-01", max_age=0.4),
    Series("capacity", "ei_bsin_q_r2", [("indic", "BS-ICU-PC"), ("s_adj", "SA")],
           "Current level of capacity utilization in industry (BS-ICU-PC), seasonally adjusted, %",
           (20.0, 100.0), since="2005-Q1", max_age=0.6),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
