"""Fetch people under temporary protection (mostly from Ukraine) from Eurostat, check, store.

migr_asytpsm: people with temporary protection at the end of each month, all citizenships and
Ukrainians; migr_asytpspop: the same per 1,000 residents. The series start in February 2024:
Eurostat flags Bulgaria's earlier months as using a different definition (d) and that month as a
break in the series (b), when the count fell from about 172,000 to 46,000.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "protection"
SINCE = "2024-02"
PAIR = ["BG", "EU27_2020"]
MAX_AGE = 0.5   # years the newest Bulgarian month may lag


def _people(key: str, citizen: str, label: str) -> Series:
    return Series(key, "migr_asytpsm", [("unit", "PER"), ("citizen", citizen), ("sex", "T"), ("age", "TOTAL")],
                  label, (0.0, 8_000_000.0), geos=PAIR, since=SINCE, max_age=MAX_AGE, max_revision=20_000)


SERIES = [
    _people("people", "TOTAL", "people under temporary protection at the end of the month, all citizenships"),
    _people("ukrainians", "UA", "people under temporary protection at the end of the month, citizens of Ukraine"),
    Series("rate", "migr_asytpspop", [("citizen", "TOTAL")],
           "people under temporary protection per 1,000 residents, all citizenships",
           (0.0, 100.0), since=SINCE, max_age=MAX_AGE, max_revision=4.0),
]


def main() -> int:
    return run(SERIES, DATA_DIR / "protection.csv", DATA_DIR / "meta.json")


if __name__ == "__main__":
    sys.exit(main())
