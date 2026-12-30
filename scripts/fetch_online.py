"""Fetch figures on internet use in Bulgaria and the EU from Eurostat, check and store them.

All series come from the yearly EU survey on the use of ICT in households and by individuals,
people aged 16 to 74 unless noted, % of all people (PC_IND), all EU countries and the EU:
- internet_use, internet_never: isoc_ci_ifp_iu, used the internet in the last 3 months (I_IU3),
  never used it (I_IUX). use_16_24 and use_65_74 are I_IU3 for those ages.
- shopping: isoc_ec_ib20, bought something online in the last 3 months (I_BUY3), since 2020.
- email, calls, social, news, banking: isoc_ci_ac_i, things done online in the last 3 months.
- public_services: isoc_ciegi_ac, used a website or app of a public authority in the last
  12 months (I_IGOVANYS).
- skills: sdg_04_70, at least basic overall digital skills.
- home_internet: isoc_ci_in_h, % of households with internet access.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "online"
CSV_PATH = DATA_DIR / "online.csv"
META_PATH = DATA_DIR / "meta.json"

SHARE = (0.0, 100.0)


def _ind(key: str, dataset: str, code: str, label: str, age: str = "IND_TOTAL", since: str = "2010") -> Series:
    return Series(key, dataset, [("unit", "PC_IND"), ("indic_is", code), ("ind_type", age)],
                  f"{label} ({code}), {age}, % of people", SHARE, since=since)


SERIES = [
    _ind("internet_use", "isoc_ci_ifp_iu", "I_IU3", "Used the internet in the last 3 months", since="2006"),
    _ind("internet_never", "isoc_ci_ifp_iu", "I_IUX", "Never used the internet", since="2006"),
    _ind("use_16_24", "isoc_ci_ifp_iu", "I_IU3", "Used the internet in the last 3 months", "Y16_24"),
    _ind("use_65_74", "isoc_ci_ifp_iu", "I_IU3", "Used the internet in the last 3 months", "Y65_74"),
    _ind("shopping", "isoc_ec_ib20", "I_BUY3", "Last online purchase in the last 3 months", since="2020"),
    _ind("email", "isoc_ci_ac_i", "I_IUEM", "Sending or receiving e-mails"),
    _ind("calls", "isoc_ci_ac_i", "I_IUPH1", "Telephoning or video calls"),
    _ind("social", "isoc_ci_ac_i", "I_IUSNET", "Participating in social networks"),
    _ind("news", "isoc_ci_ac_i", "I_IUNW1", "Reading online news sites, newspapers or magazines"),
    _ind("banking", "isoc_ci_ac_i", "I_IUBK", "Internet banking"),
    _ind("public_services", "isoc_ciegi_ac", "I_IGOVANYS",
         "Used a website or app of public authorities in the last 12 months", since="2022"),
    Series("skills", "sdg_04_70", [("ind_type", "IND_TOTAL")],
           "At least basic overall digital skills (I_DSK2_BAB), IND_TOTAL, % of people", SHARE, since="2021"),
    Series("home_internet", "isoc_ci_in_h", [("unit", "PC_HH"), ("hhtyp", "TOTAL")],
           "Households with internet access, % of households", SHARE, since="2006"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
