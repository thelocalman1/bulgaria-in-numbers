"""Fetch natural gas prices for homes and businesses from Eurostat, check and store them.

Half-yearly series, euro per kilowatt-hour (gross calorific value):
- home: nrg_pc_202, homes using 20 to 199 GJ a year (band D2, 5,556 to 55,556 kWh), all taxes included;
- home_no_tax: the same before taxes;
- home_pps: the same with taxes, in purchasing power standards;
- business: nrg_pc_203, businesses using 10,000 to 99,999 GJ a year (band I3), without VAT.
Yearly series:
- part_energy, part_network, part_taxes: nrg_pc_202_c, what the home price is made of, euro per kWh;
- home_gas, home_energy: nrg_d_hhq, natural gas and all energy used by households, terajoules.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "gas"
CSV_PATH = DATA_DIR / "gas.csv"
META_PATH = DATA_DIR / "meta.json"

BAND = ("nrg_cons", "GJ20-199")
PRICE = (0.0, 0.6)
BG_EU = ["BG", "EU27_2020"]


def _home(key: str, tax: str, currency: str, label: str) -> Series:
    return Series(key, "nrg_pc_202", [BAND, ("unit", "KWH"), ("tax", tax), ("currency", currency)],
                  f"Natural gas for homes using 20 to 199 GJ a year, {label}", PRICE, since="2007-S2", max_age=1.5)


def _part(key: str, code: str, label: str) -> Series:
    return Series(key, "nrg_pc_202_c", [BAND, ("unit", "KWH"), ("currency", "EUR"), ("nrg_prc", code)],
                  f"Natural gas for homes using 20 to 199 GJ a year, {label}, euro per kWh", (-0.3, 0.6),
                  geos=BG_EU, since="2017")


def _energy(key: str, code: str, label: str) -> Series:
    return Series(key, "nrg_d_hhq", [("nrg_bal", "FC_OTH_HH_E"), ("siec", code), ("unit", "TJ")],
                  f"Energy used by households, {label}, terajoules", (0.0, 20_000_000.0), since="2010", max_age=4)


SERIES = [
    _home("home", "I_TAX", "EUR", "all taxes included, euro per kWh"),
    _home("home_no_tax", "X_TAX", "EUR", "before taxes, euro per kWh"),
    _home("home_pps", "I_TAX", "PPS", "all taxes included, purchasing power standards per kWh"),
    Series("business", "nrg_pc_203", [("nrg_cons", "GJ10000-99999"), ("unit", "KWH"), ("tax", "X_VAT"), ("currency", "EUR")],
           "Natural gas for businesses using 10,000 to 99,999 GJ a year, without VAT, euro per kWh", PRICE,
           geos=BG_EU, since="2007-S2", max_age=1.5),
    _part("part_energy", "NRG_SUP", "energy and supply"),
    _part("part_network", "NETC", "network costs"),
    _part("part_taxes", "TAX_FEE_LEV_CHRG", "taxes, fees and levies"),
    _energy("home_gas", "G3000", "natural gas"),
    _energy("home_energy", "TOTAL", "all energy"),
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
