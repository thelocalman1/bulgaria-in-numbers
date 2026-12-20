"""Fetch road safety statistics from Eurostat and the Ministry of Interior, validate, store.

Sources:
1. Eurostat sdg_11_40 (Road traffic deaths, by type of roads), all roads (TOTAL), number (NR)
   and rate per 100,000 inhabitants (RT), every EU country and the EU. Yearly, from the CARE
   database of road accidents that national police forces report to the European Commission.
2. Eurostat tran_sf_roadus (Persons killed in road accidents by age, sex and category of persons
   involved), Bulgaria, both sexes, number. Who died: drivers, passengers, pedestrians, by age.
3. Ministry of Interior (MVR), Road Police, "Обща статистика" page
   (https://www.mvr.bg/opp/полезна-информация1/безопасност-на-пътя/статистика/обща-статистика):
   a. the monthly PDF report "Пътнотранспортни произшествия до <month> <year> г." with the
      running totals since January of serious accidents (ТПТП, accidents with people killed or
      injured), people killed and people injured, and the same period of the year before.
      MVR says these monthly counts are not final until the year is closed.
   b. the PDF table "Тежки ПТП ... по месеци" with the same three counts for each month.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published. A failure of the MVR part
alone keeps the last stored MVR files and prints a warning, so Eurostat updates still go out.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402
import mvr  # noqa: E402

DATA_DIR = ROOT / "data" / "road"
DEATHS_CSV = DATA_DIR / "road_deaths.csv"
WHO_CSV = DATA_DIR / "road_deaths_bulgaria_by_person.csv"
YTD_CSV = DATA_DIR / "mvr_road_year_to_date.csv"
MONTHLY_CSV = DATA_DIR / "mvr_road_monthly.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]
SINCE = "2005"
SDG_DS, WHO_DS = "sdg_11_40", "tran_sf_roadus"
SDG_PARAMS = ([("tra_infr", "TOTAL"), ("unit", "NR"), ("unit", "RT"), ("sinceTimePeriod", SINCE)]
              + [("geo", g) for g in GEOS] + [("lang", "EN")])
WHO_PARAMS = [("geo", "BG"), ("sex", "T"), ("unit", "NR"), ("sinceTimePeriod", SINCE), ("lang", "EN")]
MVR_PAGE = mvr.BASE + "/opp/полезна-информация1/безопасност-на-пътя/статистика/обща-статистика"
DEATHS_FIELDS = ["geo", "unit", "period", "value", "status"]
WHO_FIELDS = ["age", "pers_cat", "period", "value", "status"]
YTD_FIELDS = ["period", "months", "accidents", "killed", "injured", "prev_accidents", "prev_killed",
              "prev_injured", "killed_drivers", "killed_passengers", "killed_pedestrians", "url"]
MONTHLY_FIELDS = ["period", "accidents", "killed", "injured", "url"]

BG_DEATHS_RANGE = (200, 1_500)      # road deaths a year
BG_RATE_RANGE = (2, 25)             # deaths per 100,000 inhabitants
MAX_STALENESS_YEARS = 3
MAX_REVISION = 0.10                 # share, change to a stored Bulgarian yearly death count
FIRST_RUN_YEARS = 3                 # full-year MVR reports read on the first run


class ValidationError(Exception):
    pass


# ---------------------------------------------------------------- Eurostat

def eurostat_rows(sdg: dict, who: dict) -> tuple[list[dict], list[dict]]:
    deaths = sorted(({k: r[k] for k in ("geo", "unit", "period", "value", "status")}
                     for r in es.rows(sdg) if r["geo"] in GEOS),
                    key=lambda r: (r["geo"], r["unit"], r["period"]))
    people = sorted(({k: r[k] for k in ("age", "pers_cat", "period", "value", "status")}
                     for r in es.rows(who)),
                    key=lambda r: (r["age"], r["pers_cat"], r["period"]))
    return deaths, people


def validate(deaths: list[dict], old: list[dict], year: int) -> list[str]:
    bg = [r for r in deaths if r["geo"] == "BG" and r["unit"] == "NR"]
    rate = [r for r in deaths if r["geo"] == "BG" and r["unit"] == "RT"]
    if not bg or not rate:
        raise ValidationError("No Bulgarian road deaths in sdg_11_40.")
    if not [r for r in deaths if r["geo"] == "EU27_2020" and r["unit"] == "RT"]:
        raise ValidationError("No EU road death rate in sdg_11_40.")
    for r in bg:
        if not BG_DEATHS_RANGE[0] <= r["value"] <= BG_DEATHS_RANGE[1]:
            raise ValidationError(f"BG road deaths outside {BG_DEATHS_RANGE}: {r}.")
    for r in rate:
        if not BG_RATE_RANGE[0] <= r["value"] <= BG_RATE_RANGE[1]:
            raise ValidationError(f"BG road death rate outside {BG_RATE_RANGE}: {r}.")
    if year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG road death figure is for {bg[-1]['period']}.")
    notes = []
    new = {(r["geo"], r["unit"], r["period"]): r for r in deaths}
    for o in old:
        if o["geo"] != "BG" or o["unit"] != "NR":
            continue
        n = new.get((o["geo"], o["unit"], o["period"]))
        if n is None:
            raise ValidationError(f"Previously stored point disappeared: {o}.")
        if n["value"] != o["value"]:
            if abs(n["value"] - o["value"]) / o["value"] > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG road deaths {o['period']}: {o['value']:g} -> {n['value']:g}")
    return notes


# ---------------------------------------------------------------- MVR monthly reports

def doc_period(label: str) -> tuple[int, int] | None:
    """'Пътнотранспортни произшествия до ноември 2026 г.' -> (2026, 11);
    '... през 2025 г.' (the whole year) -> (2025, 12)."""
    my = mvr.month_year(label)
    if my:
        return my
    m = re.search(r"през\s+(\d{4})", label.lower())
    return (int(m[1]), 12) if m else None


def list_docs(page: bytes) -> tuple[dict, dict]:
    """period -> url for the running-total reports and for the by-month tables (newest link wins
    when MVR lists two files for one period)."""
    ytd, monthly = {}, {}
    for href, label in mvr.links(page):
        if not href.lower().endswith(".pdf"):
            continue
        low = label.lower()
        p = doc_period(label)
        if not p:
            continue
        if low.startswith("пътнотранспортни произшествия"):
            if mvr.upload_id(href) > mvr.upload_id(ytd.get(p, "")):
                ytd[p] = href
        elif low.startswith("тежки птп"):
            if mvr.upload_id(href) > mvr.upload_id(monthly.get(p, "")):
                monthly[p] = href
    return ytd, monthly


NUM = r"(\d{1,3}(?: \d{3})+|\d+)"


def parse_ytd(text: str, period: tuple[int, int]) -> dict:
    """Running totals from the first page of an MVR road accident report."""
    t = mvr.flat(text)
    m = re.search(NUM + r" ТПТП,? (?:при които )?са загинали " + NUM + r" и са ранени " + NUM, t)
    if not m:
        raise ValidationError("No 'ТПТП ... загинали ... ранени' sentence in the MVR report.")
    prev = re.search(r"[–-] ?" + NUM + r" ?/ ?" + NUM + r" ?/ ?" + NUM + r"\)", t)
    if not prev:
        raise ValidationError("No previous-year comparison 'a/b/c' in the MVR report.")
    y, mo = period
    row = {"period": f"{y}-{mo:02d}", "months": mo,
           "accidents": mvr.num(m[1]), "killed": mvr.num(m[2]), "injured": mvr.num(m[3]),
           "prev_accidents": mvr.num(prev[1]), "prev_killed": mvr.num(prev[2]),
           "prev_injured": mvr.num(prev[3])}
    who = re.search(r"загинали \d+ участници[^.]*?водачи ?[–-] ?(\d+); пътници ?[–-] ?(\d+); "
                    r"пешеходци ?[–-] ?(\d+)", t)
    if who:
        row.update(killed_drivers=float(who[1]), killed_passengers=float(who[2]),
                   killed_pedestrians=float(who[3]))
    return row


def _groupings(tokens: list[str], n: int):
    """Ways to read the space-split tokens as n numbers, where '6 235' may be one number."""
    def rec(i: int, left: int):
        if left == 0:
            if i == len(tokens):
                yield []
            return
        if len(tokens) - i < left:
            return
        j = i + 1
        while True:
            value = int("".join(tokens[i:j]))
            for rest in rec(j, left - 1):
                yield [value] + rest
            if j < len(tokens) and len(tokens[j]) == 3 and len(tokens[i]) <= 3 and j - i < 3:
                j += 1
            else:
                break
    yield from rec(0, n)


def parse_monthly(text: str, year: int, months: int, totals: dict) -> list[dict]:
    """The 'Общо' row of the by-month table: accidents, killed, injured for each month, then
    the totals. The reading must add up to the totals in the running-total report."""
    line = next((ln for ln in text.splitlines()
                 if ln.strip().startswith("Общо") and len(re.findall(r"\d+", ln)) >= 6), None)
    if not line:
        raise ValidationError("No 'Общо' row in the MVR by-month table.")
    tokens = re.findall(r"\d+", line)
    want = (totals["accidents"], totals["killed"], totals["injured"])
    for g in _groupings(tokens, 3 * months + 3):
        if tuple(g[-3:]) != want:
            continue
        cols = [g[k:3 * months:3] for k in range(3)]
        if tuple(sum(c) for c in cols) == want:
            return [{"period": f"{year}-{i + 1:02d}", "accidents": float(cols[0][i]),
                     "killed": float(cols[1][i]), "injured": float(cols[2][i])} for i in range(months)]
    raise ValidationError(f"The MVR by-month table does not add up to {want}.")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def fetch_mvr(old_ytd: list[dict], old_monthly: list[dict]) -> tuple[list[dict], list[dict], str]:
    page, _ = mvr.get(MVR_PAGE)
    ytd_docs, month_docs = list_docs(page)
    if not ytd_docs:
        raise ValidationError("No road accident reports listed on the MVR statistics page.")
    have = {r["period"] for r in old_ytd}
    newest = max(ytd_docs)
    years_done = sorted({p[0] for p in ytd_docs if p[1] == 12})[-FIRST_RUN_YEARS:]
    wanted = [newest] + [p for p in ytd_docs if not old_ytd and p[1] == 12 and p[0] in years_done]
    wanted += [p for p in ytd_docs if old_ytd and f"{p[0]}-{p[1]:02d}" not in have and p[0] >= newest[0] - 1]
    rows = {r["period"]: r for r in old_ytd}
    latest_row = None
    for p in sorted(set(wanted)):
        blob, _ = mvr.get(ytd_docs[p])
        try:
            r = parse_ytd(mvr.pdf_text(blob), p)
        except ValidationError as e:
            if p == newest:
                raise
            print(f"Skipped older MVR report {p}: {e}")
            continue
        r["url"] = ytd_docs[p]
        rows[r["period"]] = r
        if p == newest:
            latest_row = r
    monthly = {r["period"]: r for r in old_monthly}
    if newest in month_docs and latest_row:
        blob, _ = mvr.get(month_docs[newest])
        for r in parse_monthly(mvr.pdf_text(blob, layout=True), newest[0], newest[1], latest_row):
            r["url"] = month_docs[newest]
            monthly[r["period"]] = r
    return sorted(rows.values(), key=lambda r: r["period"]), sorted(monthly.values(), key=lambda r: r["period"]), \
        f"{newest[0]}-{newest[1]:02d}"


def validate_mvr(ytd: list[dict]) -> None:
    for r in ytd:
        k, m = float(r["killed"]), int(r["months"])
        if not 0 <= k <= BG_DEATHS_RANGE[1] or (m == 12 and k < BG_DEATHS_RANGE[0]):
            raise ValidationError(f"MVR killed count outside range: {r}.")
        if float(r["accidents"]) < k or float(r["injured"]) < 0:
            raise ValidationError(f"MVR counts do not fit together: {r}.")


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{float(r[k]):.10g}" if isinstance(r.get(k), float) else r.get(k, "")) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    queries = {"sdg": es.url(SDG_DS, SDG_PARAMS), "who": es.url(WHO_DS, WHO_PARAMS)}
    docs = {}
    try:
        for name, q in queries.items():
            docs[name] = es.download(q)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {queries.get(name)}", file=sys.stderr)
        return 1
    try:
        deaths, people = eurostat_rows(docs["sdg"], docs["who"])
        notes = validate(deaths, es.load_csv(DEATHS_CSV), now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    old_meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    mvr_error = ""
    try:
        ytd, monthly, newest = fetch_mvr(read_csv(YTD_CSV), read_csv(MONTHLY_CSV))
        validate_mvr(ytd)
    except Exception as e:  # noqa: BLE001
        mvr_error = str(e)
        print(f"MVR FAILED: {e}", file=sys.stderr)
    write(DEATHS_CSV, deaths, DEATHS_FIELDS)
    write(WHO_CSV, people, WHO_FIELDS)
    if not mvr_error:
        write(YTD_CSV, ytd, YTD_FIELDS)
        write(MONTHLY_CSV, monthly, MONTHLY_FIELDS)
        mvr_meta = {"institution": "Ministry of Interior (MVR), Road Police", "page": MVR_PAGE,
                    "latest_period": newest, "retrieved": now.strftime("%Y-%m-%d")}
    else:
        mvr_meta = old_meta.get("mvr", {})
    meta = {
        "institution": "Eurostat",
        "deaths": {"dataset": SDG_DS, "dataset_label": docs["sdg"].get("label", ""),
                   "eurostat_updated": docs["sdg"].get("updated", ""), "query_url": queries["sdg"]},
        "people": {"dataset": WHO_DS, "dataset_label": docs["who"].get("label", ""),
                   "eurostat_updated": docs["who"].get("updated", ""), "query_url": queries["who"]},
        "eurostat_updated": docs["sdg"].get("updated", ""),
        "retrieved": now.strftime("%Y-%m-%d"),
        "mvr": mvr_meta,
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    bg = [r for r in deaths if r["geo"] == "BG" and r["unit"] == "NR"]
    print(f"BG road deaths {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']:g}.")
    if not mvr_error:
        print(f"MVR running totals: {[(r['period'], r['killed']) for r in ytd]}; months: {len(monthly)}")
    else:
        print("::warning::MVR road accident reports could not be read; kept the last stored copy.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
