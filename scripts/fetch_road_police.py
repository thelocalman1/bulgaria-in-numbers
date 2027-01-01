"""Fetch the road police's own reports on fines and checks and on electric scooters, validate, store.

Source: Ministry of Interior (MVR), Road Police, two list pages of PDF reports in Bulgarian:
1. "Контролна и административнонаказателна дейност": fines, penalty decrees, drivers caught drunk,
   on drugs or without a licence, since January of the year, one report a month.
2. "Пътнотранспортни произшествия с ИЕПС": accidents with individual electric vehicles (electric
   scooters and similar), by police province, since January of the year, one report a month.

Read: the newest report, the one for the same months a year earlier, and every whole year since
2022 (fines) or 2024 (scooters; that report also has 2023). Files already stored are not read again.

Writes data/road-police/road-police.csv (table, key, period, months, value) and meta.json.
Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed. Nothing is written on failure.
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
import mvr  # noqa: E402
from fetch_road import MVR_PAGE, NUM, _groupings, doc_period  # noqa: E402

DATA_DIR = ROOT / "data" / "road-police"
CSV_PATH = DATA_DIR / "road-police.csv"
META_PATH = DATA_DIR / "meta.json"
FIELDS = ["table", "key", "period", "months", "value"]
STATS = MVR_PAGE.rsplit("/", 1)[0]
PAGES = {"checks": STATS + "/административнонаказателна-дейност",
         "scooters": STATS + "/птп-с-индивидуални-електрически-превозни-средства"}
FIRST_YEAR = {"checks": 2022, "scooters": 2024}

# English key -> the words that follow the number; the last two kinds of fine exist since 2025.
CHECKS = {
    "Speed camera fines": r"(?:издадени )?електронни фиша за скорост",
    "Average speed fines": r"електронни фиша за средна скорост",
    "No technical inspection fines": r"електронни фиша за технически преглед",
    "On-the-spot fines": r"(?:наложени )?глоби (?:на място )?с фиш;",
    "Violation reports": r"съставени актове",
    "Penalty decrees": r"(?:издадени )?наказателни постановления;",
    "No insurance fines": r"електронни фиша по Кодекса за застраховането",
    "Alcohol 0.5 to 0.8": r"[^\d.;]{0,60}водачи за управление на МПС след употреба на алкохол от 0,?5 до 0,?8",
    "Alcohol 0.8 to 1.2": r"[^\d.;]{0,60}водачи за управление на МПС след употреба на алкохол от 0,?8 до 1,?2",
    "Alcohol above 1.2": r"[^\d.;]{0,60}водачи за управление на МПС след употреба на алкохол над 1,?2",
    "Alcohol test refused": r"[^\d.;]{0,160}установяване употребата на алкохол",
    "Drugs": r"установени водачи, управлявали МПС след употреба на наркотични",
    "Drug test refused": r"[^\d.;]{0,160}установяване употребата на наркотични",
    "No licence": r"(?:установени )?неправоспособни водачи",
    "Licence suspended or wrong category": r"водачи на МПС са (?:наказани|установени) за управление на МПС в срока",
}
OPTIONAL = {"Average speed fines", "No technical inspection fines"}
SCOOTER_COLS = ["Accidents", "Accidents with casualties", "Killed", "Injured", "Damage only"]
PROVINCES = {
    "БЛАГОЕВГРАД": "Blagoevgrad", "БУРГАС": "Burgas", "ВАРНА": "Varna", "ВЕЛИКО ТЪРНОВО": "Veliko Tarnovo",
    "ВИДИН": "Vidin", "ВРАЦА": "Vratsa", "ГАБРОВО": "Gabrovo", "ДОБРИЧ": "Dobrich", "КЪРДЖАЛИ": "Kardzhali",
    "КЮСТЕНДИЛ": "Kyustendil", "ЛОВЕЧ": "Lovech", "МОНТАНА": "Montana", "ПАЗАРДЖИК": "Pazardzhik",
    "ПЕРНИК": "Pernik", "ПЛЕВЕН": "Pleven", "ПЛОВДИВ": "Plovdiv", "РАЗГРАД": "Razgrad", "РУСЕ": "Ruse",
    "СИЛИСТРА": "Silistra", "СЛИВЕН": "Sliven", "СМОЛЯН": "Smolyan", "СОФИЙСКА": "Sofia province",
    "СОФИЯ": "Sofia city", "СТАРА ЗАГОРА": "Stara Zagora", "ТЪРГОВИЩЕ": "Targovishte", "ХАСКОВО": "Haskovo",
    "ШУМЕН": "Shumen", "ЯМБОЛ": "Yambol"}


class ValidationError(Exception):
    pass


def parse_checks(text: str) -> dict[tuple[str, str], float]:
    t = mvr.flat(text)
    out = {}
    for key, words in CHECKS.items():
        m = re.search(r"(?<![\d,])" + NUM + " " + words, t, re.I)
        if m:
            out["checks", key] = mvr.num(m[1])
        elif key not in OPTIONAL:
            raise ValidationError(f"No figure for '{key}' in the report on fines.")
    # Riders of electric scooters, in one of two wordings; left out when neither is there.
    m = re.search(r"установени " + NUM + r" нарушения, извършени от водачи на ИЕПС", t)
    two = re.search(r"водачи на ИЕПС са издадени " + NUM + r" наказателни постановления \(НП\) и са наложени " + NUM + " глоби", t)
    if m or two:
        out["checks", "Electric scooter riders penalized"] = mvr.num(m[1]) if m else mvr.num(two[1]) + mvr.num(two[2])
    return out


def parse_scooters(text: str, year: int) -> tuple[dict, dict]:
    """(this period, same period a year earlier): accidents, casualties; provinces for this period."""
    def row(y: int) -> dict:
        for line in text.splitlines():
            m = re.match(rf"\s*(?:до )?(?:м\. ?\w+ )?{y} г\.\s+([\d ]+)$", line)
            if m:
                for g in _groupings(m[1].split(), 5):
                    if g[0] == g[1] + g[4] and g[2] <= g[3]:
                        return {("scooters", c): float(v) for c, v in zip(SCOOTER_COLS, g)}
        raise ValidationError(f"No row for {y} in the report on electric scooters.")
    now, before = row(year), row(year - 1)
    start = text.find("Разпределение на ПТП")
    got = {}
    for line in text[start:].splitlines() if start > 0 else []:
        m = re.match(r"\s*([А-Я][А-Я ]+?)\s+([\d ]+)$", line)
        if m and m[1] == "ОБЩО":
            break
        if m and m[1] in PROVINCES:
            got["scooters by province", PROVINCES[m[1]]] = float(m[2].split()[0])
    if sum(got.values()) != now["scooters", "Accidents"]:
        raise ValidationError(f"Scooter accidents by province add up to {sum(got.values()):g}, the total is {now['scooters', 'Accidents']:g}.")
    return {**now, **got}, before


def listed(page: bytes) -> dict[tuple[int, int], str]:
    """(year, month) -> address of the newest file for that period; month 12 is the whole year."""
    out: dict[tuple[int, int], str] = {}
    for href, label in mvr.links(page):
        p = doc_period(label) if href.lower().endswith(".pdf") and "/upload/" in href else None
        if p and mvr.upload_id(href) > mvr.upload_id(out.get(p, "")):
            out[p] = href
    return out


def wanted(docs: dict, first_year: int) -> list[tuple[int, int]]:
    new = max(docs)
    return sorted({p for p in docs if p[0] >= first_year and (p[1] == 12 or p == new or p == (new[0] - 1, new[1]))})


def check(rows: dict, now: datetime) -> None:
    for (table, key, period, _m), v in rows.items():
        if not 0 <= v < 10_000_000:
            raise ValidationError(f"Implausible figure: {table}, {key}, {period}: {v:g}.")
    for table in PAGES:
        last = max(p for t, _k, p, _m in rows if t == table)
        if (now.year - int(last[:4])) * 12 + now.month - int(last[5:]) > 8:
            raise ValidationError(f"The newest report on {table} is for {last}.")
    for y in {p[:4] for t, _k, p, m in rows if t == "checks" and m == 12}:
        if not 100_000 <= rows["checks", "Speed camera fines", f"{y}-12", 12]:
            raise ValidationError(f"Too few speed camera fines for {y}.")


def load(path: Path = CSV_PATH) -> dict:
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {(r["table"], r["key"], r["period"], int(r["months"])): float(r["value"]) for r in csv.DictReader(f)}


def main() -> int:
    now = datetime.now(timezone.utc)
    meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    files = meta.get("files", {})
    todo = []
    try:
        for table, page in PAGES.items():
            docs = listed(mvr.get(page)[0])
            if not docs:
                print(f"VALIDATION FAILED: no reports listed on {page}", file=sys.stderr)
                return 2
            for p in wanted(docs, FIRST_YEAR[table]):
                name = f"{table} {p[0]}-{p[1]:02d}"
                if files.get(name) != docs[p]:
                    todo.append((name, table, p, docs[p], mvr.pdf_text(mvr.get(docs[p])[0], layout=True)))
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    rows = load()
    try:
        for name, table, (y, m), url, text in todo:
            try:
                got, before = (parse_checks(text), {}) if table == "checks" else parse_scooters(text, y)
            except ValidationError as e:
                raise ValidationError(f"{name}: {e}") from e
            # A new version of a report replaces all its figures. The year before it only fills gaps,
            # except that a running count is compared with the count printed beside it.
            tables = {t for t, _k in got}
            rows = {k: v for k, v in rows.items() if not (k[0] in tables and k[2] == f"{y}-{m:02d}")}
            rows.update({(t, k, f"{y}-{m:02d}", m): v for (t, k), v in got.items()})
            for (t, k), v in before.items():
                key = (t, k, f"{y - 1}-{m:02d}", m)
                if m < 12 or key not in rows:
                    rows[key] = v
            files[name] = url
        check(rows, now)
    except (ValidationError, IndexError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        w.writerows([*k, f"{v:.0f}"] for k, v in sorted(rows.items()))
    latest = {t: max(n.split()[1] for n in files if n.startswith(t)) for t in PAGES}
    meta = {"institution": "Ministry of Interior (MVR), Road Police", "pages": PAGES, "latest": latest,
            "files": dict(sorted(files.items())), "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"Road police reports up to {latest}; read now: {[t[0] for t in todo] or 'none new'}. OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
