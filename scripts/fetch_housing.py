"""Fetch housing conditions from Eurostat (EU-SILC, run in Bulgaria by NSI), check and store them.

Yearly series, share of people, %:
- crowded, crowded_child, crowded_old, crowded_poor: ilc_lvho05a, overcrowding rate: everyone, under 18,
  65 and over, and people below the poverty line;
- owner, mortgage, rent_market, rent_free: ilc_lvho02, owners, owners with a mortgage or loan, tenants at
  market rent, and tenants at a reduced rent or living free;
- cost_heavy, cost_heavy_poor: ilc_lvho07a, people in homes where housing takes over 40% of income;
- cost_median: ilc_lvho08a, median share of income that goes on housing;
- parents, parents_men, parents_women: ilc_lvps08, people aged 25 to 34 who live with their parents;
- cold: ilc_mdes01, cannot afford to keep the home warm;
- damp: ilc_mdho01, leaking roof, damp or rot; noise: ilc_mddw01, noise from neighbors or the street;
- no_bath: ilc_mdho05, no bath, shower or indoor flushing toilet. These three are no longer asked every year.
- rooms: ilc_lvho03, average number of rooms per person.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "housing"
CSV_PATH = DATA_DIR / "housing.csv"
META_PATH = DATA_DIR / "meta.json"

SHARE = (0.0, 100.0)
ALL_HOMES = [("hhcomp", "TOTAL"), ("rskpovth", "TOTAL"), ("unit", "PC")]


def _people(key: str, code: str, label: str, age: str = "TOTAL", income: str = "TOTAL") -> Series:
    return Series(key, code, [("rskpovth", income), ("age", age), ("sex", "T"), ("unit", "PC")], label, SHARE, since="2006")


def _tenure(key: str, code: str, label: str) -> Series:
    return Series(key, "ilc_lvho02", ALL_HOMES + [("tenure", code)], label, SHARE, since="2006")


def _parents(key: str, sex: str, who: str) -> Series:
    return Series(key, "ilc_lvps08", [("age", "Y25-34"), ("sex", sex), ("unit", "PC")],
                  f"{who} aged 25 to 34 who live with their parents, %", SHARE, since="2006")


SERIES = [
    _people("crowded", "ilc_lvho05a", "People living in overcrowded homes, %"),
    _people("crowded_child", "ilc_lvho05a", "People under 18 living in overcrowded homes, %", age="Y_LT18"),
    _people("crowded_old", "ilc_lvho05a", "People aged 65 and over living in overcrowded homes, %", age="Y_GE65"),
    _people("crowded_poor", "ilc_lvho05a", "People below the poverty line living in overcrowded homes, %", income="B_60"),
    Series("rooms", "ilc_lvho03", [("building", "TOTAL"), ("tenure", "TOTAL")], "Average number of rooms per person",
           (0.3, 5.0), since="2006"),
    _tenure("owner", "OWN", "People living in a home their household owns, %"),
    _tenure("mortgage", "OWN_L", "People living in an owned home with a mortgage or housing loan, %"),
    _tenure("rent_market", "RENT_MKT", "People living in a home rented at market price, %"),
    _tenure("rent_free", "RENT_FR", "People living in a home at a reduced rent or free, %"),
    _people("cost_heavy", "ilc_lvho07a", "People in households that spend over 40% of their income on housing, %"),
    _people("cost_heavy_poor", "ilc_lvho07a", "The same for people below the poverty line, %", income="B_60"),
    _people("cost_median", "ilc_lvho08a", "Share of income spent on housing, median, %"),
    _parents("parents", "T", "People"),
    _parents("parents_men", "M", "Men"),
    _parents("parents_women", "F", "Women"),
    Series("cold", "ilc_mdes01", ALL_HOMES, "People who cannot afford to keep their home adequately warm, %", SHARE, since="2006"),
    Series("damp", "ilc_mdho01", ALL_HOMES + [("sex", "T"), ("age", "TOTAL")],
           "People in homes with a leaking roof, damp or rot, %", SHARE, since="2006", max_age=6),
    Series("noise", "ilc_mddw01", ALL_HOMES, "People bothered by noise from neighbors or the street, %", SHARE,
           since="2006", max_age=6),
    Series("no_bath", "ilc_mdho05", ALL_HOMES + [("sex", "T"), ("age", "TOTAL")],
           "People in homes without a bath, shower or indoor flushing toilet, %", SHARE, since="2006", max_age=6),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
