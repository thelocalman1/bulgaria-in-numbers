"""Fetch tax revenue as a share of GDP from Eurostat, check it and store it.

Series, all from gov_10a_taxag (general government and EU institutions, S13_S212, % of GDP), for
all EU countries and the EU: the total of taxes and social contributions that Eurostat uses in its
yearly release (D2_D5_D91_D61_M_D995), and its main parts: value added tax, excise duties,
personal income tax, corporate income tax and social contributions.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from eurostat_topic import Series, run  # noqa: E402

DATA_DIR = ROOT / "data" / "taxes"
CSV_PATH = DATA_DIR / "taxes.csv"
META_PATH = DATA_DIR / "meta.json"

MAX_REVISION = 2.0     # points of GDP, change to a stored Bulgarian value
PARTS = {"social": ("D61", "Net social contributions"),
         "vat": ("D211", "Value added type taxes"),
         "income": ("D51A_C1", "Taxes on individual or household income, including holding gains"),
         "excise": ("D214A", "Excise duties and consumption taxes"),
         "corporate": ("D51B_C2", "Taxes on the income or profits of corporations, including holding gains")}


def _tax(key: str, item: str, label: str, value_range: tuple) -> Series:
    return Series(key, "gov_10a_taxag", [("unit", "PC_GDP"), ("sector", "S13_S212"), ("na_item", item)],
                  f"{label} ({item}), % of GDP", value_range, since="2000", max_revision=MAX_REVISION)


SERIES = [
    _tax("total", "D2_D5_D91_D61_M_D995", "Total receipts from taxes and social contributions, including "
         "imputed social contributions, after deduction of amounts assessed but unlikely to be collected",
         (10.0, 60.0)),
    *[_tax(k, item, label, (-1.0, 40.0)) for k, (item, label) in PARTS.items()],
]


def main() -> int:
    return run(SERIES, CSV_PATH, META_PATH)


if __name__ == "__main__":
    sys.exit(main())
