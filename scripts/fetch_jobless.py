"""Fetch long-term unemployment and young people outside work and education from Eurostat, yearly.

- long_term: sdg_08_40, people out of work for a year or longer, % of the labor force;
- neet: sdg_08_20, people aged 15 to 29 who neither work nor study or train, %.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "jobless"
CSV_PATH = DATA_DIR / "jobless.csv"
META_PATH = DATA_DIR / "meta.json"

SERIES = [
    Series("long_term", "sdg_08_40", [("sex", "T")], "Unemployed for a year or longer, % of the labor force",
           (0.0, 40.0), since="2009", max_age=2.5),
    Series("neet", "sdg_08_20", [("sex", "T")], "People aged 15 to 29 neither in work nor in education or training, %",
           (0.0, 60.0), since="2009", max_age=2.5),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
