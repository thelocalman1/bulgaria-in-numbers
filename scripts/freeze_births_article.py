"""Freeze the data for the article on births in Bulgaria (December 31, 2026).

Writes data/analysis/births-2025/births.csv (series, geo, period, value, status) and meta.json. All
figures are Eurostat's except the series that start with nsi_, which are read by code from NSI's
yearly press release (PDF, needs pdftotext). Run once; it does nothing when meta.json exists.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

OUT = ROOT / "data" / "analysis" / "births-2025"
FIELDS = ["series", "geo", "period", "value", "status"]
AGE_GROUPS = [f"Y{a}-{a + 4}" for a in range(15, 50, 5)]
AGES = [f"Y{a}" for a in range(15, 50)]
NR = [("unit", "NR")]
# series -> (dataset, query, first period, countries, what it is). Series with several ages get the
# age added to their name, for example women_Y25-29.
QUERIES = {
    "fertility": ("demo_find", [("indic_de", "TOTFERRT")], "2000", es.EU_MEMBERS, "Total fertility rate, live births per woman"),
    "first_birth_age": ("demo_find", [("indic_de", "AGEMOTH1")], "2015", es.EU_MEMBERS, "Mean age of women at birth of first child"),
    "births": ("demo_gind", [("indic_de", "LBIRTH")], "1960", ["BG"], "Live births"),
    "girls_born": ("demo_gind", [("indic_de", "FLBIRTH")], "1995", ["BG"], "Live births, girls"),
    "deaths": ("demo_gind", [("indic_de", "DEATH")], "2015", ["BG"], "Deaths"),
    "births_by_age": ("demo_fasec", NR + [("sex", "T")] + [("age", a) for a in ["TOTAL"] + AGE_GROUPS], "2015", ["BG"],
                      "Live births by the mother's age"),
    "women": ("demo_pjan", NR + [("sex", "F")] + [("age", a) for a in AGES], "2015", ["BG"],
              "Women on January 1 by single year of age"),
    "rate_by_age": ("demo_frate", NR + [("age", a) for a in AGES], "2015", ["BG"], "Live births per woman by single year of age"),
}
NSI_YEARS = {
    "2024": "https://www.nsi.bg/en/file/28604/Population2024_en_F59F6N4.pdf",
    "2025": "https://www.nsi.bg/en/file/35195/population_and_demographic_processes%20EN.pdf",
}
NSI_PAGE = "https://www.nsi.bg/en/press-release/naselenie-i-demografski-procesi-9002"


def nsi(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "nsi.pdf"
        pdf.write_bytes(urllib.request.urlopen(req, timeout=90).read())
        txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    return re.sub(r"\s+", " ", txt)


def pick(txt: str, pattern: str) -> list[float]:
    got = re.findall(pattern, txt)
    if len(got) != 1:
        raise SystemExit(f"NSI release: {len(got)} matches for {pattern!r}")
    return [float(x.replace(" ", "")) for x in (got[0] if isinstance(got[0], tuple) else (got[0],))]


def main() -> None:
    if (OUT / "meta.json").exists():
        print("births-2025: already frozen.")
        return
    rows, info = [], {}
    for name, (ds, params, since, geos, what) in QUERIES.items():
        url = es.url(ds, params + [("sinceTimePeriod", since)] + [("geo", g) for g in geos] + [("lang", "EN")])
        doc = es.download(url)
        ages = len({v for k, v in params if k == "age"}) > 1
        got = [{"series": f"{name}_{r['age']}" if ages else name, "geo": r["geo"], "period": r["period"],
                "value": r["value"], "status": r["status"]} for r in es.rows(doc)]
        if not got:
            raise SystemExit(f"{name}: no values.")
        rows += got
        info[name] = {"dataset": ds, "label": doc["label"], "what": what, "eurostat_updated": doc["updated"],
                      "query_url": url}

    def add(series, period, value):
        rows.append({"series": series, "geo": "BG", "period": period, "value": value, "status": ""})
    for y, url in NSI_YEARS.items():
        add("nsi_fertility", y, pick(nsi(url), rf"per woman in {y} was (\d\.\d\d)\.")[0])
    txt = nsi(NSI_YEARS["2025"])
    add("nsi_births", "2025", pick(txt, r"born in 2025, of which (\d\d \d{3}) \(")[0])
    add("nsi_deaths", "2025", pick(txt, r"number of deaths in 2025 was (\d\d \d{3}) and")[0])
    add("nsi_women_15_49_dec31", "2025", pick(txt, r"31\.12\.2025 was (\d \d{3} \d{3})\.")[0])
    lo, hi = pick(txt, r"between (\d\d\.\d) in Sliven district to (\d\d\.\d) in So\S+ \(stolitsa\)")
    add("nsi_first_birth_age_sliven", "2025", lo)
    add("nsi_first_birth_age_sofia", "2025", hi)
    add("nsi_birth_rate_sliven", "2025", pick(txt, r"Sliven - (\d+\.\d)‰, and Yambol")[0])
    add("nsi_birth_rate_smolyan", "2025", pick(txt, r"lowest in the districts Smolyan - (\d+\.\d)‰")[0])

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "births.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "meta.json").write_text(json.dumps({
        "retrieved": date.today().isoformat(), "series": info,
        "nsi": {"title": "Population and Demographic Processes in 2025, final data", "url": NSI_PAGE,
                "files": NSI_YEARS}}, ensure_ascii=False, indent=1) + "\n")
    print(f"births-2025: frozen, {len(rows)} values.")


if __name__ == "__main__":
    main()
