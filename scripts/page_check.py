"""Check that no page has fallen behind its official source.

Runs with the release watch (releases.yml), so three times a day and without anyone asking.
It compares what is stored in data/ with the sources and reports only problems:
1. the daily full check of every source (scripts/run_plan.py) has not finished since yesterday,
2. Eurostat updated a dataset at least two days ago and the stored copy is older,
3. a source without such a date (NSI, BNB, ministries, Oil Bulletin, KZP) should have
   published a newer period by now, going by its usual delay.
Each problem is mailed once. No figures are published or changed here.
"""
from __future__ import annotations

import csv
import json
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from pathlib import Path

import run_plan

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
EUROSTAT_GRACE_DAYS = 2

# (what, page, file in data/, column, most days the newest period's end may lie back).
# The limit is the length of a period plus the source's usual delay plus about two weeks.
PERIODS = [
    ("NSI consumer prices", "/inflation/", "inflation/nsi_cpi_annual_rate.csv", "period", 60),
    ("NSI average wage", "/wages/", "wages/average_wage_quarterly.csv", "period", 155),
    ("NSI industrial production", "/industrial-production/", "industry/nsi_industrial_production.csv", "period", 85),
    ("NSI business climate", "/business-climate/", "nsi-climate/nsi-climate.csv", "period", 45),
    ("NSI trips abroad and visits", "/tourism/", "nsi-trips/nsi-trips.csv", "period", 75),
    ("NSI spending on trips", "/tourism/", "nsi-trip-spending/nsi-trip-spending.csv", "period", 200),
    ("NSI energy products", "/electricity-prices/", "nsi-energy/nsi-energy.csv", "period", 105),
    ("NSI service producer prices", "/producer-prices/", "nsi-service-prices/nsi-service-prices.csv", "period", 200),
    ("NSI job vacancies", "/job-vacancies/", "vacancies/nsi_job_vacancies.csv", "period", 185),
    ("NSI migration", "/migration/", "migration/international_migration.csv", "year", 500),
    ("BNB balance of payments", "/trade-and-investment/", "trade/balance_of_payments.csv", "period", 95),
    ("BNB foreign direct investment", "/trade-and-investment/", "trade/fdi_monthly.csv", "period", 95),
    ("BNB trade partners", "/trade-and-investment/", "trade/trade_partners.csv", "period", 110),
    ("BNB interest rates", "/interest-rates-and-loans/", "bnb-money/interest_rates.csv", "period", 75),
    ("BNB reserves", "/external-debt-and-reserves/", "bnb-money/reserves.csv", "period", 60),
    ("BNB external debt", "/external-debt-and-reserves/", "bnb-money/external_debt.csv", "period", 105),
    ("NOI pensions", "/pensions/", "pensions/monthly.csv", "period", 170),
    ("Interior Ministry road accidents", "/road-safety/", "road/mvr_road_monthly.csv", "period", 60),
    ("Interior Ministry crime bulletin", "/crime/", "crime/mvr_crimes_monthly.csv", "period", 95),
    ("Ember wholesale electricity", "/electricity-prices/", "electricity/wholesale_monthly_ember.csv", "period", 50),
    ("European Commission EU spending and revenue", "/eu-money/", "eu-money/eu-money.csv", "period", 670),
    ("EC Weekly Oil Bulletin", "/fuel-prices/", "fuel/fuel_prices_weekly.csv", "period", 21),
    ("KEVR monthly gas price", "/natural-gas-prices/", "gas/kevr.csv", "period", 12),
    ("KZP shop prices", "/shopping-basket/", "basket/basket_daily.csv", "date", 5),
]


def period_end(p: str) -> date:
    """Last day of '2025', '2026-Q3', '2026-11' or '2026-12-14'."""
    if re.fullmatch(r"\d{4}", p):
        return date(int(p), 12, 31)
    m = re.fullmatch(r"(\d{4})-Q([1-4])", p)
    y, mo = (int(m[1]), 3 * int(m[2])) if m else (int(p[:4]), int(p[5:7]))
    if not m and len(p) == 10:
        return date.fromisoformat(p)
    return date(y, mo, monthrange(y, mo)[1])


def newest(path: Path, column: str) -> str | None:
    """Newest Bulgarian period in a data file (files without a geo column are all Bulgarian)."""
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as f:
        return max((r[column] for r in csv.DictReader(f) if r.get("geo", "BG") == "BG" and r.get(column)),
                   default=None)


def stored_updates(data: Path = DATA) -> dict[str, date]:
    """Eurostat dataset code -> its update date in our stored copy (the oldest, if several pages use it)."""
    out: dict[str, date] = {}

    def walk(o):
        if isinstance(o, dict):
            code = o.get("dataset")
            if isinstance(code, str) and o.get("eurostat_updated"):
                d = datetime.fromisoformat(o["eurostat_updated"]).date()
                out[code] = min(d, out.get(code, d))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for f in sorted(data.glob("*/*meta.json")):
        walk(json.loads(f.read_text(encoding="utf-8")))
    return out


def problems(today: date, toc: dict[str, date] | None, data: Path = DATA) -> list[tuple[str, str]]:
    """[(key, sentence)]. The key changes with the period, so each problem is mailed once."""
    out = []
    full = run_plan.load_state(data / "runs" / "state.json").get("full_check", "")
    if full < (today - timedelta(days=1)).isoformat():
        out.append((f"full-{full}", f"The daily check of every source last finished on {full or 'no recorded day'}."))
    stored = stored_updates(data)
    for code in sorted({c for s in run_plan.SOURCES for c in s.eurostat}):
        there, here = (toc or {}).get(code), stored.get(code)
        if there and here and there > here and (today - there).days >= EUROSTAT_GRACE_DAYS:
            out.append((f"{code}-{there}", f"Eurostat updated `{code}` on {there}, but the site still has "
                                           f"the version of {here}."))
    for what, page, name, column, limit in PERIODS:
        p = newest(data / name, column)
        if p and (today - period_end(p)).days > limit:
            out.append((f"{name}-{p}", f"{what} ({page}): the newest period on the site is {p}. "
                                       "A newer one is probably out."))
    return out


def report(state: dict, today: date, toc: dict[str, date] | None, data: Path = DATA) -> list[str]:
    """Markdown lines for problems no email has carried yet; remembers them in state."""
    found = problems(today, toc, data)
    old = set(state.get("page_check", []))
    # Without Eurostat's list nothing is known about its datasets, so keep what was reported.
    state["page_check"] = [k for k, _t in found] + (sorted(old - {k for k, _t in found}) if toc is None else [])
    new = [t for k, t in found if k not in old]
    if not new:
        return []
    return ["### Pages that may be behind their source", ""] + [f"- {t}" for t in new] + [""]


if __name__ == "__main__":  # look by hand: python scripts/page_check.py
    try:
        _toc = run_plan.fetch_toc()
    except Exception as e:  # noqa: BLE001
        print(f"Eurostat's table of contents not readable: {e}")
        _toc = None
    _today = run_plan.sofia_now().date()
    for _w, _page, _n, _c, _limit in PERIODS:
        _p = newest(DATA / _n, _c)
        print(f"{_w}: newest {_p}, {(_today - period_end(_p)).days if _p else '?'} days old, limit {_limit}")
    _s = stored_updates()
    print(f"{len(_s)} Eurostat datasets stored.")
    for _k, _t in problems(_today, _toc):
        print("BEHIND:", _t)
