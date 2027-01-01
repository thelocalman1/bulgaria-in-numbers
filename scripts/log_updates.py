"""Append new figures to data/latest/updates.csv for the Latest page.

Runs in the daily workflow after the fetch steps. For each topic page it reads the newest figure
(through the social card builders, which already hold the headline sentence) and adds a row when
that period is not in the log yet. A row is never changed afterwards, so the feed keeps the
figures as they were first published. Revisions to an old period do not add a row; a flash
estimate that becomes final does not either.

NSI's national CPI is read straight from its data file. Its flash estimate and its final figure
each get a row, because NSI publishes them as two separate releases. These rows are dated
by the day the fetch first saw the figure.

Each row is dated by when the source published the figure: Eurostat's update stamp, the NSI file
date, the State Gazette date of the decree, the Oil Bulletin week or the KZP archive day.
The shopping basket changes every day, so it gets at most one row a week.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import social_cards as sc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOG = DATA / "latest" / "updates.csv"
# New topic pages, announced once on Latest on the day they first appear. Pages that were live
# before this log existed are listed with an empty date and are not shown.
PAGES_LOG = DATA / "latest" / "pages.csv"
PAGE_FIELDS = ["date", "id", "path", "page", "text"]
FIELDS = ["date", "slug", "period", "page", "path", "figure", "label", "text", "source"]
BASKET_GAP_DAYS = 7
# A figure already on Latest gets one more row when the source revises it (the headline figure
# as shown changes) or when a flash, provisional or first estimate becomes final. Daily shop
# prices and weekly fuel prices are left out: their newest figure is replaced too often.
# renewable-electricity: Eurostat revises some months of its generation file with every update.
# electricity-prices: a month switches from Ember to our IBEX file, which is not a revision.
NO_REVISIONS = {"shopping-basket", "fuel-prices", "electricity-prices", "renewable-electricity"}
PRELIMINARY = (", flash estimate", ", provisional", ", first estimate")
REVISED, FINAL = " (revised)", " (final)"

MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                      "August", "September", "October", "November", "December"], 1)}


def _meta(name: str, file: str = "meta.json") -> dict:
    return json.loads((DATA / name / file).read_text())


def _decided(name: str, file: str) -> str:
    """The date of the newest decision in a CSV of KEVR prices."""
    with (DATA / name / file).open(newline="", encoding="utf-8") as f:
        return max(r["decision_date"] for r in csv.DictReader(f))


def _nsi_seen(name: str) -> str:
    """The day our fetch first saw the newest period of a group in fetch_nsi_tables.py."""
    return list(_meta(name)["first_seen"].values())[-1]


def _iso(stamp: str) -> str:
    return datetime.fromisoformat(stamp).date().isoformat()


def _gazette_date() -> str:
    """State Gazette date of the minimum wage decree in force today."""
    import page_minwage
    _data, decrees, _meta_ = page_minwage.load()
    cur, _next = page_minwage.in_force(decrees, date.today())
    m = re.search(r"of (\w+) (\d+), (\d{4})", cur["gazette"])
    return date(int(m[3]), MONTHS[m[1]], int(m[2])).isoformat()


def _electricity_date() -> str:
    """The day the newest month appeared: the day our IBEX file was read, or Ember's retrieval."""
    import page_electricity as pe
    ember, daily, _h, _b, meta = pe.load()
    bg, src = pe.wholesale(ember, daily)
    m = list(bg)[-1]
    if src[m] == "IBEX":
        return date.today().isoformat()
    return meta.get("ember", {}).get("retrieved") or meta["retrieved"]


def _household_energy() -> dict:
    """The regulator's electricity price decision in force today."""
    import page_household_energy as m
    return m.current()["power"][m.MAIN]


def _minfin_published() -> str:
    import page_public_finances as pf
    r = pf.load_minfin()[-1]
    return r.get("published") or r["read"]


# slug of the social card -> (page name, icon, how to date it)
RELEASED = {
    "inflation": ("Inflation", "chart", lambda: _iso(_meta("inflation")["eurostat_updated"])),
    "unemployment": ("Unemployment", "job-search", lambda: _iso(_meta("unemployment")["eurostat_updated"])),
    "average-wage": ("Wages", "wallet",
                     lambda: parsedate_to_datetime(_meta("wages")["nsi"]["file_last_modified"]).date().isoformat()),
    "minimum-wage": ("Wages", "hand-coins", _gazette_date),
    "population": ("Population", "population", lambda: _iso(_meta("population")["eurostat_updated"])),
    "gdp-per-person": ("GDP per person", "factory", lambda: _iso(_meta("gdp")["index"]["eurostat_updated"])),
    "industrial-production": ("Industrial production", "cog",
                              lambda: _iso(_meta("industry")["eurostat_updated"])),
    "job-vacancies": ("Job vacancies", "clipboard-list",
                      lambda: _iso(_meta("vacancies")["eurostat_updated"])),
    "migration": ("Migration", "plane",
                  lambda: parsedate_to_datetime(_meta("migration")["age"]["file_last_modified"]).date().isoformat()),
    "temporary-protection": ("Migration", "plane", lambda: _iso(_meta("protection")["eurostat_updated"])),
    # BNB's file stamp can be a day before the release, so the "data as of" date in its footnote wins.
    "trade": ("Trade and investment", "ship",
              lambda: (datetime.strptime(_meta("trade")["bop"]["as_of"], "%d %B %Y").date().isoformat()
                       if _meta("trade")["bop"].get("as_of") else _meta("trade")["retrieved"])),
    "government-debt": ("Government debt and budget", "scale",
                        lambda: _iso(_meta("public-finances")["debt_quarterly"]["eurostat_updated"])),
    "state-budget": ("Government debt and budget", "scale", lambda: _minfin_published()),
    "electricity-prices": ("Electricity prices", "plug", _electricity_date),
    "renewable-electricity": ("Electricity prices", "plug", lambda: _iso(_meta("power-mix")["eurostat_updated"])),
    "household-energy": ("Household energy prices", "flame",
                         lambda: _household_energy()["decision_date"]),
    "road-safety": ("Road safety", "car", lambda: _meta("road").get("mvr", {}).get("retrieved") or _meta("road")["retrieved"]),
    "crime": ("Crime", "siren", lambda: _meta("crime").get("mvr_yearly", {}).get("retrieved") or _meta("crime")["retrieved"]),
    # NOI and BNB files carry no release date we can read; the day we first read the new month is used.
    "pensions": ("Pensions", "piggy-bank", lambda: _meta("pensions")["retrieved"]),
    "interest-rates": ("Interest rates and loans", "percent", lambda: _meta("bnb-money")["retrieved"]),
    "external-debt": ("External debt and reserves", "globe", lambda: _meta("bnb-money")["retrieved"]),
    "rail-safety": ("Rail safety", "train-front", lambda: _iso(_meta("rail")["eurostat_updated"])),
    "farm-productivity": ("Farm productivity", "wheat", lambda: _iso(_meta("farm")["eurostat_updated"])),
    "economic-growth": ("Economic growth", "chart-line",
                        lambda: _iso(_meta("growth")["series"]["gdp_yoy"]["eurostat_updated"])),
    "labor-costs": ("Labor costs", "clock",
                    lambda: _iso(_meta("labor-costs")["series"]["lci_total"]["eurostat_updated"])),
    "construction": ("Construction", "hammer",
                     lambda: _iso(_meta("construction")["series"]["output_yoy"]["eurostat_updated"])),
    "taxes": ("Taxes", "receipt", lambda: _iso(_meta("taxes")["series"]["total"]["eurostat_updated"])),
    "eu-money": ("EU money", "arrows", lambda: _meta("eu-money").get("file_date") or _meta("eu-money")["retrieved"]),
    "business-climate": ("Business climate", "thermometer", lambda: _nsi_seen("nsi-climate")),
    # NSI's file stamp can lie two weeks before the release, so the day we fetched it is used.
    "producer-prices": ("Producer prices", "package", lambda: _meta("industry", "nsi_meta.json")["retrieved"]),
    "births-and-families": ("Births and families", "baby",
                            lambda: _iso(_meta("births")["series"]["fertility"]["eurostat_updated"])),
    "life-online": ("Life online", "wifi", lambda: _iso(_meta("online")["series"]["internet_use"]["eurostat_updated"])),
    "climate-and-emissions": ("Climate and emissions", "cloud-sun",
                              lambda: _iso(_meta("emissions")["series"]["total"]["eurostat_updated"])),
    "quality-of-life": ("Quality of life", "smile", lambda: _iso(_meta("quality")["series"]["life"]["eurostat_updated"])),
    "natural-gas-prices": ("Natural gas prices", "heater", lambda: _iso(_meta("gas")["series"]["home"]["eurostat_updated"])),
    "natural-gas-monthly": ("Natural gas prices", "heater", lambda: _decided("gas", "kevr.csv")),
    "housing-conditions": ("Housing conditions", "building", lambda: _iso(_meta("housing")["series"]["crowded"]["eurostat_updated"])),
    "waste-and-recycling": ("Waste and recycling", "recycle",
                            lambda: _iso(_meta("waste")["series"]["municipal_recycling"]["eurostat_updated"])),
    "house-prices": ("House prices", "home", lambda: _iso(_meta("house-prices")["eurostat_updated"])),
    "poverty": ("Poverty and inequality", "hand-heart",
                lambda: _iso(_meta("poverty")["datasets"]["poverty"]["eurostat_updated"])),
    "economic-forecasts": ("Economic forecasts", "telescope", lambda: _meta("forecasts")["sources"]["ec"]["files_dated"]),
    "bnb-forecast": ("Economic forecasts", "telescope",
                     lambda: _meta("forecasts")["sources"]["bnb"]["file_date"]),
    "ai-use": ("Innovation and AI", "lightbulb", lambda: _iso(_meta("innovation")["ai"]["eurostat_updated"])),
    "health": ("Health", "heart-pulse", lambda: _iso(_meta("health")["series"]["life_expectancy_T"]["eurostat_updated"])),
    "education": ("Education", "graduation-cap",
                  lambda: _iso(_meta("education")["series"]["early_leavers"]["eurostat_updated"])),
    "tourism": ("Tourism", "luggage", lambda: _iso(_meta("tourism")["series"]["nights_TOTAL"]["eurostat_updated"])),
    "elections": ("Elections", "vote", lambda: _meta("elections")["retrieved"]),
    "fuel-prices": ("Fuel prices", "fuel", lambda: _meta("fuel")["latest_bulletin"]),
    "fuel-price-change": ("Fuel prices", "fuel",
                          lambda: _iso(_meta("fuel-hicp")["series"]["fuels"]["eurostat_updated"])),
    "shopping-basket": ("Shopping basket", "basket", lambda: _meta("basket")["latest_archive"]),
}




def cpi_row() -> dict | None:
    """Row for the newest NSI national CPI figure, flash and final logged separately."""
    import build_site
    from common import month_name
    import text_templates as tt
    cpi, meta = build_site.load_cpi()
    if not cpi:
        return None
    cur = cpi[-1]
    by_geo, _m = build_site.load()
    hicp = next((r for r in by_geo["BG"] if r["period"] == cur["period"]), None)
    label = f"National consumer price index (NSI), annual rate, {month_name(cur['period'])}"
    label += ", flash estimate" if cur["status"] == "p" else ", final"
    # Dated by the day our fetch first saw it: on Dec 15, 2026 NSI's file stamp read Dec 14
    # although the same URL still served the November flash that morning.
    return {"date": meta["retrieved"],
            "slug": "inflation-nsi-cpi", "period": label, "page": "Inflation", "path": "/inflation/",
            "figure": tt.fmt_pct(cur["value"]), "label": label, "text": tt.cpi_sentence(cur, hicp),
            "source": f"National Statistical Institute (NSI), {meta['file']}"}


def period_key(label: str) -> str:
    """The label without status notes, so a flash estimate turning final is the same period."""
    return re.sub(r", (flash estimate|provisional)$", "", label)


def base_period(period: str) -> str:
    for mark in (REVISED, FINAL):
        if period.endswith(mark):
            return period[: -len(mark)]
    return period


def institution(source: str) -> str:
    """'Eurostat, job vacancy statistics (jvs_q_r21)' -> 'Eurostat'."""
    return re.split(r"[,(]", source)[0].strip()


def follow_up(c: dict, last: dict, figure: str) -> dict | None:
    """A revision or final-figure row for a period that is already on Latest, or None."""
    key = period_key(c["label"])
    lead = next((p for p in c["post"] if p), c["sentence"])
    was_prelim = last["label"].endswith(PRELIMINARY)
    now_final = not c["label"].endswith(PRELIMINARY)
    who = institution(c["source"])
    if figure != last["figure"] and c["slug"] not in NO_REVISIONS:
        return {"period": key + REVISED, "label": f"{c['label']}, revised from {last['figure']}",
                "text": f"{who} revised this figure from {last['figure']} to {figure}. {lead}"}
    if was_prelim and now_final and figure == last["figure"]:
        return {"period": key + FINAL, "label": f"{c['label']}, final",
                "text": f"The final figure is {figure}, the same as the earlier estimate. {lead}"}
    return None


def read_log() -> list[dict]:
    if not LOG.exists():
        return []
    with LOG.open(newline="") as f:
        return list(csv.DictReader(f))


def new_rows(log: list[dict]) -> list[dict]:
    seen = {(r["slug"], r["period"]) for r in log}
    by_key = {}
    for r in log:  # rows are appended in time order, so the last one wins
        by_key[(r["slug"], base_period(r["period"]))] = r
    out = []
    for fn in sc.CARDS:
        try:
            c = fn()
        except Exception as exc:  # a page whose data is missing gets no row today
            print(f"skip {fn.__name__}: {exc}")
            continue
        if not c or c["slug"] not in RELEASED:
            continue
        name, _icon, when = RELEASED[c["slug"]]
        key = period_key(c["label"])
        figure = c["figure"] + (" " + c["unit"] if c.get("unit") else "")
        last = by_key.get((c["slug"], key))
        if last:
            extra = follow_up(c, last, figure)
            if extra:  # compared with the newest row for this period, so it is added once
                out.append({"date": when(), "slug": c["slug"], "page": name, "path": c["path"],
                            "figure": figure, "source": c["source"], **extra})
            continue
        if (c["slug"], key) in seen:
            continue
        d = when()
        if c["slug"] == "shopping-basket":
            last = max((r["date"] for r in log if r["slug"] == c["slug"]), default=None)
            if last and (date.fromisoformat(d) - date.fromisoformat(last)).days < BASKET_GAP_DAYS:
                continue
        out.append({"date": d, "slug": c["slug"], "period": key, "page": name, "path": c["path"],
                    "figure": c["figure"] + (" " + c["unit"] if c.get("unit") else ""),
                    "label": c["label"], "text": next((p for p in c["post"] if p), c["sentence"]),
                    "source": c["source"]})
    try:
        c = cpi_row()
    except Exception as exc:  # noqa: BLE001
        print(f"skip NSI CPI: {exc}")
        c = None
    if c and (c["slug"], c["period"]) not in seen:
        out.append(c)
    return out


def new_pages(today: str) -> list[dict]:
    """A row for each topic page that is built now but not in pages.csv yet."""
    import build_site
    import nav
    import seo
    known = set()
    if PAGES_LOG.exists():
        with PAGES_LOG.open(newline="") as f:
            known = {r["id"] for r in csv.DictReader(f)}
    out = []
    for pid in sorted(build_site.available_pages() - known):
        p = nav.PAGES.get(pid)
        if not p:
            continue
        text = seo.DATASETS.get(p["path"], {}).get("description", "")
        out.append({"date": today, "id": pid, "path": p["path"], "page": p["name"], "text": text})
    return out


def log_new_pages() -> None:
    rows = new_pages(date.today().isoformat())
    if not rows:
        return
    write_header = not PAGES_LOG.exists()
    with PAGES_LOG.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PAGE_FIELDS)
        if write_header:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"Latest: new page {r['date']} {r['path']}")


def main() -> int:
    log_new_pages()
    log = read_log()
    rows = new_rows(log)
    if not rows:
        print("Latest: no new figures.")
        return 0
    LOG.parent.mkdir(parents=True, exist_ok=True)
    write_header = not LOG.exists()
    with LOG.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if write_header:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"Latest: {r['date']} {r['slug']} {r['period']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
