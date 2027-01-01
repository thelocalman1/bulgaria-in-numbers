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

The same inbox takes the monthly consolidated fiscal programme table, "Данни по
консолидираната фискална програма (месечни)" (an Excel 97 .xls file, "Информация за изпълнението
на консолидирана фискална програма - национален бюджет и европейски средства"). It splits
spending by kind (staff, social payments, capital ...) and shows the part paid from EU funds.
Its figures go to data/minfin/kfp_monthly.csv and the file to data/minfin/kfp/KFP_<year>-<month>.xls.
Reading .xls needs the xlrd package (installed by the workflow step).

It also takes the monthly bulletin "Дълг и гаранции на подсектор „Централно управление“"
(PDF): the debt of the central government subsector at the end of each month, domestic and
external, and as a share of GDP. Its table repeats the last few quarter ends and months, with
revisions marked "*", so every date in it is stored and a newer bulletin overwrites older values.
Figures go to data/minfin/debt_monthly.csv and the file to data/minfin/debt/DEBT_<year>-<month>.pdf.

The budget bulletin's table 1 (the state budget alone: each tax, and the amount planned for the
year) and the make-up of the fiscal reserve go to data/minfin/state_budget_monthly.csv.

Three more files on the same web pages are recognized and put away in data/minfin/extra/ without
being read: the state budget table and the fiscal reserve table (.xls, .xlsx), whose figures the
bulletin already holds, and the treasury's daily cash flow forecast, which is not a final figure.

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
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

INBOX = ROOT / "inbox" / "minfin"
DATA_DIR = ROOT / "data" / "minfin"
FILES_DIR = DATA_DIR / "bulletins"
CSV_PATH = DATA_DIR / "budget_monthly.csv"
KFP_DIR = DATA_DIR / "kfp"
KFP_CSV = DATA_DIR / "kfp_monthly.csv"
# Row label at the start of column A -> field. Columns: B = total, C = national budget, D = EU funds.
KFP_ROWS = [("I. Приходи, помощи и дарения", "revenue"), ("Данъчни приходи", "tax_revenue"),
            ("Неданъчни приходи", "nontax_revenue"), ("Помощи", "grants"), ("ІІ. Разходи", "expenditure"),
            ("Персонал", "staff"), ("Издръжка", "running_costs"), ("Лихви", "interest"),
            ("Социални разходи", "social"), ("Субсидии", "subsidies"),
            ("Предоставени текущи и капиталови трансфери за чужбина", "transfers_abroad"),
            ("Капиталови разходи", "capital"), ("Прираст на държавния резерв", "state_reserve"),
            ("ІІІ. Трансфери-нето", "transfers_net"), ("IV.  Вноска в общия бюджет на ЕС", "eu_contribution"),
            ("V. Бюджетно салдо", "balance")]
KFP_FIELDS = (["period"] + [f for _l, f in KFP_ROWS] + ["eu_revenue", "eu_expenditure", "eu_balance",
              "file", "sha256", "read"])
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


def _norm(s: str) -> str:
    """Latin and Cyrillic look-alikes (I/І) and spacing differ between rows; compare loosely."""
    return re.sub(r"\s+", " ", str(s)).replace("І", "I").strip()


def parse_kfp(path: Path) -> dict:
    import xlrd  # only needed for this file type
    sh = xlrd.open_workbook(str(path)).sheet_by_index(0)
    rows = [[c.value for c in sh.row(i)] for i in range(sh.nrows)]
    head = " ".join(_norm(c) for r in rows[:6] for c in r if c)
    if "КОНСОЛИДИРАНА ФИСКАЛНА ПРОГРАМА" not in head.upper():
        raise ReadError("Not a consolidated fiscal programme table.")
    m = re.search(r"КЪМ (\d\d)\.(\d\d)\.(\d{4})", head.upper())
    if not m:
        raise ReadError("No 'към DD.MM.YYYY' date in the title.")
    out = {"period": f"{m[3]}-{m[2]}"}
    for label, field in KFP_ROWS:
        row = next((r for r in rows if r and _norm(r[0]).startswith(_norm(label))), None)
        if row is None or not isinstance(row[1], float):
            raise ReadError(f"Row '{label}' not found.")
        out[field] = round(row[1], 1)
        if field == "revenue":
            out["eu_revenue"] = round(row[3], 1)
        elif field == "expenditure":
            out["eu_expenditure"] = round(row[3], 1)
        elif field == "balance":
            out["eu_balance"] = round(row[3], 1)
    return out


def check_kfp(r: dict) -> None:
    if not REVENUE_RANGE[0] <= r["revenue"] <= REVENUE_RANGE[1]:
        raise ReadError(f"Revenue {r['revenue']} outside {REVENUE_RANGE}.")
    calc = r["revenue"] - r["expenditure"] + r["transfers_net"] - r["eu_contribution"]
    if abs(calc - r["balance"]) > TOLERANCE:
        raise ReadError(f"Revenue minus spending, transfers and EU contribution is {calc:.1f}, not {r['balance']}.")
    parts = sum(r[k] for k in ("staff", "running_costs", "interest", "social", "subsidies",
                               "transfers_abroad", "capital", "state_reserve"))
    if abs(parts - r["expenditure"]) > TOLERANCE:
        raise ReadError(f"Spending items add up to {parts:.1f}, not {r['expenditure']}.")


STATE_CSV = DATA_DIR / "state_budget_monthly.csv"
STATE_ROWS = {"Данъчни приходи": "taxes", "Корпоративни данъци": "corporate", "ДДФЛ": "income", "ДДС": "vat",
              "Акцизи": "excise", "Данък в/у застрахователните премии": "insurance",
              "Мита и митнически такси": "customs", "Други данъци": "other"}
STATE_FIELDS = (["period"] + list(STATE_ROWS.values()) + [f"{f}_plan" for f in STATE_ROWS.values()]
                + ["reserve_deposits", "reserve_eu_claims", "file", "read"])


def parse_state(layout: str, flat: str) -> dict:
    """Table 1 of the budget bulletin (the state budget alone) and the parts of the fiscal reserve."""
    lines = layout.splitlines()
    i = next((k for k, ln in enumerate(lines) if re.match(r"\s*Таблица\d?\s*№\s*1\b", ln)), None)
    if i is None:
        raise ReadError("Table 1 (state budget) not found.")
    r = {}
    for ln in lines[i + 1:i + 30]:
        cells = re.split(r"\s{2,}", ln.strip())
        field = STATE_ROWS.get(cells[0].lstrip("- "))
        if field and field not in r and len(cells) >= 3:
            r[f"{field}_plan"], r[field] = num(cells[1]), num(cells[2])
    missing = [f for f in STATE_ROWS.values() if f not in r]
    if missing:
        raise ReadError(f"Table 1 (state budget) has no row for {', '.join(missing)}.")
    for suffix in ("", "_plan"):
        parts = sum(r[f + suffix] for f in STATE_ROWS.values() if f != "taxes")
        if abs(parts - r["taxes" + suffix]) > TOLERANCE:
            raise ReadError(f"State budget taxes add up to {parts:.1f}, not {r['taxes' + suffix]}.")
    m = re.search(r"Размерът на фискалния резерв към \S+ г\. е " + NUM + r" млн\. евро, в т\. ?ч\. " + NUM
                  + r" млн\. евро депозити .{0,60}? и " + NUM + r" млн\. евро вземания", flat)
    if m:
        if abs(num(m[2]) + num(m[3]) - num(m[1])) > TOLERANCE:
            raise ReadError("The two parts of the fiscal reserve do not add up to its total.")
        r["reserve_deposits"], r["reserve_eu_claims"] = num(m[2]), num(m[3])
    return r


def load_state() -> list[dict]:
    if not STATE_CSV.exists():
        return []
    with STATE_CSV.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_state(rows: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with STATE_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=STATE_FIELDS)
        w.writeheader()
        for x in sorted(rows, key=lambda x: x["period"]):
            w.writerow({k: (f"{x[k]:.10g}" if isinstance(x.get(k), float) else x.get(k, "")) for k in STATE_FIELDS})


EXTRA_DIR = DATA_DIR / "extra"


def sheet_text(path: Path) -> str:
    """All the words in an Excel file, in capitals. Needs no package for .xlsx."""
    if path.suffix.lower() == ".xlsx":
        with zipfile.ZipFile(path) as z:
            xml = " ".join(z.read(n).decode("utf-8", "replace") for n in z.namelist()
                           if n == "xl/sharedStrings.xml" or n.startswith("xl/worksheets/sheet"))
        text = re.sub(r"<[^>]+>", " ", xml)
    else:
        import xlrd
        sh = xlrd.open_workbook(str(path)).sheet_by_index(0)
        text = " ".join(str(c.value) for i in range(sh.nrows) for c in sh.row(i))
    return re.sub(r"\s+", " ", text).upper()


def extra_name(text: str) -> str | None:
    """Archive name for a known table the site does not read, or None."""
    day = re.search(r"КЪМ \d\d\.(\d\d)\.(\d{4})", text)
    if "ИЗПЪЛНЕНИЕТО НА ДЪРЖАВНИЯ БЮДЖЕТ" in text and day:
        return f"STATE_BUDGET_{day[2]}-{day[1]}"
    if "ФИСКАЛЕН РЕЗЕРВ" in text and day:
        return f"FISCAL_RESERVE_{day[2]}-{day[1]}"
    month = re.search(r"(" + "|".join(MONTHS) + r") (\d{4})", text)
    # The title is letter-spaced ("П Р О Г Н О З А ..."), so compare without spaces.
    if "ПРОГНОЗА" in text.replace(" ", "") and "НЕТНИКАСОВИПОТОЦИ" in text.replace(" ", "") and month:
        return f"CASH_FORECAST_{month[2]}-{MONTHS[month[1]]:02d}"
    return None


def load_kfp() -> list[dict]:
    if not KFP_CSV.exists():
        return []
    with KFP_CSV.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_kfp(rows: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with KFP_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=KFP_FIELDS)
        w.writeheader()
        for x in sorted(rows, key=lambda x: x["period"]):
            w.writerow({k: (f"{x[k]:g}" if isinstance(x.get(k), float) else x.get(k, "")) for k in KFP_FIELDS})


def store(path: Path, r: dict, rows: dict, dest: Path) -> None:
    r.update({"file": dest.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "read": datetime.now(timezone.utc).strftime("%Y-%m-%d")})
    old = rows.get(r["period"])
    if old and old.get("sha256") == r["sha256"]:
        print(f"{path.name}: {r['period']} already stored, same file.")
    elif old:
        print(f"{path.name}: {r['period']} replaces the stored file (revised or reissued).")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), dest)
    rows[r["period"]] = r


DEBT_DIR = DATA_DIR / "debt"
DEBT_CSV = DATA_DIR / "debt_monthly.csv"
DEBT_FIELDS = ["period", "total", "domestic", "external", "pct_gdp", "revised", "guaranteed", "file", "read"]
DEBT_ROWS = {"Вътрешен дълг": "domestic", "Външен дълг": "external", "Общо дълг на подсектор ЦУ": "total",
             "Общо дълг на подсектор ЦУ/БВП, %": "pct_gdp"}
DEBT_RANGE = (5_000.0, 150_000.0)   # EUR million


def pdf_layout(path: Path) -> str:
    return subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(path), "-"], capture_output=True,
                          check=True).stdout.decode("utf-8", "replace")


def parse_debt(layout: str, flat: str) -> tuple[str, list[dict]]:
    """(bulletin month, one row per date in the debt table)."""
    m = re.search(r"МЕСЕЧЕН БЮЛЕТИН\s+(\w+) (\d{4})", flat)
    if not m or m[1].upper() not in MONTHS:
        raise ReadError("No 'МЕСЕЧЕН БЮЛЕТИН <month> <year>' title.")
    month = f"{m[2]}-{MONTHS[m[1].upper()]:02d}"
    lines = layout.splitlines()
    i = next((k for k, ln in enumerate(lines) if re.match(r"\s*Структура(\s+\d\d\.\d\d\.\d{4}){3,}", ln)), None)
    if i is None:
        raise ReadError("Debt table header with dates not found.")
    dates = re.findall(r"(\d\d)\.(\d\d)\.(\d{4})", lines[i])
    periods = [f"{y}-{mo}" for _d, mo, y in dates]
    rows = {p: {"period": p, "revised": ""} for p in periods}
    for ln in lines[i + 1:i + 40]:
        cells = re.split(r"\s{2,}", ln.strip())
        label = cells[0] if cells else ""
        if label in DEBT_ROWS and len(cells) >= len(periods) + 1:
            field = DEBT_ROWS[label]
            for p, c in zip(periods, cells[-len(periods):]):
                rows[p][field] = float(c.replace("*", "").replace(" ", ""))
                if "*" in c and field == "total":
                    rows[p]["revised"] = "1"
    out = [r for r in rows.values() if all(k in r for k in ("total", "domestic", "external", "pct_gdp"))]
    if not out or out[-1]["period"] != month:
        raise ReadError("Debt table rows not found, or the newest column is not the bulletin's month.")
    g = re.search(r"гарантирания дълг на подсектор ЦУ възлиза на (\d[\d .]*\d) млн", flat)
    if g:
        out[-1]["guaranteed"] = float(g[1].replace(" ", ""))
    return month, out


def check_debt(rows: list[dict]) -> None:
    for r in rows:
        if not DEBT_RANGE[0] <= r["total"] <= DEBT_RANGE[1]:
            raise ReadError(f"Debt {r['total']} outside {DEBT_RANGE}.")
        if abs(r["domestic"] + r["external"] - r["total"]) > TOLERANCE:
            raise ReadError(f"Domestic plus external debt is not the total for {r['period']}.")
        if not 5 <= r["pct_gdp"] <= 150:
            raise ReadError(f"Debt {r['pct_gdp']}% of GDP looks wrong.")


def load_debt() -> list[dict]:
    if not DEBT_CSV.exists():
        return []
    with DEBT_CSV.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_debt(rows: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with DEBT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=DEBT_FIELDS)
        w.writeheader()
        for x in sorted(rows, key=lambda x: x["period"]):
            w.writerow({k: (f"{x[k]:g}" if isinstance(x.get(k), float) else x.get(k, "")) for k in DEBT_FIELDS})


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
    files = sorted(p for p in INBOX.glob("*") if p.is_file() and p.suffix.lower() in (".pdf", ".xls", ".xlsx")) if INBOX.exists() else []
    if not files:
        print("MinFin inbox is empty.")
        return 0
    rows = {x["period"]: x for x in load()}
    kfp = {x["period"]: x for x in load_kfp()}
    state = {x["period"]: x for x in load_state()}
    failed = []
    for path in [f for f in files if f.suffix.lower() != ".pdf"]:
        try:
            extra = extra_name(sheet_text(path))
        except Exception:  # noqa: BLE001  (reported below, when the file is read as a КФП table)
            extra = None
        if extra:
            dest = EXTRA_DIR / (extra + path.suffix.lower())
            EXTRA_DIR.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), dest)
            print(f"{path.name}: not needed for the site, kept as data/minfin/extra/{dest.name}.")
            continue
        try:
            r = parse_kfp(path)
            check_kfp(r)
        except Exception as e:  # noqa: BLE001  (xlrd raises its own error types)
            print(f"::error::Could not read {path.name}: {e} The file stays in inbox/minfin/.")
            failed.append(path.name)
            continue
        store(path, r, kfp, KFP_DIR / f"KFP_{r['period']}.xls")
        print(f"KFP {r['period']}: revenue {r['revenue']:,.1f}, spending {r['expenditure']:,.1f}, "
              f"balance {r['balance']:,.1f} EUR million.")
    if kfp:
        save_kfp(list(kfp.values()))
    debt = {x["period"]: x for x in load_debt()}
    for path in [f for f in files if f.suffix.lower() == ".pdf"]:
        try:
            flat = pdf_text(path)
        except subprocess.CalledProcessError as e:
            print(f"::error::Could not read {path.name}: {e} The file stays in inbox/minfin/.")
            failed.append(path.name)
            continue
        if "ДЪЛГ И ГАРАНЦИИ" in flat.upper()[:3000]:
            try:
                month, drows = parse_debt(pdf_layout(path), flat)
                check_debt(drows)
            except (ReadError, ValueError, subprocess.CalledProcessError) as e:
                print(f"::error::Could not read {path.name}: {e} The file stays in inbox/minfin/.")
                failed.append(path.name)
                continue
            dest = DEBT_DIR / f"DEBT_{month}.pdf"
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            for r in drows:
                old = debt.get(r["period"], {})
                keep_g = old.get("guaranteed", "") if "guaranteed" not in r else r["guaranteed"]
                debt[r["period"]] = {**old, **r, "guaranteed": keep_g, "file": dest.name, "read": today}
            DEBT_DIR.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), dest)
            print(f"{dest.name}: central government debt {drows[-1]['total']:,.1f} EUR million, "
                  f"{drows[-1]['pct_gdp']}% of GDP.")
            continue
        try:
            r = parse(flat)
            check(r)
            st = parse_state(pdf_layout(path), flat)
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
        state[r["period"]] = {**st, "period": r["period"], "file": dest.name, "read": r["read"]}
        print(f"{dest.name}: revenue {r['revenue']:,.1f}, spending {r['expenditure']:,.1f}, "
              f"balance {r['balance']:,.1f} EUR million ({r['balance_pct_gdp']}% of GDP).")
    if rows:
        save(list(rows.values()))
    if state:
        save_state(list(state.values()))
    if debt:
        save_debt(list(debt.values()))
    if failed:
        print(f"READ FAILED: {', '.join(failed)}", file=sys.stderr)
        return 2
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
