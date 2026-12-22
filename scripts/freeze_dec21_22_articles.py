"""Freeze the data for the home prices (December 21, 2026) and road deaths (December 22, 2026) articles.

Copies the CSV files behind the topic pages into data/analysis/, so that the articles keep the
figures they were written with. Run once per article; it does nothing when meta.json exists.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
JOBS = {
    "home-prices-2026": {
        "period": "2026-Q2", "loans_period": "2026-10", "base": "2020-Q2",
        "files": ["house-prices/house_price_index.csv", "wages/average_wage_quarterly.csv",
                  "bnb-money/interest_rates.csv", "bnb-money/loans_outstanding.csv"],
        "metas": {"hpi": "house-prices", "wages": "wages", "bnb": "bnb-money"}},
    "road-deaths-2026": {
        "period": "2026-11", "eu_year": "2024",
        "files": ["road/road_deaths.csv", "road/road_deaths_bulgaria_by_person.csv",
                  "road/mvr_road_year_to_date.csv", "road/mvr_road_monthly.csv"],
        "metas": {"road": "road"}},
}


def main() -> None:
    for name, job in JOBS.items():
        out = DATA / "analysis" / name
        if (out / "meta.json").exists():
            print(f"{name}: already frozen.")
            continue
        out.mkdir(parents=True, exist_ok=True)
        for f in job["files"]:
            shutil.copy(DATA / f, out / Path(f).name)
        meta = {k: v for k, v in job.items() if k not in ("files", "metas")}
        meta["sources"] = {k: json.loads((DATA / d / "meta.json").read_text()) for k, d in job["metas"].items()}
        (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
        print(f"{name}: frozen.")


if __name__ == "__main__":
    main()
