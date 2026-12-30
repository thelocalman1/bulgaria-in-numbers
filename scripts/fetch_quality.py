"""Fetch life satisfaction, trust, healthy years and views of public institutions from Eurostat.

Yearly series (EU countries and the EU):
- life, life_young, life_old: ilc_pw01, satisfaction with life, average from 0 to 10, people aged 16 and
  over, 16 to 29 and 65 and over;
- life_low: ilc_pw05, share of people with low satisfaction with life, %;
- money: ilc_pw01b, satisfaction with the household's finances, average from 0 to 10;
- trust: ilc_pw03, trust in other people, average from 0 to 10;
- healthy_years: sdg_03_11, healthy life years at birth;
- courts_good, courts_bad: sdg_16_40, share of people who rate the independence of courts and judges as
  good or bad, % (Eurobarometer survey for the European Commission);
- corruption: sdg_16_50, Corruption Perceptions Index, 0 to 100, higher is cleaner. Transparency
  International makes it; Eurostat publishes it among the EU's development indicators.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "quality"
CSV_PATH = DATA_DIR / "quality.csv"
META_PATH = DATA_DIR / "meta.json"

ALL = [("isced11", "TOTAL"), ("sex", "T")]
SCORE = (0.0, 10.0)
SHARE = (0.0, 100.0)

SERIES = [
    Series("life", "ilc_pw01", ALL + [("age", "Y_GE16")], "Satisfaction with life, people aged 16 and over, 0 to 10",
           SCORE, since="2013"),
    Series("life_young", "ilc_pw01", ALL + [("age", "Y16-29")], "Satisfaction with life, people aged 16 to 29, 0 to 10",
           SCORE, since="2013"),
    Series("life_old", "ilc_pw01", ALL + [("age", "Y_GE65")], "Satisfaction with life, people aged 65 and over, 0 to 10",
           SCORE, since="2013"),
    Series("life_low", "ilc_pw05", ALL + [("age", "Y_GE16"), ("lev_satis", "LOW")],
           "People aged 16 and over with low satisfaction with life, %", SHARE, since="2013"),
    Series("money", "ilc_pw01b", ALL + [("age", "Y_GE16"), ("life_sat", "FIN")],
           "Satisfaction with the household's finances, people aged 16 and over, 0 to 10", SCORE, since="2013", max_age=7),
    Series("trust", "ilc_pw03", ALL + [("age", "Y_GE16")], "Trust in others, people aged 16 and over, 0 to 10",
           SCORE, since="2013"),
    Series("healthy_years", "sdg_03_11", [("sex", "T")], "Healthy life years at birth", (30.0, 90.0), since="2008"),
    Series("courts_good", "sdg_16_40", [("lev_perc", "VG_FG")],
           "Independence of courts and judges seen as very or fairly good, %", SHARE, since="2016"),
    Series("courts_bad", "sdg_16_40", [("lev_perc", "VB_FB")],
           "Independence of courts and judges seen as very or fairly bad, %", SHARE, since="2016"),
    Series("corruption", "sdg_16_50", [], "Corruption Perceptions Index, 0 (highly corrupt) to 100 (very clean)",
           SHARE, since="2012"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
