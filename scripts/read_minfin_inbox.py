"""Read Ministry of Finance budget bulletins that were dropped into inbox/minfin/.

minfin.bg turns away automatic downloads (a bot check, tested from GitHub Actions on
Dec 20, 2026), so the monthly bulletin "Изпълнение на държавния бюджет и основните показатели
по консолидираната фискална програма" is uploaded by hand: on github.com, open inbox/minfin/,
choose "Add file" > "Upload files", drop the PDF and commit. The next run of the daily workflow
reads it, stores the figures in data/minfin/budget_monthly.csv, moves the PDF to
data/minfin/bulletins/BULETIN_<year>-<month>.pdf (served on the site as the archived copy)
and empties the inbox.

The figures are year-to-date cash data for the consolidated fiscal programme (КФП: the state
budget, municipalities, social security funds and the other budgets in it), in EUR million.

A file that cannot be read, or whose figures do not add up, stays in the inbox and the step
fails, so the pipeline alert issue says so. Exit codes: 0 = OK or nothing to do, 2 = a file
could not be read.
"""
from __future__ import annotations

import csv
import hashlib
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

INBOX = ROOT / "inbox" / "minfin"
DATA_DIR = ROOT / "data" / "minfin"
FILES_DIR = DATA_DIR / "bulletins"
CSV_PATH = DATA_DIR / "budget_monthly.csv"
MONTHS = {"ЯНУАРИ": 1, "ФЕВРУАРИ": 2, "МАРТ": 3, "АПРИЛ": 4, "МАЙ": 5, "ЮНИ": 6, "ЮЛИ": 7,
          "АВГУСТ": 8, "СЕПТЕМВРИ": 9, "ОКТОМВРИ": 10, "НОЕМВРИ": 11, "ДЕКЕМВРИ": 12}
NUM = r"(-?\d{1,3}(?:[ \u00a0\u202f]\d{3})*(?:,\d+)?)"
FIELDS = ["period", "revenue", "revenue_plan_pct", "revenue_growth_pct", "tax_revenue", "nontax_revenue",
          "grants", "expenditure", "expenditure_plan_pct", "expenditure_prev_year", "interest", "capital",
          "balance", "balance_pct_gdp", "fiscal_reserve", "fiscal_reserve_date", "pensions_benefits",
          "file", "sha256", "published", "read"]
TOLERANCE = 1.5   # EUR million; MinFin rounds each figure to 0.1
REVENUE_RANGE = (1_000.0, 80_000.0)   # year to date, EUR million


class ReadError(Exception):
    pass


def num(s: str) -> float:
    return float(re.sub(r"[ \u00a0\u202f]", "", s).replace(",", "."))


def pdf_text(path: Path) -> str:
    out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, check=True)
    return re.sub(r"\s+", " ", out.stdout.decode("utf-8", "replace"))


def pdf_created(path: Path) -> str:
    """The PDF's creation date (YYYY-MM-DD), used as the publication date."""
    try:
        info = subprocess.run(["pdfinfo", "-isodates", str(path)], capture_output=True, check=True).stdout.decode()
        m = re.search(r"CreationDate:\s+(\d{4}-\d{2}-\d{2})", info)
        return m[1] if m else ""
    except (OSError, subprocess.CalledProcessError):
        return ""


def find(pattern: str, text: str, what: str, group: int = 1) -> str:
    m = re.search(pattern, text)
    if not m:
        raise ReadError(f"Could not find {what}.")
    return m[group]


def parse(text: str) -> dict:
    m = re.search(r"МЕСЕЦ (\w+) (\d{4})", text)
    if not m or m[1].upper() not in MONTHS:
        raise ReadError("Not a budget execution bulletin: no 'МЕСЕЦ <month> <year>' title.")
    r = {"period": f"{m[2]}-{MONTHS[m[1].upper()]:02d}"}
    r["revenue"] = num(find(r"програма \(КФП\) към \S+ \d{4} г\. са в размер на " + NUM + r" млн\. евро", text, "CFP revenue"))
    r["revenue_plan_pct"] = num(find(r"програма \(КФП\) към \S+ \d{4} г\. са в размер на [\d \u00a0,]+ млн\. евро, "
                                     r"което представлява " + NUM + " %", text, "revenue share of plan"))
    g = re.search(r"Постъпленията (нарастват|намаляват) с " + NUM + " %", text)
    r["revenue_growth_pct"] = (num(g[2]) * (1 if g[1] == "нарастват" else -1)) if g else ""
    r["tax_revenue"] = num(find(r"Данъчните постъпления \(вкл\. приходите от осигурителни вноски\) са в размер на "
                                + NUM, text, "tax revenue"))
    r["nontax_revenue"] = num(find(r"Неданъчните приходи са в размер на " + NUM, text, "non-tax revenue"))
    r["grants"] = num(find(r"Приходите от помощи и дарения \([^)]*\) са в размер на " + NUM, text, "grants"))
    r["expenditure"] = num(find(r"Разходите по КФП \(вкл\. вноската [^)]*\) към \S+ \d{4} г\. възлизат на " + NUM,
                                text, "CFP expenditure"))
    r["expenditure_plan_pct"] = num(find(r"Разходите по КФП \(вкл\. вноската [^)]*\) към \S+ \d{4} г\. възлизат на "
                                         r"[\d \u00a0,]+ млн\. евро, което е " + NUM + " %", text, "spending share of plan"))
    p = re.search(r"разходите по КФП към \S+ \d{4} г\. бяха в размер на " + NUM, text)
    r["expenditure_prev_year"] = num(p[1]) if p else ""
    r["interest"] = num(find(r"Лихвените плащания са в размер на " + NUM, text, "interest"))
    r["capital"] = num(find(r"Капиталовите разходи \(вкл\. нетния прираст на държавния резерв\) възлизат на " + NUM,
                            text, "capital spending"))
    b = re.search(r"Бюджетното салдо по консолидираната фискална програма към \S+ \d{4} г\. е "
                  r"(отрицателно|положително) в размер на " + NUM + r" млн\. евро \(" + NUM + r" % от прогнозния БВП\)", text)
    if not b:
        raise ReadError("Could not find the budget balance.")
    sign = -1 if b[1] == "отрицателно" else 1
    r["balance"], r["balance_pct_gdp"] = sign * num(b[2]), sign * num(b[3])
    f = re.search(r"Размерът на фискалния резерв към (\d\d)\.(\d\d)\.(\d{4}) г\. е " + NUM, text)
    r["fiscal_reserve"] = num(f[4]) if f else ""
    r["fiscal_reserve_date"] = f"{f[3]}-{f[2]}-{f[1]}" if f else ""
    s = re.search(r"пенсии, помощи и обезщетения по КСО в размер на " + NUM, text)
    r["pensions_benefits"] = num(s[1]) if s else ""
    return r


def check(r: dict) -> None:
    if not REVENUE_RANGE[0] <= r["revenue"] <= REVENUE_RANGE[1]:
        raise ReadError(f"Revenue {r['revenue']} outside {REVENUE_RANGE}.")
    if abs(r["revenue"] - r["expenditure"] - r["balance"]) > TOLERANCE:
        raise ReadError(f"Revenue {r['revenue']} minus spending {r['expenditure']} is not the balance {r['balance']}.")
    parts = r["tax_revenue"] + r["nontax_revenue"] + r["grants"]
    if abs(parts - r["revenue"]) > TOLERANCE:
        raise ReadError(f"Tax, non-tax and grants add up to {parts:.1f}, not revenue {r['revenue']}.")
    if not -15 <= r["balance_pct_gdp"] <= 10:
        raise ReadError(f"Balance {r['balance_pct_gdp']}% of GDP looks wrong.")


def load() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save(rows: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda x: x["period"])
    with CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for x in rows:
            w.writerow({k: (f"{x[k]:g}" if isinstance(x.get(k), float) else x.get(k, "")) for k in FIELDS})


def main() -> int:
    files = sorted(p for p in INBOX.glob("*") if p.is_file() and p.suffix.lower() == ".pdf") if INBOX.exists() else []
    if not files:
        print("MinFin inbox is empty.")
        return 0
    rows = {x["period"]: x for x in load()}
    failed = []
    for path in files:
        try:
            r = parse(pdf_text(path))
            check(r)
        except (ReadError, ValueError, subprocess.CalledProcessError) as e:
            print(f"::error::Could not read {path.name}: {e} The file stays in inbox/minfin/.")
            failed.append(path.name)
            continue
        FILES_DIR.mkdir(parents=True, exist_ok=True)
        dest = FILES_DIR / f"BULETIN_{r['period']}.pdf"
        r.update({"file": dest.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "published": pdf_created(path), "read": datetime.now(timezone.utc).strftime("%Y-%m-%d")})
        old = rows.get(r["period"])
        if old and old.get("sha256") == r["sha256"]:
            print(f"{path.name}: {r['period']} already stored, same file.")
        elif old:
            print(f"{path.name}: {r['period']} replaces the stored bulletin (revised or reissued).")
        shutil.move(str(path), dest)
        rows[r["period"]] = r
        print(f"{dest.name}: revenue {r['revenue']:,.1f}, spending {r['expenditure']:,.1f}, "
              f"balance {r['balance']:,.1f} EUR million ({r['balance_pct_gdp']}% of GDP).")
    save(list(rows.values()))
    if failed:
        print(f"READ FAILED: {', '.join(failed)}", file=sys.stderr)
        return 2
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
