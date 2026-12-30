"""Fetch producer prices in Bulgaria and the EU from Eurostat, check and store them.

Change on the same month (or quarter) a year earlier, not seasonally adjusted (PCH_SM, NSA):
- industry: sts_inpp_m, industry without water supply and waste (B-E36), total (PRC_PRR);
- home: sts_inppd_m, the same for goods sold in the country (PRC_PRR_DOM);
- abroad: sts_inppnd_m, the same for goods sold abroad (PRC_PRR_NDOM);
- services: sts_sepp_q, services for businesses (H to N without K, H-N_X_K), quarterly.

NSI's own index, which is newer for Bulgaria, comes from fetch_industry_nsi.py and
fetch_nsi_tables.py. Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "producer-prices"
CSV_PATH = DATA_DIR / "producer-prices.csv"
META_PATH = DATA_DIR / "meta.json"


def _industry(key: str, dataset: str, code: str, label: str) -> Series:
    return Series(key, dataset, [("indic_bt", code), ("nace_r2", "B-E36"), ("s_adj", "NSA"), ("unit", "PCH_SM")],
                  f"Producer prices in industry (B-E36), {label} ({code}), change on a year earlier, %",
                  (-60.0, 250.0), since="2010-01", max_age=0.5)


SERIES = [
    _industry("industry", "sts_inpp_m", "PRC_PRR", "total"),
    _industry("home", "sts_inppd_m", "PRC_PRR_DOM", "domestic market"),
    _industry("abroad", "sts_inppnd_m", "PRC_PRR_NDOM", "non-domestic market"),
    Series("services", "sts_sepp_q", [("indic_bt", "PRC_PRR"), ("nace_r2", "H-N_X_K"), ("s_adj", "NSA"), ("unit", "PCH_SM")],
           "Producer prices of services for businesses (H-N_X_K), change on a year earlier, %",
           (-40.0, 80.0), since="2015-Q1", max_age=0.9),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
