"""Fetch health figures for Bulgaria and the EU from Eurostat, check them and store them.

Series (all EU countries and the EU unless noted):
- life_expectancy_{T,M,F}: demo_mlexpec, life expectancy at birth (age Y_LT1), years.
- health_spending_gdp: hlth_sha11_hf, current health expenditure, all financing schemes
  (TOT_HF), % of GDP (PC_GDP).
- out_of_pocket: hlth_sha11_hf, household out-of-pocket payments (HF3), % of current health
  expenditure (PC_CHE).
- infant_mortality: demo_minfind, infant mortality rate (INFMORRT), deaths under one year
  per 1,000 live births.
- unmet_need: hlth_silc_08, people 16 and over reporting an unmet need for a medical
  examination because it was too expensive, too far or the waiting list was too long
  (TXP_TFAR_WLIST), all incomes, % of the age group.
- hospital_stays, hospital_days: hlth_rinpat2 and hlth_ralos1, in-patient discharges per 100,000
  residents and average days in hospital, all diagnoses. New series that start in 2022.
- doctors: hlth_rs_prs2, physicians (PHYS) per 100,000 inhabitants (P_HTHAB), Bulgaria only.
  Bulgaria reports professionally active physicians (PACT); practising (PRACT) is used if it
  ever appears. Countries count doctors differently, so no EU ranking is made from it.
- cause_*: hlth_cd_asdr2, deaths per 100,000 people by cause, standardised for age. From 2013,
  because the EU averages for 2011 and 2012 do not match the later ones.
- pm25_rate, pm25_deaths: sdg_11_52, premature deaths put down to fine particles (PM2.5), per
  100,000 people and in number, estimated by the European Environment Agency.
- smokers_{T,M,F}: sdg_03_30, smokers among people aged 15 and over, %, from the Eurobarometer
  survey, which is held every few years.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "health"
CSV_PATH = DATA_DIR / "health.csv"
META_PATH = DATA_DIR / "meta.json"

LIFE_RANGE = (60.0, 90.0)
SPEND_RANGE = (1.0, 20.0)
CAUSES = {"heart": ("I", "Diseases of the heart and blood vessels"), "cancer": ("C", "Cancer"),
          "lungs": ("J", "Diseases of the respiratory system"),
          "digestive": ("K", "Diseases of the digestive system"),
          "external": ("V01-Y89", "Accidents, suicide and other external causes")}

SERIES = [
    *[Series(f"life_expectancy_{sex}", "demo_mlexpec", [("unit", "YR"), ("age", "Y_LT1"), ("sex", sex)],
             f"Life expectancy at birth (Y_LT1), {name}, years", LIFE_RANGE, since="2000", max_revision=1.0)
      for sex, name in (("T", "total"), ("M", "men"), ("F", "women"))],
    Series("health_spending_gdp", "hlth_sha11_hf", [("unit", "PC_GDP"), ("icha11_hf", "TOT_HF")],
           "Current health expenditure, all financing schemes (TOT_HF), % of GDP", SPEND_RANGE, max_age=4),
    Series("out_of_pocket", "hlth_sha11_hf", [("unit", "PC_CHE"), ("icha11_hf", "HF3")],
           "Household out-of-pocket payments (HF3), % of current health expenditure", (0.0, 80.0), max_age=4),
    Series("infant_mortality", "demo_minfind", [("unit", "RT"), ("indic_de", "INFMORRT")],
           "Infant mortality rate (INFMORRT), deaths under one year per 1,000 live births", (0.0, 30.0)),
    Series("unmet_need", "hlth_silc_08", [("unit", "PC"), ("quant_inc", "TOTAL"), ("reason", "TXP_TFAR_WLIST"),
                                          ("age", "Y_GE16"), ("sex", "T")],
           "Self-reported unmet need for a medical examination: too expensive, too far or waiting list "
           "(TXP_TFAR_WLIST), people aged 16 and over, all incomes, %", (0.0, 50.0)),
    Series("hospital_stays", "hlth_rinpat2", [("unit", "P_HTHAB"), ("icd10", "TOTAL"), ("sex", "T"),
                                              ("age", "TOTAL"), ("hospcare", "INPAT")],
           "Hospital discharges of resident in-patients, all diagnoses (TOTAL), per 100,000 inhabitants",
           (1000.0, 60000.0), since="2022"),
    Series("hospital_days", "hlth_ralos1", [("unit", "NR"), ("icd10", "TOTAL"), ("sex", "T"),
                                            ("age", "TOTAL"), ("hospcare", "ALOS")],
           "Average length of stay of resident in-patients, all diagnoses (TOTAL), days", (1.0, 60.0),
           since="2022"),
    Series("doctors", "hlth_rs_prs2", [("unit", "P_HTHAB"), ("med_spec", "PHYS"), ("wstatus", "PRACT"),
                                       ("wstatus", "PACT")],
           "Physicians (PHYS), professionally active (PACT) or practising (PRACT), per 100,000 inhabitants",
           (100.0, 1500.0), geos=["BG"], since="2000", pick={"wstatus": ["PRACT", "PACT"]}),
    *[Series(f"cause_{k}", "hlth_cd_asdr2", [("unit", "RT"), ("icd10", code), ("sex", "T"), ("age", "TOTAL")],
             f"Standardised death rate, {name[0].lower() + name[1:]} ({code}), per 100,000 inhabitants",
             (1.0, 2500.0), since="2013", max_age=5) for k, (code, name) in CAUSES.items()],
    Series("pm25_rate", "sdg_11_52", [("airpol", "PM2_5"), ("effect", "PMD"), ("unit", "RT")],
           "Premature deaths due to exposure to fine particulate matter (PM2.5), per 100,000 people",
           (0.0, 600.0), since="2007", max_age=5),
    Series("pm25_deaths", "sdg_11_52", [("airpol", "PM2_5"), ("effect", "PMD"), ("unit", "NR")],
           "Premature deaths due to exposure to fine particulate matter (PM2.5), number",
           (0.0, 1000000.0), since="2007", max_age=5),
    *[Series(f"smokers_{sex}", "sdg_03_30", [("unit", "PC_POP"), ("age", "Y_GE15"), ("sex", sex)],
             f"Smokers aged 15 and over, {name}, % of population", (0.0, 80.0), since="2006", max_age=5)
      for sex, name in (("T", "total"), ("M", "men"), ("F", "women"))],
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
