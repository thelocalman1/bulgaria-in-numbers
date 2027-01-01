"""Fetch the yearly report on road accidents by the Ministry of Interior and NSI, validate, store.

Source: "Road accidents in the Republic of Bulgaria", a joint yearly PDF of the two institutions,
in Bulgarian, listed on https://www.nsi.bg/en/statistical-data/423 (one file a year, out between
July and September). It counts accidents in which someone was killed or injured, with more detail
than the ministry's monthly reports: province, kind of accident, road, cause, month, weekday, hour,
and who was killed.

Only files not read before are downloaded; a corrected file gets a new address on nsi.bg, so it is
read again. Several tables also print the year before, and the newest report's figure is kept.

Writes data/road-nsi/road-nsi.csv (year, table, key, accidents, killed, injured) and meta.json.
Exit codes: 0 = data OK, 1 = fetch failed, 2 = parse or validation failed (old data stays).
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
from fetch_industry_nsi import _download  # noqa: E402
from mvr import pdf_text  # noqa: E402

PAGE = "https://www.nsi.bg/en/statistical-data/423"
DATA_DIR = ROOT / "data" / "road-nsi"
CSV_PATH = DATA_DIR / "road-nsi.csv"
META_PATH = DATA_DIR / "meta.json"
FIELDS = ["year", "table", "key", "accidents", "killed", "injured"]
VALUES = FIELDS[3:]

# The PDFs mix Latin letters into Cyrillic words ("Oбщo"); map them before comparing.
LOOKALIKE = str.maketrans("ABCEHKMOPTXaceopxy", "АВСЕНКМОРТХасеорху")

PROVINCES = {
    "благоевград": "Blagoevgrad", "бургас": "Burgas", "варна": "Varna", "велико търново": "Veliko Tarnovo",
    "видин": "Vidin", "враца": "Vratsa", "габрово": "Gabrovo", "добрич": "Dobrich", "кърджали": "Kardzhali",
    "кюстендил": "Kyustendil", "ловеч": "Lovech", "монтана": "Montana", "пазарджик": "Pazardzhik",
    "перник": "Pernik", "плевен": "Pleven", "пловдив": "Plovdiv", "разград": "Razgrad", "русе": "Ruse",
    "силистра": "Silistra", "сливен": "Sliven", "смолян": "Smolyan", "софия (столица)": "Sofia city",
    "софия": "Sofia province", "стара загора": "Stara Zagora", "търговище": "Targovishte",
    "хасково": "Haskovo", "шумен": "Shumen", "ямбол": "Yambol"}
KINDS = {
    "блъскане на пешеходец": "Pedestrian hit", "блъскане на велосипедист": "Cyclist hit",
    "блъскане на каруца": "Horse cart hit", "блъскане на животно": "Animal hit",
    "блъскане на лице, работещо": "Road worker hit", "блъскане на дете": "Child on skates or a sled hit",
    "преобръщане на мпс на пътното": "Vehicle overturned on the road",
    "преобръщане на мпс извън": "Vehicle overturned off the road",
    "блъскане в крайпътно": "Roadside structure hit", "блъскане в дърво": "Tree hit",
    "блъскане в стълб": "Pole hit", "блъскане в предпазна": "Guardrail hit",
    "блъскане в препятствие": "Obstacle on the road hit", "блъскане в скат": "Embankment hit",
    "блъскане на паркирано": "Parked vehicle hit", "блъскане в спряло": "Stopped vehicle hit",
    "сблъскване между мпс косо": "Angled collision", "сблъскване между мпс челно": "Head-on collision",
    "сблъскване между мпс отзад": "Rear-end collision", "сблъскване между мпс странично": "Side collision",
    "падане на пътник": "Passenger fell", "блъскане на ппс и влак": "Collision with a train", "друг вид": "Other"}
ROADS = {"автомагистрала": "Motorway", "първокласен": "First-class road", "второкласен": "Second-class road",
         "третокласен": "Third-class road", "общински": "Municipal road", "горски": "Forest road",
         "селскостопански": "Farm road", "извънпътна мрежа": "Off the road network"}
VIOLATIONS = {
    "отнемане на предимство на пешеходец": "Not giving way to a pedestrian",
    "отнемане на друго предимство": "Not giving way to another vehicle",
    "неправилно изпреварване": "Improper overtaking", "неправилни маневри": "Improper maneuver",
    "навлизане в насрещно движение": "Entering oncoming traffic",
    "превишена и несъобразена скорост": "Speeding or driving too fast for the conditions",
    "друго нарушение": "Other violation"}
CAUSES = {"неправилни действия на водача": "Driver", "нарушение на пешеходеца": "Pedestrian",
          "нарушение на пътника": "Passenger", "влошени пътни условия": "Road conditions",
          "техническа неизправност": "Technical fault", "друга причина": "Other cause"}
AGES = {"под 6": "Under 6", "от 6 до 9": "6 to 9", "от 10 до 14": "10 to 14", "от 15 до 17": "15 to 17",
        "от 18 до 20": "18 to 20", "от 21 до 24": "21 to 24", "от 25 до 64": "25 to 64", "65 и повече": "65 and over"}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOURS = [f"{h:02d}-{h + 2:02d}" for h in range(0, 24, 2)]
NUMBER = re.compile(r"(?<!\S)(?:\d+(?:\.\d+)?|-)(?!\S)")
TITLE = re.compile(r"^\s*(?:фиг\.|\d+\.\s*(?:пътнотранспортни|загинали|ранени))")


class ValidationError(Exception):
    pass


def norm(line: str) -> str:
    return re.sub(r"\s+", " ", line.translate(LOOKALIKE)).strip().lower()


def tables(text: str) -> list[tuple[str, list[str]]]:
    """(title, lines) for every table: from its numbered title to the next title or figure."""
    out = []
    for line in map(norm, text.splitlines()):
        if TITLE.match(line):
            out.append((line, []))
        elif out and line:
            out[-1][1].append(line)
    return out


def find(all_tables: list, pattern: str) -> list[list[str]]:
    got = [lines for title, lines in all_tables if re.search(pattern, title)]
    if not got:
        raise ValidationError(f"Table not found: {pattern}")
    return got


def numbers(line: str) -> list[float | None]:
    """'-' means no case, so zero."""
    return [0.0 if t == "-" else float(t) for t in NUMBER.findall(line)]


def rows(lines: list[str], labels: dict[str, str], need: int) -> dict[str, list[float]]:
    """The first row for each label (longest label first, so 'софия (столица)' is not 'софия')."""
    out: dict[str, list[float]] = {}
    for line in lines:
        label = next((k for k in sorted(labels, key=len, reverse=True) if line.startswith(k)), None)
        if label and labels[label] not in out:
            n = numbers(line[len(label):])
            if len(n) >= need:
                out[labels[label]] = n
    gone = set(labels.values()) - set(out)
    if gone:
        raise ValidationError(f"Rows not found: {sorted(gone)}")
    return out


TOTAL = {"общо": "Total"}


def parse(text: str, year: int) -> list[dict]:
    """Every row of one report; rows for the year before come from the tables that print it."""
    ts, out = tables(text), []

    def add(y, table, key, accidents=None, killed=None, injured=None):
        out.append({"year": str(y), "table": table, "key": key, "accidents": accidents, "killed": killed, "injured": injured})

    # Accidents with damage only and with casualties, killed, lightly and badly injured, for two years.
    for key, n in rows(find(ts, r"^1\..* по области$")[0], {**TOTAL, **PROVINCES}, 10).items():
        for y, c in ((year - 1, n[:5]), (year, n[5:10])):
            add(y, "province", key, c[1], c[2], c[3] + c[4])
            if key == "Total":
                add(y, "severity", "Badly injured", injured=c[4])
                add(y, "severity", "Lightly injured", injured=c[3])
    # Injured may be printed as "1 572", so that column is whatever stands between the two shares.
    for key, n in rows(find(ts, r"по вид на произшествията$")[0], {**TOTAL, **KINDS}, 6).items():
        add(year, "kind", key, n[0], n[2], float("".join(f"{x:03.0f}" if i else f"{x:.0f}" for i, x in enumerate(n[4:-1]))))
    two_years = [("road", r"извън населените места по клас на пътя", ROADS),
                 ("cause", r"по основна причина", CAUSES),
                 ("violation", r"по вина на първите водачи на пътни превозни средства според$", VIOLATIONS),
                 ("drunk driver", r"първите водачи на (ппс|пътни превозни средства), употребили", {})]
    for table, pattern, labels in two_years:
        for key, n in rows(find(ts, pattern)[0], {**TOTAL, **labels}, 12).items():
            add(year - 1, table, key, n[0], n[2], n[4])
            add(year, table, key, n[6], n[8], n[10])
    # Alcohol and drugs share one row in the report for 2021 and have one each after it.
    for key, label in (("Alcohol", "употреба на алкохол"), ("Drugs", "употреба на други упойващи средства")):
        line = next((x for x in find(ts, two_years[2][1])[0] if x.startswith(label)), "")
        if len(n := numbers(line[len(label):])) >= 12:
            add(year - 1, "violation", key, n[0], n[2], n[4])
            add(year, "violation", key, n[6], n[8], n[10])
    n = rows(find(ts, r"в населените и извън населените места по области$")[0], TOTAL, 15)["Total"]
    add(year, "place", "In towns and villages", n[3], n[5], n[7])
    add(year, "place", "Outside towns and villages", n[9], n[11], n[13])
    months = [rows(find(ts, p)[0], TOTAL, 13)["Total"] for p in (
        r"^\d+\. пътнотранспортни произшествия през \d{4} г\. по месеци и области",
        r"^\d+\. загинали при .* по месеци и области", r"^\d+\. ранени при .* по месеци и области")]
    for m in range(1, 13):
        add(year, "month", f"{m:02d}", *(c[m] for c in months))
    # Weekdays stand side by side, in some years on two pages; the first page starts with the total.
    parts = find(ts, r"по дни от седмицата и часове на денонощието$")
    week = [x for lines in parts[:1 if len(rows(parts[0], TOTAL, 3)["Total"]) >= 24 else 2]
            for x in rows(lines, TOTAL, 3)["Total"]]
    if len(week) != 24:
        raise ValidationError(f"{len(week)} figures by weekday, expected 24.")
    for i, day in enumerate(DAYS, 1):
        add(year, "weekday", day, *week[3 * i:3 * i + 3])
    hours = {}
    for line in parts[0]:
        m = re.match(r"(\d{1,2}) ?- ?(\d{1,2}) (.*)", line)
        if m and int(m[2]) - int(m[1]) == 2:
            hours[f"{int(m[1]):02d}-{int(m[2]):02d}"] = numbers(m[3])[:3]
    for h in HOURS:
        if h not in hours:
            raise ValidationError(f"No row for the hours {h}.")
        add(year, "hour", h, *hours[h])
    people = rows(find(ts, r"^\d+\. загинали и ранени участници .* по възрастови групи")[0], {**TOTAL, **AGES}, 14)
    for key, n in people.items():
        if key == "Total":
            for i, who in ((2, "Drivers"), (6, "Passengers"), (10, "Pedestrians")):
                add(year, "person", who, killed=n[i], injured=n[i + 2])
        else:
            add(year, "age", key, killed=n[0], injured=n[1])
    for key, n in rows(find(ts, r"^\d+\. загинали и ранени участници .* по пол$")[0], {"жени": "Women", "мъже": "Men"}, 2).items():
        add(year, "sex", key, killed=n[0], injured=n[1])
    return out


def check(got: list[dict], year: int) -> None:
    """The parts of each table must add up to the national totals of the same report."""
    def pick(table):
        return {r["key"]: r for r in got if r["table"] == table and r["year"] == str(year)}
    total = pick("province")["Total"]
    if not (1000 <= total["accidents"] <= 20000 and 100 <= total["killed"] <= 2000):
        raise ValidationError(f"Implausible totals for {year}: {total}")
    for table, cols in (("province", VALUES), ("kind", VALUES), ("place", VALUES), ("month", VALUES),
                        ("weekday", VALUES), ("hour", VALUES), ("cause", VALUES),
                        ("age", VALUES[1:]), ("sex", VALUES[1:]), ("person", VALUES[1:])):
        for c in cols:
            s = sum(r[c] for k, r in pick(table).items() if k != "Total")
            # A few road workers are killed or hurt; people of unknown age are left out of the age rows.
            slack = 40 if table in ("person", "age") else 0
            if abs(s - total[c]) > slack:
                raise ValidationError(f"{year}, {table}: {c} add up to {s:g}, the total is {total[c]:g}.")


def listed(page: str) -> dict[int, str]:
    """{year: address} of the reports on NSI's page; the page lists the newest version of each."""
    out: dict[int, str] = {}
    for m in re.finditer(r'href="(/en/file/\d+/ptp_(\d{4})\.pdf)"', page, re.I):
        out.setdefault(int(m[2]), "https://www.nsi.bg" + m[1])
    return out


def load(path: Path = CSV_PATH) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, **{c: float(r[c]) if r[c] else None for c in VALUES}} for r in csv.DictReader(f)]


def main() -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
    done = {int(y): f["url"] for y, f in meta.get("files", {}).items()}
    try:
        files = listed(_download(PAGE)["data"].decode("utf-8", "replace"))
        if not files:
            print("VALIDATION FAILED: no reports listed on NSI's page.", file=sys.stderr)
            return 2
        changed = [y for y, u in files.items() if done.get(y) != u]
        # Read every report from the oldest changed one on, so the newest report's figure is stored last.
        new = {y: u for y, u in sorted(files.items()) if changed and y >= min(changed)}
        blobs = {y: _download(u) for y, u in new.items()}
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    data = {(r["year"], r["table"], r["key"]): r for r in load()}
    try:
        for y, blob in blobs.items():
            got = parse(pdf_text(blob["data"], layout=True), y)
            check(got, y)
            data.update({(r["year"], r["table"], r["key"]): r for r in got})
    except (ValidationError, IndexError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for k in sorted(data):
            w.writerow({**data[k], **{c: "" if data[k][c] is None else f"{data[k][c]:g}" for c in VALUES}})
    have = meta.get("files", {})
    have.update({str(y): {"url": u, "retrieved": now} for y, u in new.items()})
    meta = {"institution": "Ministry of Interior and National Statistical Institute (NSI)",
            "title": "Road accidents in the Republic of Bulgaria", "page": PAGE,
            "files": dict(sorted(have.items())), "latest": max(have), "retrieved": now}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"Road accident reports up to {meta['latest']}; read now: {sorted(new) or 'none new'}. OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
