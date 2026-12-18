"""Fetch Bulgaria's balance of payments, foreign direct investment and foreign trade from the
Bulgarian National Bank (BNB), validate, store.

Sources (all BNB, statistics section "External sector"):
1. Balance of payments, standard presentation, monthly since 2010, file
   01-s_bop_stan_pres_en.xlsx. We keep the current account and its parts (goods, services,
   travel, primary and secondary income), the capital account and direct investment
   liabilities. EUR million. The footnotes name the next release date, which we keep too.
2. Foreign direct investment in Bulgaria (directional principle), BNB statistical database:
   monthly flows by kind of investment, yearly flows by kind, yearly stock by kind and
   yearly stock by investor country. The download links are read from the BNB page each run,
   so a change in BNB's series list does not break the fetch.
3. Foreign trade, main trading partners, monthly exports and imports of goods by country
   (BNB statistical database, from NSI customs and Intrastat data). The database serves the
   last five years; older months we stored before are kept.

The database files are Excel 2003 XML (SpreadsheetML) with Bulgarian labels. Countries are
read from the series codes (ISO country codes), not from the labels.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from xlsx_read import read_workbook  # noqa: E402

DATA_DIR = ROOT / "data" / "trade"
BOP_CSV = DATA_DIR / "balance_of_payments.csv"
FDI_CSV = DATA_DIR / "fdi_monthly.csv"
FDI_YEAR_CSV = DATA_DIR / "fdi_yearly.csv"
FDI_COUNTRY_CSV = DATA_DIR / "fdi_stock_by_country.csv"
TRADE_CSV = DATA_DIR / "trade_partners.csv"
META_PATH = DATA_DIR / "meta.json"

BNB = "https://www.bnb.bg"
DL = BNB + "/bnbweb/groups/public/documents/bnb_download/"
BOP_FILE = "01-s_bop_stan_pres_en.xlsx"
BOP_PAGE = BNB + "/Statistics/StExternalSector/StBalancePayments/StSearchStandard/index.htm"
FDI_PAGE = BNB + "/Statistics/StExternalSector/StDirectInvestments/StDIBulgaria/index.htm"
EXPORTS_PAGE = BNB + "/Statistics/StExternalSector/StForeignTrade/StFTExports/index.htm"
IMPORTS_PAGE = BNB + "/Statistics/StExternalSector/StForeignTrade/StFTImports/index.htm"
PRESS_PAGE = BNB + "/AboutUs/PressOffice/POStatisticalPressReleases/POPRSBalancePayments/index.htm"

# BNB database tables (pageId on the BNB page) we read.
FDI_TABLES = {"monthly": "544", "yearly_flows": "538", "yearly_stock": "545", "stock_by_country": "547"}
EXPORT_TABLE, IMPORT_TABLE = "554", "517"

# Balance of payments rows: our field -> (section row that must come first or None, row label).
BOP_ROWS = {
    "current_account": (None, "Current Account"),
    "goods_exports": (None, "Goods - Credit"),
    "goods_imports": (None, "Goods - Debit"),
    "services_exports": (None, "Services - Credit"),
    "services_imports": (None, "Services - Debit"),
    "travel_exports": ("Services - Credit", "Travel"),
    "travel_imports": ("Services - Debit", "Travel"),
    "primary_income": (None, "Primary income - Net"),
    "secondary_income": (None, "Secondary income - Net"),
    "capital_account": (None, "Capital Account"),
    "di_liabilities": (None, "Direct investment - Liabilities"),
}
BOP_FIELDS = ["period"] + list(BOP_ROWS)
FDI_FIELDS = ["period", "total", "equity", "reinvested", "debt"]
FDI_YEAR_FIELDS = ["year", "flow_total", "flow_equity", "flow_reinvested", "flow_debt",
                   "stock_total", "stock_equity", "stock_debt"]
FDI_COUNTRY_FIELDS = ["year", "code", "value"]
TRADE_FIELDS = ["period", "code", "exports", "imports"]

# Validation.
GOODS_RANGE = (500, 15_000)          # monthly goods exports or imports, EUR million
FDI_MONTH_RANGE = (-5_000, 5_000)    # monthly FDI flow into Bulgaria, EUR million
STOCK_RANGE = (20_000, 200_000)      # FDI stock in Bulgaria, EUR million
MAX_STALENESS_DAYS = 150             # latest month may be at most this old
MAX_REVISION = 0.25                  # share of a stored monthly goods value, months older than a year
TOLERANCE = 1.0                      # EUR million, for parts that must add up


class ValidationError(Exception):
    pass


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(" ", "").replace(",", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", s):
            return float(s)
    return None


def _label(v) -> str:
    """Row label without footnote numbers: 'Travel 4' -> 'Travel', 'Debt instruments 9, 10' ->
    'Debt instruments'."""
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    return re.sub(r"(\s+\d+(,\s*\d+)*)+$", "", s).strip()


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9,
         "X": 10, "XI": 11, "XII": 12}


def _month(v) -> str | None:
    """"I '10" or "IV'10" -> '2010-01', '2010-04'."""
    m = re.fullmatch(r"\s*([IVX]+)\s*'\s*(\d{2})\s*", str(v or ""))
    if not m or m[1] not in ROMAN:
        return None
    return f"20{m[2]}-{ROMAN[m[1]]:02d}"


def parse_bop(rows: list[list]) -> tuple[list[dict], dict]:
    """Monthly balance of payments rows, and notes read from the footnotes."""
    head = next((i for i, r in enumerate(rows) if sum(1 for c in r if _month(c)) >= 24), None)
    if head is None:
        raise ValidationError(f"No row of months found in {BOP_FILE}.")
    cols = {j: _month(c) for j, c in enumerate(rows[head]) if _month(c)}
    found: dict[str, list] = {}
    seen_sections: set[str] = set()
    for r in rows[head + 1:]:
        if not r or not _label(r[0]):
            continue
        lab = _label(r[0])
        if lab.startswith("Balancing Items"):
            break
        for field, (section, want) in BOP_ROWS.items():
            if field in found or lab != want:
                continue
            if section and section not in seen_sections:
                continue
            if section is None and field.startswith("travel"):
                continue
            found[field] = r
            break
        seen_sections.add(lab)
    missing = [f for f in BOP_ROWS if f not in found]
    if missing:
        raise ValidationError(f"Rows not found in {BOP_FILE}: {missing}.")
    out = []
    for j, period in sorted(cols.items(), key=lambda kv: kv[1]):
        vals = {f: (_num(r[j]) if j < len(r) else None) for f, r in found.items()}
        if all(not v for v in vals.values()):
            continue  # months not published yet (empty, or zeros left by the sheet's formulas)
        if any(v is None for v in vals.values()):
            raise ValidationError(f"Incomplete month {period} in {BOP_FILE}: {vals}.")
        out.append({"period": period, **vals})
    text = " ".join(str(c) for r in rows[head:] for c in r[:1] if isinstance(c, str))
    notes = {}
    m = re.search(r"Preliminary data as of (\d{1,2} \w+ \d{4})", text)
    if m:
        notes["as_of"] = m[1]
    m = re.search(r"are to be published on (\d{1,2} \w+ \d{4})", text)
    if m:
        notes["next_release"] = m[1]
    m = re.search(r"data for the period ([\w\s\-–]+?\d{4}) have been revised", text)
    if m:
        notes["revised"] = re.sub(r"\s+", " ", m[1]).replace(" - ", " to ").replace(" – ", " to ")
    return out, notes


# --- BNB statistical database (SpreadsheetML) -------------------------------------------

SS = "{urn:schemas-microsoft-com:office:spreadsheet}"


def read_ssml(blob: bytes) -> list[list]:
    """First worksheet of an Excel 2003 XML file as rows of strings (None for empty cells)."""
    root = ET.fromstring(blob.decode("utf-8-sig").encode("utf-8"))
    ws = next(root.iter(SS + "Worksheet"), None)
    if ws is None:
        raise ValidationError("No worksheet in BNB database file.")
    rows = []
    for r in ws.iter(SS + "Row"):
        row: list = []
        for c in r.iter(SS + "Cell"):
            idx = c.get(SS + "Index")
            if idx:
                row += [None] * (int(idx) - 1 - len(row))
            d = c.find(SS + "Data")
            row.append(None if d is None else d.text)
        rows.append(row)
    return rows


def db_series(rows: list[list]) -> tuple[list[str], dict[str, dict[str, float]]]:
    """(periods, {series code: {period: value}}) from a BNB database table."""
    head = next((i for i, r in enumerate(rows)
                 if len(r) > 2 and r[2] and re.fullmatch(r"\d{4}(-\d{2})?", str(r[2]).strip())), None)
    if head is None:
        raise ValidationError("No header row of periods in BNB database file.")
    periods = [str(c).strip() for c in rows[head][2:]]
    out = {}
    for r in rows[head + 1:]:
        if len(r) < 3 or not r[1]:
            continue
        vals = {}
        for p, v in zip(periods, r[2:]):
            n = _num(v)
            if n is not None:
                vals[p] = n
        out[str(r[1]).strip()] = vals
    return periods, out


def code_part(code: str, idx: int) -> str:
    return code.split(".")[idx]


def download_link(page_html: str, page_id: str) -> str:
    for href in re.findall(r'href="(\?FILTERSANDVALUES[^"]+)"', page_html):
        h = html.unescape(href)
        if "download=true" in h and re.search(rf"pageId={page_id}(&|$)", h):
            return h
    raise ValidationError(f"No download link for BNB table {page_id}; the page layout may have changed.")


def parse_fdi(monthly: list[list], flows: list[list], stock: list[list], by_country: list[list]):
    # Series codes look like FDI_BPM6.M.NI.T.F5B.W1.EUR.FDI_T: part 4 is the kind of investment
    # (F total, F5 equity, F5A equity other than reinvested earnings, F5B reinvested earnings,
    # FL debt instruments) and part 5 the investor country (W1 = world).
    def by_kind(series):
        return {code_part(c, 4): v for c, v in series.items() if code_part(c, 5) == "W1"}

    _p, m = db_series(monthly)
    k = by_kind(m)
    for need in ("F", "F5A", "F5B", "FL"):
        if need not in k:
            raise ValidationError(f"Monthly FDI series {need} missing.")
    months = []
    for p in sorted(k["F"]):
        if not re.fullmatch(r"\d{4}-\d{2}", p):
            continue
        row = {"period": p, "total": k["F"][p], "equity": k["F5A"].get(p),
               "reinvested": k["F5B"].get(p), "debt": k["FL"].get(p)}
        if None in row.values():
            raise ValidationError(f"Incomplete FDI month {p}: {row}.")
        months.append(row)
    _p, f = db_series(flows)
    fk = by_kind(f)
    _p, s = db_series(stock)
    sk = by_kind(s)
    years = []
    for y in sorted(set(fk.get("F", {})) | set(sk.get("F", {}))):
        row = {"year": int(y),
               "flow_total": fk.get("F", {}).get(y), "flow_equity": fk.get("F5A", {}).get(y),
               "flow_reinvested": fk.get("F5B", {}).get(y), "flow_debt": fk.get("FL", {}).get(y),
               "stock_total": sk.get("F", {}).get(y), "stock_equity": sk.get("F5", {}).get(y),
               "stock_debt": sk.get("FL", {}).get(y)}
        years.append(row)
    _p, c = db_series(by_country)
    countries = []
    for code, vals in c.items():
        geo = code_part(code, 5)
        for y, v in vals.items():
            countries.append({"year": int(y), "code": geo, "value": v})
    countries.sort(key=lambda r: (r["year"], r["code"]))
    return months, years, countries


def parse_trade(exports: list[list], imports: list[list]) -> list[dict]:
    """Monthly exports and imports of goods by partner. The country is the last code part."""
    _p, ex = db_series(exports)
    _p, im = db_series(imports)
    exs = {c.split(".")[-1]: v for c, v in ex.items()}
    ims = {c.split(".")[-1]: v for c, v in im.items()}
    if "W1" not in exs or "W1" not in ims:
        raise ValidationError("World totals missing from the BNB trade tables.")
    out = []
    for code in sorted(set(exs) | set(ims)):
        for p in sorted(set(exs.get(code, {})) | set(ims.get(code, {}))):
            e, i = exs.get(code, {}).get(p), ims.get(code, {}).get(p)
            if e is None or i is None:
                continue
            out.append({"period": p, "code": code, "exports": e, "imports": i})
    return out


# --- validation ---------------------------------------------------------------------------

def _months_old(period: str, today: date) -> int:
    y, m = map(int, period.split("-"))
    return (today.year - y) * 12 + today.month - m


def load_rows(path: Path, key: str = "period") -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{k: (v if k in (key, "code") else float(v) if v not in ("", None) else None)
                 for k, v in r.items()} for r in csv.DictReader(f)]


def validate(bop, fdi, years, countries, trade, old_bop, today: date) -> list[str]:
    notes = []
    if not bop:
        raise ValidationError("No balance of payments months.")
    for r in bop:
        for k in ("goods_exports", "goods_imports"):
            if not GOODS_RANGE[0] <= r[k] <= GOODS_RANGE[1]:
                raise ValidationError(f"{k} {r['period']} outside {GOODS_RANGE}: {r[k]}.")
        if r["travel_exports"] > r["services_exports"] + TOLERANCE:
            raise ValidationError(f"Travel larger than all services in {r['period']}.")
    for latest, what in ((bop[-1]["period"], "balance of payments"), (fdi[-1]["period"], "FDI"),
                         (max(t["period"] for t in trade), "foreign trade")):
        if _months_old(latest, today) * 30 > MAX_STALENESS_DAYS:
            raise ValidationError(f"Latest {what} month {latest} is too old.")
    for r in fdi:
        if not FDI_MONTH_RANGE[0] <= r["total"] <= FDI_MONTH_RANGE[1]:
            raise ValidationError(f"FDI {r['period']} outside {FDI_MONTH_RANGE}: {r['total']}.")
        if abs(r["equity"] + r["reinvested"] + r["debt"] - r["total"]) > TOLERANCE:
            raise ValidationError(f"FDI parts do not add up in {r['period']}: {r}.")
    stocks = [y for y in years if y["stock_total"] is not None]
    if not stocks:
        raise ValidationError("No FDI stock figures.")
    for y in stocks:
        if not STOCK_RANGE[0] <= y["stock_total"] <= STOCK_RANGE[1]:
            raise ValidationError(f"FDI stock {y['year']} outside {STOCK_RANGE}: {y['stock_total']}.")
    last_y = stocks[-1]["year"]
    world = next((c["value"] for c in countries if c["year"] == last_y and c["code"] == "W1"), None)
    if world is None or abs(world - stocks[-1]["stock_total"]) > TOLERANCE:
        raise ValidationError(f"FDI stock by country does not match the total for {last_y}.")
    # BNB's world total for goods trade should be close to the balance of payments goods
    # figures (they differ by method, e.g. imports at CIF vs FOB prices), so only a wide check.
    bop_by = {r["period"]: r for r in bop}
    for t in trade:
        if t["code"] != "W1" or t["period"] not in bop_by:
            continue
        b = bop_by[t["period"]]
        if not 0.7 * b["goods_exports"] <= t["exports"] <= 1.3 * b["goods_exports"]:
            raise ValidationError(f"Trade exports {t['period']} far from balance of payments goods: "
                                  f"{t['exports']} vs {b['goods_exports']:.1f}.")
    for o in old_bop:
        n = bop_by.get(o["period"])
        if not n or _months_old(o["period"], today) <= 24:
            continue  # BNB revises the current and the previous year as a matter of course
        for k in ("goods_exports", "goods_imports"):
            if o[k] and abs(n[k] - o[k]) / abs(o[k]) > MAX_REVISION:
                raise ValidationError(f"{k} for {o['period']} revised from {o[k]:.1f} to {n[k]:.1f}.")
    if old_bop and bop[-1]["period"] not in {o["period"] for o in old_bop}:
        notes.append(f"NEW MONTH {bop[-1]['period']}: current account {bop[-1]['current_account']:.1f} "
                     f"EUR million.")
    return notes


def merge_trade(new: list[dict], old: list[dict]) -> list[dict]:
    """Keep stored months that BNB no longer serves (its tables cover five years)."""
    have = {(r["period"], r["code"]) for r in new}
    kept = [r for r in old if (r["period"], r["code"]) not in have and r["exports"] is not None]
    return sorted(kept + new, key=lambda r: (r["period"], r["code"]))


# --- I/O ----------------------------------------------------------------------------------

def download(url: str, tries: int = 4) -> tuple[bytes, str]:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.headers.get("Last-Modified", "")
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def _fmt(v) -> str:
    if v is None:
        return ""
    return f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: _fmt(r.get(k)) for k in fields})


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        bop_blob, bop_mod = download(DL + BOP_FILE)
        fdi_page = download(FDI_PAGE)[0].decode("utf-8", "replace")
        ex_page = download(EXPORTS_PAGE)[0].decode("utf-8", "replace")
        im_page = download(IMPORTS_PAGE)[0].decode("utf-8", "replace")
        links = {name: FDI_PAGE + download_link(fdi_page, pid) for name, pid in FDI_TABLES.items()}
        links["exports"] = EXPORTS_PAGE + download_link(ex_page, EXPORT_TABLE)
        links["imports"] = IMPORTS_PAGE + download_link(im_page, IMPORT_TABLE)
        tables = {}
        for name, url in links.items():
            tables[name] = read_ssml(download(url)[0])
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        bop, bop_notes = parse_bop(next(iter(read_workbook(bop_blob).values())))
        fdi, years, countries = parse_fdi(tables["monthly"], tables["yearly_flows"],
                                          tables["yearly_stock"], tables["stock_by_country"])
        trade = merge_trade(parse_trade(tables["exports"], tables["imports"]), load_rows(TRADE_CSV))
        notes = validate(bop, fdi, years, countries, trade, load_rows(BOP_CSV), now.date())
    except (ValidationError, KeyError, ValueError, IndexError, ET.ParseError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _write(BOP_CSV, bop, BOP_FIELDS)
    _write(FDI_CSV, fdi, FDI_FIELDS)
    _write(FDI_YEAR_CSV, years, FDI_YEAR_FIELDS)
    _write(FDI_COUNTRY_CSV, countries, FDI_COUNTRY_FIELDS)
    _write(TRADE_CSV, trade, TRADE_FIELDS)
    meta = {
        "institution": "Bulgarian National Bank (BNB)",
        "bop": {"file": BOP_FILE, "url": DL + BOP_FILE, "page": BOP_PAGE, "press": PRESS_PAGE,
                "title": "Balance of payments, standard presentation, monthly data",
                "file_last_modified": bop_mod, **bop_notes},
        "fdi": {"page": FDI_PAGE, "title": "Foreign direct investment in Bulgaria (directional principle)",
                "tables": {k: links[k] for k in FDI_TABLES}},
        "trade": {"page": EXPORTS_PAGE, "imports_page": IMPORTS_PAGE,
                  "title": "Foreign trade: main trading partners, monthly data",
                  "tables": {"exports": links["exports"], "imports": links["imports"]}},
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    b, f = bop[-1], fdi[-1]
    tl = max(t["period"] for t in trade)
    print(f"BNB balance of payments to {b['period']}: current account {b['current_account']:.1f}, goods "
          f"exports {b['goods_exports']:.1f}, imports {b['goods_imports']:.1f} EUR million. FDI {f['period']}: "
          f"{f['total']:.1f}. Trade partners to {tl}. Next release: {bop_notes.get('next_release', 'n/a')}.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
