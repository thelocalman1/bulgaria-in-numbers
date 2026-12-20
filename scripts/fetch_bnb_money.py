"""Fetch interest rates, bank lending and gross external debt from the Bulgarian National Bank.

Sources (BNB, bnb.bg, Excel files in bnb_download, monthly):
1. s_ir_all_tables_en.xlsx, interest rate statistics on new business (annual effective rates):
   - LOAN_NBF_HH: households, consumer loans (column 1) and loans for house purchase (column 9),
     loans in euros. Since the euro changeover the BNB shows the former lev and euro loans
     together in euros, back to 2007.
   - LOAN_NBF_NFC: non-financial corporations, all new loans in euros (column 1).
   - TIME_NBO_HH: households, new time deposits up to one year in euros (column 1).
   Monthly volumes of new consumer and housing loans (columns 27 and 35) come from the same sheet.
2. s_cred_ms_en.xlsx: loans outstanding to non-financial corporations, to households, of which
   consumer loans and loans for house purchase, EUR thousand, end of month.
3. s_ged_stock_sec_m_n_en.xlsx: gross external debt by sector, EUR million, end of month since
   2015. Since January 2026 the central bank row includes "intra-Eurosystem technical"
   liabilities (TARGET balances of a euro area member), stored separately so the page can show
   the debt with and without them.
4. s_ged_total_m_n_en.xlsx: the same debt as a share of GDP for the latest months (BNB's own %).

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "bnb-money"
RATES_CSV = DATA_DIR / "interest_rates.csv"
LOANS_CSV = DATA_DIR / "loans_outstanding.csv"
DEBT_CSV = DATA_DIR / "external_debt.csv"
DEBT_GDP_CSV = DATA_DIR / "external_debt_gdp.csv"
RESERVES_CSV = DATA_DIR / "reserves.csv"
META_PATH = DATA_DIR / "meta.json"

BNB = "https://www.bnb.bg"
DL = BNB + "/bnbweb/groups/public/documents/bnb_download/"
FILES = {"rates": "s_ir_all_tables_en.xlsx", "loans": "s_cred_ms_en.xlsx",
         "debt": "s_ged_stock_sec_m_n_en.xlsx", "debt_gdp": "s_ged_total_m_n_en.xlsx"}
PAGES = {"rates": BNB + "/Statistics/StMonetaryInterestRate/StInterestRate/StIRInterestRate/index.htm",
         "loans": BNB + "/Statistics/StMonetaryInterestRate/StMonetaryStatistics/index.htm",
         "debt": BNB + "/Statistics/StExternalSector/StGrossExternalDebt/index.htm",
         "reserves": BNB + "/Statistics/StExternalSector/StTemplateInternationalReserves/index.htm"}
# Part I of the reserves template (pageId 273) is only served as an HTML report for the newest
# month, so each month is added to reserves.csv as it appears.
RESERVES_PAGE_ID = "273"
RESERVE_ITEMS = {"total": "A. Официални резервни активи", "fx": "(1) Резерви в чуждестранна валута",
                 "imf_position": "(2) резервна позиция при МВФ", "sdr": "(3) СПТ", "gold": "(4) злато"}
RESERVE_FIELDS = ["period"] + list(RESERVE_ITEMS)
RESERVES_RANGE = (1_000.0, 80_000.0)  # EUR million

# field -> (sheet, column, header text that must be above the column)
RATE_COLS = {
    "consumer": ("LOAN_NBF_HH", 1, "Consumer loans"),
    "housing": ("LOAN_NBF_HH", 9, "Loans for house purchases"),
    "business": ("LOAN_NBF_NFC", 1, "in EUR"),
    "deposits": ("TIME_NBO_HH", 1, "in EUR"),
    "consumer_volume": ("LOAN_NBF_HH", 27, "Consumer loans"),
    "housing_volume": ("LOAN_NBF_HH", 35, "Loans for house purchases"),
}
RATE_FIELDS = ["period"] + list(RATE_COLS)
LOAN_ROWS = {"companies": "LOANS TO NON-FINANCIAL CORPORATIONS", "households": "LOANS TO HOUSEHOLDS AND NPISHs",
             "consumer": "Consumer loans", "housing": "Loans for house purchase"}
LOAN_FIELDS = ["period"] + list(LOAN_ROWS)
DEBT_ROWS = {"total": "GROSS EXTERNAL DEBT", "government": "I. General Government", "central_bank": "II. Central Bank",
             "eurosystem": 'o.w.: Intra-Eurosystem', "banks": "III. Other MFIs", "other_sectors": "IV. Other sectors",
             "intercompany": "V. Direct investment"}
DEBT_FIELDS = ["period"] + list(DEBT_ROWS)
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}

RATE_RANGE = (0.0, 30.0)         # % a year
MAX_RATE_JUMP = 3.0              # points between months for the headline rates
MAX_LOAN_JUMP = 0.06             # 6% change in loans outstanding in one month
DEBT_RANGE = (10_000.0, 200_000.0)  # EUR million
MAX_STALENESS_DAYS = 120


class ValidationError(Exception):
    pass


def download(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def excel_month(v) -> str | None:
    """Excel date serial (end of month) -> 'YYYY-MM'."""
    if isinstance(v, (int, float)) and 20000 < v < 80000:
        return (date(1899, 12, 30) + timedelta(days=int(v))).strftime("%Y-%m")
    return None


def num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def parse_rates(book: dict[str, list[list]]) -> list[dict]:
    by = {}
    for field, (sheet, col, must) in RATE_COLS.items():
        rows = book.get(sheet)
        if rows is None:
            raise ValidationError(f"Sheet {sheet} missing from {FILES['rates']}.")
        head = " ".join(str(r[c]) for r in rows[:7] for c in range(min(len(r), col + 1)) if c <= col and r[c])
        if must not in head:
            raise ValidationError(f"{sheet} column {col}: header '{must}' not found; the table layout changed.")
        for r in rows:
            p = excel_month(r[0]) if r else None
            if p and len(r) > col:
                v = num(r[col])
                # 0 means no business in that month, not a 0% rate.
                by.setdefault(p, {"period": p, **{f: "" for f in RATE_COLS}})[field] = round(v, 2) if v else ""
    # Loan rates start in January 2007; deposits go back to 2000.
    return [by[p] for p in sorted(by) if p >= "2007-01"]


def parse_loans(rows: list[list]) -> list[dict]:
    hdr = next((r for r in rows if r and str(r[0]).startswith("EUR'000")), None)
    if hdr is None:
        raise ValidationError("Loans table: no EUR'000 header row.")
    periods = [excel_month(c) for c in hdr]
    found = {}
    for field, label in LOAN_ROWS.items():
        r = next((r for r in rows if r and str(r[0]).strip() == label), None)
        if r is None:
            raise ValidationError(f"Loans table: row '{label}' missing.")
        found[field] = r
    out = []
    for j, p in enumerate(periods):
        if not p:
            continue
        row = {"period": p}
        for field, r in found.items():
            v = num(r[j]) if j < len(r) else None
            row[field] = round(v / 1000, 1) if v else ""   # EUR million
        if all(row[f] for f in LOAN_ROWS):
            out.append(row)
    return out


def ged_period(label: str) -> str | None:
    m = re.fullmatch(r"([IVX]+)\.(\d{4})", str(label).strip())
    return f"{m[2]}-{ROMAN[m[1]]:02d}" if m and m[1] in ROMAN else None


def parse_debt(rows: list[list]) -> list[dict]:
    hdr = next((r for r in rows if r and "mln" in str(r[0]).lower()), None)
    if hdr is None:
        raise ValidationError("External debt table: header row missing.")
    periods = [ged_period(c) for c in hdr]
    found = {}
    for field, label in DEBT_ROWS.items():
        r = next((r for r in rows if r and str(r[0]).strip().startswith(label)), None)
        if r is None:
            raise ValidationError(f"External debt table: row '{label}' missing.")
        found[field] = r
    out = []
    for j, p in enumerate(periods):
        if not p:
            continue
        row = {"period": p}
        for field, r in found.items():
            v = num(r[j]) if j < len(r) else None
            row[field] = round(v, 1) if v is not None else ""
        if row["total"] != "":
            out.append(row)
    return out


def parse_debt_gdp(rows: list[list]) -> list[dict]:
    """The comparison table: header row with months like 'IX.2026' every second column,
    the next column holds % of GDP; the total row starts with GROSS EXTERNAL DEBT."""
    hdr = next((r for r in rows if r and any(ged_period(c) for c in r)), None)
    tot = next((r for r in rows if r and str(r[0]).startswith("GROSS EXTERNAL DEBT (")), None)
    if hdr is None or tot is None:
        raise ValidationError("External debt % of GDP table: layout changed.")
    out = []
    for j, c in enumerate(hdr):
        p = ged_period(c)
        if p and j + 1 < len(tot) and num(tot[j + 1]) is not None:
            out.append({"period": p, "pct_gdp": round(num(tot[j + 1]), 1)})
    return out


def reserves_link(page_html: str) -> str:
    for href in re.findall(r'href="(\?FILTERSANDVALUES[^"]+)"', page_html):
        h = html.unescape(href)
        if f"pageId={RESERVES_PAGE_ID}&" in h and "finalReportsID" in h:
            return h
    raise ValidationError("No link to Part I of the reserves template; the BNB page changed.")


def parse_reserves(report_html: str) -> dict:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", report_html, flags=re.S)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", t))
    cells = [c.strip() for c in t.split("|") if c.strip()]
    period = next((re.search(r"(\d{4}-\d{2})", c)[1] for c in cells if c.startswith("Отчетен период")), None)
    if not period:
        raise ValidationError("Reserves report: no reporting period.")
    row = {"period": period}
    for field, label in RESERVE_ITEMS.items():
        i = next((i for i, c in enumerate(cells) if c.startswith(label)), None)
        if i is None:
            raise ValidationError(f"Reserves report: '{label}' missing.")
        # The value is the next cell with a decimal point (a footnote number may come first).
        v = next((float(c) for c in cells[i + 1:i + 4] if re.fullmatch(r"-?\d+\.\d+", c)), None)
        if v is None:
            raise ValidationError(f"Reserves report: no value after '{label}'.")
        row[field] = v
    if not RESERVES_RANGE[0] <= row["total"] <= RESERVES_RANGE[1]:
        raise ValidationError(f"Reserves outside {RESERVES_RANGE}: {row}.")
    return row


def validate(rates: list[dict], loans: list[dict], debt: list[dict], today: date) -> None:
    for name, rows in (("rates", rates), ("loans", loans), ("debt", debt)):
        y, m = map(int, rows[-1]["period"].split("-"))
        if (today - date(y, m, 1)).days > MAX_STALENESS_DAYS:
            raise ValidationError(f"Newest {name} month {rows[-1]['period']} is too old.")
    prev = None
    for r in rates:
        for f in ("consumer", "housing", "business", "deposits"):
            if r[f] != "" and not RATE_RANGE[0] <= r[f] <= RATE_RANGE[1]:
                raise ValidationError(f"Rate outside {RATE_RANGE}: {r}.")
        if prev and r["period"] >= "2015-01":
            for f in ("consumer", "housing"):
                if r[f] and prev[f] and abs(r[f] - prev[f]) > MAX_RATE_JUMP:
                    raise ValidationError(f"{f} rate moved more than {MAX_RATE_JUMP} points: {prev} -> {r}.")
        prev = r
    recent = loans[-25:]   # the 2007 credit boom grew faster; check the last two years
    for a, b in zip(recent, recent[1:]):
        for f in LOAN_ROWS:
            if abs(b[f] / a[f] - 1) > MAX_LOAN_JUMP:
                raise ValidationError(f"Loans {f} moved more than {MAX_LOAN_JUMP:.0%} in a month: {a} -> {b}.")
    for r in debt:
        if not DEBT_RANGE[0] <= r["total"] <= DEBT_RANGE[1]:
            raise ValidationError(f"External debt outside {DEBT_RANGE}: {r}.")
        parts = sum(r[k] or 0 for k in ("government", "central_bank", "banks", "other_sectors", "intercompany"))
        if abs(parts - r["total"]) > 1.0:
            raise ValidationError(f"External debt sectors add up to {parts:.1f}, not {r['total']}: {r['period']}.")


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        books = {k: read_workbook(download(DL + f)) for k, f in FILES.items()}
        res_page = download(PAGES["reserves"]).decode("utf-8", "replace")
        res_html = download(PAGES["reserves"] + reserves_link(res_page)).decode("utf-8", "replace")
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        rates = parse_rates(books["rates"])
        loans = parse_loans(next(iter(books["loans"].values())))
        debt = parse_debt(next(iter(books["debt"].values())))
        debt_gdp = parse_debt_gdp(next(iter(books["debt_gdp"].values())))
        reserves = parse_reserves(res_html)
        validate(rates, loans, debt, now.date())
    except (ValidationError, KeyError, ValueError, IndexError, ZeroDivisionError, TypeError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write(RATES_CSV, rates, RATE_FIELDS)
    write(LOANS_CSV, loans, LOAN_FIELDS)
    write(DEBT_CSV, debt, DEBT_FIELDS)
    old = {r["period"]: r for r in csv.DictReader(DEBT_GDP_CSV.open())} if DEBT_GDP_CSV.exists() else {}
    for r in debt_gdp:   # the BNB table shows only four months; keep the ones we saw before
        old[r["period"]] = r
    write(DEBT_GDP_CSV, [old[p] for p in sorted(old)], ["period", "pct_gdp"])
    kept = {r["period"]: r for r in csv.DictReader(RESERVES_CSV.open())} if RESERVES_CSV.exists() else {}
    kept[reserves["period"]] = reserves
    write(RESERVES_CSV, [kept[p] for p in sorted(kept)], RESERVE_FIELDS)
    meta = {"institution": "Bulgarian National Bank (BNB)", "retrieved": now.strftime("%Y-%m-%d"),
            "files": {k: DL + f for k, f in FILES.items()}, "pages": PAGES,
            "latest": {"rates": rates[-1]["period"], "loans": loans[-1]["period"], "debt": debt[-1]["period"],
                       "reserves": reserves["period"]}}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    r, lo, d = rates[-1], loans[-1], debt[-1]
    print(f"Rates {r['period']}: consumer {r['consumer']}%, housing {r['housing']}%, business {r['business']}%, "
          f"deposits {r['deposits']}%. Loans {lo['period']}: households EUR {lo['households']} mn. "
          f"External debt {d['period']}: EUR {d['total']} mn ({debt_gdp[-1]['pct_gdp']}% of GDP). "
          f"Reserves {reserves['period']}: EUR {reserves['total']} mn.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
