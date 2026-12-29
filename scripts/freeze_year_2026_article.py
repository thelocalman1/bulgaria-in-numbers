"""Freeze the data for the article on 2026 in numbers (December 30, 2026).

Collects the figures the article uses from the data files behind the topic pages into
data/analysis/year-2026/figures.csv (series, geo, period, value, status), with their sources in
meta.json. Run once; it does nothing when meta.json exists.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

DATA = ROOT / "data"
OUT = DATA / "analysis" / "year-2026"


def read(name: str) -> list[dict]:
    with (DATA / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def meta(name: str) -> dict:
    return json.loads((DATA / name / "meta.json").read_text())


def main() -> None:
    if (OUT / "meta.json").exists():
        print("year-2026: already frozen.")
        return
    rows: list[dict] = []

    def add(series, geo, period, value, status=""):
        if value not in ("", None):
            rows.append({"series": series, "geo": geo, "period": period, "value": value, "status": status})

    for r in read("euro-prices/hicp_index.csv"):
        if (r["geo"] in ("BG", "EA") and r["period"] >= "2025") or (r["geo"] == "HR" and r["coicop"] == "TOTAL" and "2022-12" <= r["period"] <= "2023-12"):
            add("hicp_" + r["coicop"], r["geo"], r["period"], r["value"], r["status"])
    for r in read("inflation/nsi_cpi_annual_rate.csv"):
        if r["period"] == "2026-11":
            add("cpi_yoy", "BG", r["period"], r["value"])
    for r in read("inflation/hicp_annual_rate.csv"):
        if r["geo"] == "BG" and r["period"] in ("2025-11", "2026-11"):
            add("hicp_yoy", "BG", r["period"], r["value"], r["status"])
    for r in read("fuel/fuel_prices_weekly.csv"):
        if r["geo"] == "BG" and r["product"] in ("petrol", "diesel") and r["period"] >= "2025-12-29":
            add(r["product"], "BG", r["period"], r["value"])
    for r in read("wages/average_wage_quarterly.csv"):
        if r["period"] >= "2025":
            add("wage", "BG", r["period"], r["value"], r["status"])
    for r in read("minimum-wage/decrees.csv"):
        add("minimum_wage", "BG", r["effective_from"], r["monthly_eur"])
    for r in read("pensions/monthly.csv"):
        if r["period"] >= "2025":
            add("pension", "BG", r["period"], r["avg_eur"])
    for r in read("unemployment/unemployment_rate.csv"):
        if r["age"] == "TOTAL" and r["period"] in ("2025-10", "2026-10"):
            add("unemployment", r["geo"], r["period"], r["value"], r["status"])
    for r in read("house-prices/house_price_index.csv"):
        if (r["purchase"], r["unit"]) == ("TOTAL", "RCH_A") and r["period"] in ("2025-Q2", "2026-Q2"):
            add("homes", r["geo"], r["period"], r["value"], r["status"])
    for r in read("bnb-money/interest_rates.csv"):
        if r["period"] >= "2025":
            add("home_loan_rate", "BG", r["period"], r["housing"])
    for r in read("bnb-money/loans_outstanding.csv"):
        if r["period"] >= "2025":
            add("home_loans", "BG", r["period"], r["housing"])
    for r in read("electricity/wholesale_monthly_ember.csv"):
        if r["geo"] == "BG" and r["period"] >= "2025":
            add("power_exchange", "BG", r["period"], r["value"])
    parts = ("energy_day", "transmission_access", "transmission", "distribution_access", "distribution")
    for r in read("household-energy/electricity.csv"):
        if r["supplier"] == "electrohold" and r["effective_from"] >= "2025-07-01":
            add("power_home_day", "BG", r["effective_from"], round(1.2 * sum(float(r[k]) for k in parts), 5))
    for r in read("growth/growth.csv"):
        if r["geo"] in ("BG", "EU27_2020") and r["period"] >= "2025" and r["series"] in ("gdp_yoy", "employment_ths", "employment_yoy"):
            add(r["series"], r["geo"], r["period"], r["value"], r["status"])
    for r in read("trade/balance_of_payments.csv"):
        if r["period"] >= "2025":
            add("current_account", "BG", r["period"], r["current_account"])
    for r in read("tourism/tourism.csv"):
        if r["geo"] == "BG" and r["series"] in ("nights_TOTAL", "nights_FOR", "nights_DOM") and r["period"] >= "2025":
            add(r["series"], "BG", r["period"], r["value"], r["status"])
    for r in read("road/mvr_road_year_to_date.csv"):
        if r["period"] in ("2026-11", "2025-12"):
            add("road_killed", "BG", r["period"], r["killed"])
            if r["period"] == "2026-11":
                add("road_killed", "BG", "2025-11", r["prev_killed"])
    for r in read("elections/turnout.csv"):
        add(f"turnout_{r['kind']}_{r['round']}", "BG", r["date"], r["turnout"])
    b = "analysis/budget-debt-2026/"
    for r in read(b + "budget_monthly.csv"):
        add("budget_balance", "BG", r["period"], r["balance"])
        add("budget_balance_gdp", "BG", r["period"], r["balance_pct_gdp"])
    prev = json.loads((DATA / b / "extra.json").read_text())
    add("budget_balance", "BG", "2025-10", round(prev["revenue_prev_year"] - prev["expenditure_prev_year"], 1))
    for r in read(b + "debt_monthly.csv"):
        add("debt", "BG", r["period"], r["total"])
        add("debt_gdp", "BG", r["period"], r["pct_gdp"])

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "figures.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["series", "geo", "period", "value", "status"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    wages, growth = meta("wages")["nsi"], meta("growth")
    study = next(r for r in read("euro-prices/studies.csv") if r["country"] == "BG")
    minwage = {r["effective_from"]: {k: r[k] for k in ("act", "gazette", "gazette_url")} for r in read("minimum-wage/decrees.csv")}
    info = {"retrieved": meta("euro-prices")["retrieved"], "categories": meta("euro-prices")["categories"],
            "updated": {"prices": meta("euro-prices")["eurostat_updated"], "homes": meta("house-prices")["eurostat_updated"],
                        "unemployment": meta("unemployment")["eurostat_updated"], "growth": growth["eurostat_updated"],
                        "tourism": meta("tourism")["eurostat_updated"]},
            "wages_url": wages["file_url"], "fuel_url": meta("fuel")["page_url"], "pensions_url": meta("pensions")["page"],
            "bnb_pages": meta("bnb-money")["pages"], "bop_page": meta("trade")["bop"]["page"], "road_page": meta("road")["mvr"]["page"],
            "kevr_url": next(r["url"] for r in read("household-energy/electricity.csv") if r["effective_from"] == "2026-07-01"),
            "study": study, "minimum_wage": minwage}
    (OUT / "meta.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n")
    print(f"year-2026: frozen, {len(rows)} values.")


if __name__ == "__main__":
    main()
