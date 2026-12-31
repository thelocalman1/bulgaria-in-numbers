"""Freeze the data for the articles of January 2 (minimum wage) and January 3, 2027 (migration).

Copies the rows the articles use from the data the site already has (Eurostat, NSI and the decrees) to
data/analysis/minimum-wage-2027/ and data/analysis/migration-2025/, so later updates do not change the
articles. The countries people came from are read by code from NSI's yearly release (PDF, needs
pdftotext). Run once; an article that has its meta.json is left alone.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from freeze_births_article import NSI_PAGE, NSI_YEARS, nsi, pick  # noqa: E402

DATA = ROOT / "data"
FIELDS = ["series", "geo", "period", "value", "status"]


def read(path: str) -> list[dict]:
    with (DATA / path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def meta(folder: str) -> dict:
    return json.loads((DATA / folder / "meta.json").read_text())


def row(series, geo, period, value, status="") -> dict:
    return {"series": series, "geo": geo, "period": period, "value": value, "status": status}


def save(slug: str, name: str, rows: list[dict], info: dict) -> None:
    out = DATA / "analysis" / slug
    out.mkdir(parents=True, exist_ok=True)
    with (out / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (out / "meta.json").write_text(json.dumps({"frozen": date.today().isoformat(), **info}, ensure_ascii=False, indent=1) + "\n")
    print(f"{slug}: frozen, {len(rows)} values.")


def minimum_wage() -> None:
    rows = [row("minimum_" + r["currency"].lower(), r["geo"], r["period"], r["value"], r["status"])
            for r in read("minimum-wage/minimum_wage_eurostat.csv")
            if r["value"] and (r["period"] == "2026-S2" or r["geo"] == "BG" and r["currency"] == "EUR")]
    decrees = {r["effective_from"]: r for r in read("minimum-wage/decrees.csv")}
    for day in ("2026-01-01", "2027-01-01"):
        rows += [row("decree_month", "BG", day[:4], decrees[day]["monthly_eur"]), row("decree_hour", "BG", day[:4], decrees[day]["hourly_eur"])]
    rows += [row("prices", "BG", r["period"], r["value"], r["status"]) for r in read("euro-prices/hicp_index.csv")
             if r["geo"] == "BG" and r["coicop"] == "TOTAL"]
    rows += [row("average_wage", "BG", r["period"], r["value"], r["status"]) for r in read("wages/average_wage_quarterly.csv")]
    save("minimum-wage-2027", "wages.csv", rows, {
        "minimum": meta("minimum-wage"), "decree": decrees["2027-01-01"], "prices": meta("euro-prices"), "wages": meta("wages")["nsi"]})


def migration() -> None:
    rows = [row(k, "BG", r["year"], r[k]) for r in read("migration/international_migration.csv") if r["sex"] == "total"
            for k in ("immigrants", "emigrants", "net")]
    rows += [row(f"{r['flow']}_{k}", "BG", r["year"], r[k]) for r in read("migration/international_migration_by_citizenship.csv")
             for k in ("total", "bulgarian", "eu", "non_eu")]
    rows += [row(r["indic_de"], "BG", r["period"], r["value"], r["status"]) for r in read("population/population_change.csv")
             if r["geo"] == "BG" and r["indic_de"] in ("JAN", "LBIRTH", "DEATH", "NATGROW", "CNMIGRAT") and int(r["period"]) >= 2010]
    txt = nsi(NSI_YEARS["2025"])
    got = pick(txt, r"share of immigrants from Türkiye \((\d+\.\d)%\), Ukraine \((\d+\.\d)%\) and Germany \((\d+\.\d)%\)")
    rows += [row(f"from_{c}", "BG", "2025", x) for c, x in zip(("turkey", "ukraine", "germany"), got)]
    got = pick(txt, r"growth was registered in Kardzhali \((\d+\.\d)‰\), Burgas \((\d+\.\d)‰\), and Varna \((\d+\.\d)‰\)")
    rows += [row(f"rate_{c}", "BG", "2025", x) for c, x in zip(("kardzhali", "burgas", "varna"), got)]
    save("migration-2025", "migration.csv", rows, {
        "migration": meta("migration"), "population": meta("population"),
        "nsi": {"title": "Population and Demographic Processes in 2025, final data", "url": NSI_PAGE, "file": NSI_YEARS["2025"]}})


if __name__ == "__main__":
    for slug, run in (("minimum-wage-2027", minimum_wage), ("migration-2025", migration)):
        if (DATA / "analysis" / slug / "meta.json").exists():
            print(f"{slug}: already frozen.")
        else:
            run()
