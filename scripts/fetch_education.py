"""Fetch education figures for Bulgaria and the EU from Eurostat, check them and store them.

Series (all EU countries and the EU):
- early_leavers: edat_lfse_14, people aged 18 to 24 with at most lower secondary education
  who are not in education or training, % of the age group (wstatus POP, sex T).
- tertiary_25_34: edat_lfse_03, people aged 25 to 34 with a university or college degree
  (ISCED 5 to 8), % of the age group.
- adult_learning: trng_lfse_01, people aged 25 to 64 who took part in education or training
  in the last four weeks, % of the age group.
- pisa_{READ,EF461,SCI}: sdg_04_40, 15-year-olds below the basic level (level 2) in the OECD's
  PISA test in reading, mathematics and science, % of those tested. PISA runs every three or
  four years; Eurostat republishes the OECD results.
- education_spending_gdp: gov_10a_exp, general government (S13) total expenditure (TE) on
  education (COFOG GF09), % of GDP.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "education"
CSV_PATH = DATA_DIR / "education.csv"
META_PATH = DATA_DIR / "meta.json"

SHARE_RANGE = (0.0, 90.0)
MAX_REVISION = 3.0     # percentage points, change to a stored Bulgarian value

SERIES = [
    Series("early_leavers", "edat_lfse_14", [("unit", "PC"), ("sex", "T"), ("wstatus", "POP"), ("age", "Y18-24")],
           "Early leavers from education and training, aged 18 to 24, % of the age group",
           SHARE_RANGE, max_revision=MAX_REVISION),
    Series("tertiary_25_34", "edat_lfse_03", [("unit", "PC"), ("sex", "T"), ("isced11", "ED5-8"), ("age", "Y25-34")],
           "Tertiary education attainment (ISCED 5 to 8), aged 25 to 34, % of the age group",
           SHARE_RANGE, max_revision=MAX_REVISION),
    Series("adult_learning", "trng_lfse_01", [("unit", "PC"), ("sex", "T"), ("age", "Y25-64")],
           "Participation in education and training in the last four weeks, aged 25 to 64, %",
           SHARE_RANGE, max_revision=MAX_REVISION),
    *[Series(f"pisa_{f}", "sdg_04_40", [("unit", "PC"), ("sex", "T"), ("levels", "LOW"), ("field", f)],
             f"Low-achieving 15-year-olds in {name} (OECD PISA, below level 2), % of pupils tested",
             SHARE_RANGE, since="2009", max_age=5)
      for f, name in (("READ", "reading"), ("EF461", "mathematics"), ("SCI", "science"))],
    Series("education_spending_gdp", "gov_10a_exp", [("unit", "PC_GDP"), ("sector", "S13"), ("cofog99", "GF09"),
                                                     ("na_item", "TE")],
           "General government total expenditure on education (COFOG GF09), % of GDP", (0.5, 12.0),
           since="2000"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
