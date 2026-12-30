"""Fetch greenhouse gas emissions, heat and cold, and weather losses from Eurostat, check and store them.

Yearly series:
- total: env_air_gge, all greenhouse gases without land use and forests and with no memo items
  (TOTX4_MEMO), million tonnes of CO2 equivalent, all EU countries;
- energy, transport, factories, buildings, processes, farming, waste, land: the same table by
  source (CRF codes), Bulgaria and the EU;
- per_head: sdg_13_10, the same total per person, tonnes (Eurostat has no EU average there);
- cooling, heating: nrg_chdd_a, cooling and heating degree days;
- losses, losses_head: sdg_13_40, economic losses from extreme weather and climate events, at constant
  prices: million euro in the year, and euro per person as a thirty-year average.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "emissions"
CSV_PATH = DATA_DIR / "emissions.csv"
META_PATH = DATA_DIR / "meta.json"

SECTORS = {"energy": ("CRF1A1", "power plants, heating plants and refineries"),
           "transport": ("CRF1A3", "transport"),
           "factories": ("CRF1A2", "fuel burned in manufacturing and construction"),
           "buildings": ("CRF1A4", "homes, offices, shops and farms (fuel burned on site)"),
           "processes": ("CRF2", "industrial processes and product use"),
           "farming": ("CRF3", "agriculture"), "waste": ("CRF5", "waste management"),
           "land": ("CRF4", "land use and forests")}


def _gas(key: str, code: str, label: str, geos: list | None = None) -> Series:
    more = {"geos": geos} if geos else {}
    return Series(key, "env_air_gge", [("airpol", "GHG"), ("unit", "MIO_T"), ("src_crf", code)],
                  f"Greenhouse gases, million tonnes of CO2 equivalent, {label} ({code})", (-600.0, 6000.0),
                  since="1990", max_age=4, **more)


SERIES = [
    _gas("total", "TOTX4_MEMO", "total without land use and forests"),
    *[_gas(k, code, label, ["BG", "EU27_2020"]) for k, (code, label) in SECTORS.items()],
    Series("per_head", "sdg_13_10", [("src_crf", "TOTX4_MEMO"), ("unit", "T_HAB")],
           "Greenhouse gases without land use and forests, tonnes per person", (0.0, 60.0), since="1990"),
    Series("cooling", "nrg_chdd_a", [("indic_nrg", "CDD")], "Cooling degree days", (0.0, 2500.0), since="1980"),
    Series("heating", "nrg_chdd_a", [("indic_nrg", "HDD")], "Heating degree days", (0.0, 9000.0), since="1980"),
    Series("losses", "sdg_13_40", [("statinfo", "VAL_A"), ("unit", "MEUR_KP")],
           "Economic losses from weather- and climate-related extremes, million euro at constant prices",
           (0.0, 200_000.0), since="1980"),
    Series("losses_head", "sdg_13_40", [("statinfo", "AVG_30Y"), ("unit", "EUR_HAB_KP")],
           "Economic losses from weather- and climate-related extremes, thirty-year average, euro per person "
           "at constant prices", (0.0, 2000.0), since="2009"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
