"""Fetch the net international investment position from Eurostat, check and store it.

What residents own abroad minus what they owe abroad, end of quarter:
- net_gdp: tipsii40, % of GDP, all EU countries (Eurostat has no EU total);
- net, direct, portfolio, derivatives, other: bop_iip6_q, EUR million, Bulgaria only. What is
  left of the net figure is the central bank's official reserves.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "investment-position"
CSV_PATH = DATA_DIR / "investment-position.csv"
META_PATH = DATA_DIR / "meta.json"

PARTS = {"net": ("FA", "all"), "direct": ("FA__D__F", "direct investment"),
         "portfolio": ("FA__P__F", "portfolio investment"), "derivatives": ("FA__F__F7", "financial derivatives"),
         "other": ("FA__O__F", "other investment")}

SERIES = [
    Series("net_gdp", "tipsii40", [("partner", "WRL_REST")],
           "Net international investment position, % of GDP", (-400.0, 400.0), since="2008-Q1", max_age=0.9),
    *[Series(key, "bop_iip6_q", [("currency", "MIO_EUR"), ("bop_item", code), ("sector10", "S1"), ("sectpart", "S1"),
                                 ("stk_flow", "N_LE"), ("partner", "WRL_REST")],
             f"Net international investment position, {name} ({code}), EUR million",
             (-300_000.0, 300_000.0), geos=["BG"], since="2010-Q1", max_age=0.9)
      for key, (code, name) in PARTS.items()],
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
