"""Fetch the monthly natural gas prices approved by KEVR, validate and store them.

Every month the Energy and Water Regulatory Commission (KEVR) approves the price at which the public
supplier Bulgargaz sells gas to local suppliers and heating companies, and with it the highest price
each local supplier may charge. The decisions are PDFs listed on
https://www.dker.bg/bg/resheniya/resheniya-za-<year>-g.html and are found by their titles. Stored per month,
in euros per MWh before excise duty and VAT (older decisions are in leva, converted at the fixed rate):
- bulgargaz: what local suppliers pay Bulgargaz;
- home: the highest price for homes of Overgas Mrezhi, which serves Sofia, including delivery
  through the local network.
A decision already in the CSV is not read again.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (what was read before is kept).
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from fetch_household_energy import BGN_PER_EUR, LIST_URL, SITE, ReadError, clean, effective, get, iso, pdf_text  # noqa: E402

CSV_PATH = ROOT / "data" / "gas" / "kevr.csv"
META_PATH = ROOT / "data" / "gas" / "kevr.json"
FIELDS = ["period", "bulgargaz", "home", "decision", "decision_date", "url"]
FIRST_YEAR = 2023
RANGE = (5.0, 250.0)       # EUR per MWh
MARKUP = (3.0, 45.0)       # home price minus the Bulgargaz price: delivery and the supplier's margin
MAX_CHANGE = 0.6           # a larger move in one month is flagged


def decisions(page: str) -> list[dict]:
    """Decisions on the Bulgargaz price for one month, from one of KEVR's yearly lists."""
    out = []
    for href, inner in re.findall(r'<a[^>]+href="([^"]*uploads/reshenia/[^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.S):
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()
        m = re.match(r"Решение № Ц\s*[-–]\s*(\d+) от (\d{1,2}\.\d{1,2}\.\d{4})", title)
        if m and re.search(r"Булгаргаз.{0,12}на цена за месец", title):
            out.append({"decision": f"Ц-{m[1]}", "date": iso(m[2]),
                        "url": href if href.startswith("http") else SITE + href.lstrip("/")})
    return out


def num(s: str) -> float:
    return float(s.replace(",", "."))


def parse(text: str) -> dict:
    """{'period', 'bulgargaz', 'home'} from the text of one decision."""
    t = clean(text)
    start = effective(t)
    m = re.search(r"общественият доставчик продава природен газ.{0,250}?в размер на (\d+[.,]\d\d) (евро|лв\.)/MWh"
                  r"(?: или (\d+[.,]\d\d) евро/MWh)?", t)
    if not m:
        raise ReadError("No Bulgargaz price.")
    in_euro = m[2] == "евро"
    supply = num(m[1]) if in_euro else num(m[3]) if m[3] else num(m[1]) / BGN_PER_EUR
    row = re.search(r'Овергаз Мрежи["“”]? АД(.{0,400}?)до 5\d MWh', t)
    vals = [num(v) for v in re.findall(r"(?<![\d.,])\d{2,3}[.,]\d\d(?!\d)", row[1])] if row else []
    if len(vals) == 2 and abs(max(vals) / min(vals) - BGN_PER_EUR) < 0.002:
        home = min(vals)                                  # both currencies are given
    elif len(vals) == 1:
        home = vals[0] if in_euro else vals[0] / BGN_PER_EUR
    else:
        raise ReadError(f"Expected one price for homes, found {vals}.")
    for v in (supply, home):
        if not RANGE[0] <= v <= RANGE[1]:
            raise ReadError(f"{v:.2f} is outside {RANGE}.")
    if not MARKUP[0] <= home - supply <= MARKUP[1]:
        raise ReadError(f"Home price {home:.2f} does not fit the Bulgargaz price {supply:.2f}.")
    return {"period": start[:7], "bulgargaz": supply, "home": home}


def read_rows() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return [{**r, "bulgargaz": float(r["bulgargaz"]), "home": float(r["home"])} for r in csv.DictReader(f)]


def add(rows: dict[str, dict], new: dict) -> None:
    """Keep the newest decision for each month; flag a jump against the month before."""
    y, m = int(new["period"][:4]), int(new["period"][5:])
    prev = rows.get(f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}")
    if prev and abs(new["bulgargaz"] / prev["bulgargaz"] - 1) > MAX_CHANGE:
        raise ReadError(f"{new['period']}: changed from {prev['bulgargaz']:.2f} to {new['bulgargaz']:.2f}.")
    old = rows.get(new["period"])
    if not old or old["decision_date"] <= new["decision_date"]:
        rows[new["period"]] = new


def main(today: date | None = None) -> int:
    today = today or datetime.now(timezone.utc).date()
    rows = {r["period"]: r for r in read_rows()}
    done = {(r["decision"], r["decision_date"]) for r in rows.values()}
    first = int(max(rows)[:4]) - 1 if rows else FIRST_YEAR
    found = []
    for y in range(max(first, FIRST_YEAR), today.year + 1):
        try:
            found += decisions(get(LIST_URL.format(y)).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if not (e.code == 404 and y == today.year):   # January: the new year's list may not exist yet
                print(f"KEVR FETCH FAILED: {e}", file=sys.stderr)
                return 1
        except Exception as e:  # noqa: BLE001
            print(f"KEVR FETCH FAILED: {e}", file=sys.stderr)
            return 1
    if not found:
        print("KEVR: no monthly gas decisions on the yearly lists; has the page changed?", file=sys.stderr)
        return 2
    code = 0
    for d in sorted(found, key=lambda d: d["date"]):
        if (d["decision"], d["date"]) in done:
            continue
        try:
            new = parse(pdf_text(get(d["url"])))
            add(rows, {**new, "decision": d["decision"], "decision_date": d["date"], "url": d["url"]})
            print(f"KEVR {d['decision']} of {d['date']}: {new['period']}, {new['bulgargaz']:.2f} and {new['home']:.2f} EUR/MWh")
        except ReadError as e:
            print(f"KEVR VALIDATION FAILED for {d['decision']} ({d['url']}): {e}", file=sys.stderr)
            code = 2
        except Exception as e:  # noqa: BLE001
            print(f"KEVR FETCH FAILED for {d['decision']}: {e}", file=sys.stderr)
            code = max(code, 1)
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for p in sorted(rows):
            w.writerow({**rows[p], "bulgargaz": f"{rows[p]['bulgargaz']:.2f}", "home": f"{rows[p]['home']:.2f}"})
    META_PATH.write_text(json.dumps({"institution": "Energy and Water Regulatory Commission (KEVR)",
                                     "retrieved": today.isoformat()}, indent=2) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
