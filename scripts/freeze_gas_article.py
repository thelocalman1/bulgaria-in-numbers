"""Freeze the data for the article on gas prices for homes (January 5, 2027).

Writes to data/analysis/gas-prices-2027/:
- prices.csv: KEVR's monthly prices from data/gas/kevr.csv, up to January 2027;
- towns.csv: the highest price for homes in ten places, read from KEVR's newest decision among those;
- meta.json: the decision, the share of gas in household energy (Eurostat, from data/gas/) and the
  reference price of the state refund.
Run again with --refresh when the January decision is in data/gas/kevr.csv.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import fetch_gas_kevr as kevr  # noqa: E402
import page_gas  # noqa: E402
import topic_page as tp  # noqa: E402

OUT = ROOT / "data" / "analysis" / "gas-prices-2027"
LAST = "2027-01"
# Place -> the supplier's line in the decision. The price for homes is the last number of the first line
# at or after it whose last number stands in the column for homes. (Belene shares the price of Svishtov, but there
# the cost of compressed gas is added on top.)
TOWNS = {
    "Sofia": r'"Овергаз Мрежи" АД – Столична община',
    "Varna (three districts)": r'"Примагаз" АД',
    "Sliven": r'"Газтрейд Сливен" ЕООД – община Сливен',
    "Gabrovo": r'"Ситигаз България" ЕАД – [oо]бщина Габрово',
    "Svishtov": r'"ТЕЦЕКО" ЕООД',
    "Samokov": r'"Комекес" АД – община Самоков',
    "Botevgrad": r'"Балкангаз-2000" АД – община Ботевград',
    "Karlovo": r'"Карловогаз" ООД',
    "Svilengrad": r'"Свиленград-Газ" АД – община Свиленград',
    "Gotse Delchev": r'"Неврокоп-газ" АД – община Гоце Делчев',
}
# Half of what Bulgargaz's monthly price exceeds this, November 2026 to March 2027, is paid back to homes.
REFUND = {"reference": 41.57, "share": 0.5, "first": "2026-11", "last": "2027-03", "households": 142000,
          "url": "https://www.overgas.bg/novini/odobreni-sa-kompensatsii-za-bitovite-potrebiteli-na-priroden-gaz/"}


def towns(text: str) -> dict[str, float]:
    """The price for homes per place, EUR per MWh before tax."""
    lines = text[text.index("Пределни цени при продажба"):].splitlines()
    out = {}
    for name, pattern in TOWNS.items():
        at = [i for i, line in enumerate(lines) if re.search(pattern, line)]
        if len(at) != 1:
            raise SystemExit(f"{name}: found {len(at)} times.")
        for line in lines[at[0]:at[0] + 4]:
            nums = list(re.finditer(r"(?<![\d.,])\d{2,3},\d\d(?!\d)", line))
            if nums:
                out[name] = float(nums[-1][0].replace(",", "."))
                break
        else:
            raise SystemExit(f"{name}: no price.")
    return out


def main() -> None:
    if (OUT / "meta.json").exists() and "--refresh" not in sys.argv:
        print("gas-prices-2027: already frozen.")
        return
    rows = [r for r in kevr.read_rows() if r["period"] <= LAST]
    last = rows[-1]
    places = towns(kevr.pdf_text(kevr.get(last["url"])))
    if places["Sofia"] != last["home"]:
        raise SystemExit(f"Sofia is {places['Sofia']} in the table and {last['home']} in the monthly data.")
    if not all(last["bulgargaz"] + 3 < v < last["bulgargaz"] + 60 for v in places.values()):
        raise SystemExit(f"Unlikely prices: {places}")
    by, gas = page_gas.load()
    share = by[("gas_share", "BG")][-1]
    eu = tp.at(by[("gas_share", tp.EU)], share["period"])
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "prices.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=kevr.FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows({**r, "bulgargaz": f"{r['bulgargaz']:.2f}", "home": f"{r['home']:.2f}"} for r in rows)
    with (OUT / "towns.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["place", "home"])
        w.writerows((k, f"{v:.2f}") for k, v in sorted(places.items(), key=lambda x: x[1]))
    (OUT / "meta.json").write_text(json.dumps(
        {"retrieved": json.loads(kevr.META_PATH.read_text())["retrieved"], "period": last["period"],
         "decision": last["decision"], "decision_date": last["decision_date"], "url": last["url"],
         "share": {"period": share["period"], "bg": round(share["value"], 1), "eu": round(eu["value"], 1),
                   "retrieved": gas["retrieved"], "updated": gas["series"]["home_gas"]["eurostat_updated"]},
         "refund": REFUND}, ensure_ascii=False, indent=1) + "\n")
    print(f"gas-prices-2027: frozen up to {last['period']}, {places}")


if __name__ == "__main__":
    main()
