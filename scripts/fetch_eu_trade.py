"""Fetch the share of goods trade that each EU country does with the rest of the EU, from Eurostat.

ext_lt_intratrd, all goods (SITC TOTAL), partner EU27_2020, yearly:
- exports: share of exports of goods going to other EU countries, % (PC_TOT_EXP);
- imports: share of imports of goods coming from other EU countries, % (PC_TOT_IMP).

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "eu-trade"
CSV_PATH = DATA_DIR / "eu-trade.csv"
META_PATH = DATA_DIR / "meta.json"

SERIES = [Series(key, "ext_lt_intratrd", [("indic_et", code), ("sitc06", "TOTAL"), ("partner", "EU27_2020")],
                 f"{label} other EU countries, % of the total", (5.0, 100.0), since="2002", max_age=2.5)
          for key, code, label in (("exports", "PC_TOT_EXP", "Exports of goods to"),
                                   ("imports", "PC_TOT_IMP", "Imports of goods from"))]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
