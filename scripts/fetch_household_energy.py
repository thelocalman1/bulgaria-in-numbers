"""Fetch what households in Bulgaria pay for electricity and district heating, validate, store.

Sources:
1. KEVR (Energy and Water Regulatory Commission) price decisions, PDFs listed on
   https://www.dker.bg/bg/resheniya/resheniya-za-<year>-g.html. The decision for the electricity
   sector sets the energy price households pay to their supplier and the four network charges
   added to it; the decision for the heating sector sets each company's price per MWh of heat.
   New decisions are found by their titles in the list. A PDF is downloaded once: a decision
   already in the CSV files is not read again.
2. Eurostat prc_hicp_minr: consumer price index for electricity (CP0451), for heat bought from
   district heating plants (CP0455, "Other energy for heating and cooling") and for all prices.
3. Eurostat nrg_pc_204: household electricity price in purchasing power standards (PPS), band DC.

KEVR reviews prices every six months. A decision not to change them is stored in kevr.json as a
review. A price decision whose figures cannot be read stops with exit code 2, so it is flagged.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import csv
import html
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat_topic as et  # noqa: E402

DATA_DIR = ROOT / "data" / "household-energy"
POWER_CSV = DATA_DIR / "electricity.csv"
HEAT_CSV = DATA_DIR / "heating.csv"
KEVR_META = DATA_DIR / "kevr.json"
SITE = "https://www.dker.bg/"
LIST_URL = SITE + "bg/resheniya/resheniya-za-{}-g.html"
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
FIRST = "2025-07-01"      # the first decisions under today's rules for household electricity
BGN_PER_EUR = 1.95583     # fixed rate; decisions before 2026 are in leva

POWER_FIELDS = ["effective_from", "supplier", "energy_day", "energy_night", "energy_single", "transmission_access",
                "transmission", "distribution_access", "distribution", "decision", "decision_date", "url"]
HEAT_FIELDS = ["effective_from", "company", "eur_per_mwh", "decision", "decision_date", "url"]
CHARGES = POWER_FIELDS[5:9]
# Grid company in the decision -> supplier id
GRIDS = {"Запад": "electrohold", "Юг": "evn", "Север": "energo-pro", "Златни": "golden-sands"}
# Word in the company's name -> id. The 12 companies in KEVR's own table of household heating prices.
HEATERS = {"София": "sofia", "ЕВН": "plovdiv", "Плевен": "pleven", "Бургас": "burgas", "Варна": "varna",
           "Враца": "vratsa", "ВТ": "veliko-tarnovo", "Разград": "razgrad", "Юлико": "yuliko", "Русе": "ruse",
           "Перник": "pernik", "Сливен": "sliven"}
KWH_RANGE = (0.02, 0.40)      # EUR per kWh before VAT, energy plus network
HEAT_RANGE = (20.0, 200.0)    # EUR per MWh before VAT
MAX_CHANGE = 0.35             # a larger change between two decisions is flagged

SERIES = [
    et.Series("cpi_all", "prc_hicp_minr", [("unit", "I25"), ("coicop18", "TOTAL")],
              "All items, index, 2025 = 100", (30, 250), geos=["BG"], since="2015-01", max_age=0.4, final_only=True),
    et.Series("cpi_electricity", "prc_hicp_minr", [("unit", "I25"), ("coicop18", "CP0451")],
              "Electricity, index, 2025 = 100", (30, 250), geos=["BG"], since="2015-01", max_age=0.4, final_only=True),
    et.Series("cpi_heating", "prc_hicp_minr", [("unit", "I25"), ("coicop18", "CP0455")],
              "Other energy for heating and cooling, index, 2025 = 100", (30, 250), geos=["BG"], since="2015-01",
              max_age=0.4, final_only=True),
    et.Series("price_pps", "nrg_pc_204",
              [("siec", "E7000"), ("nrg_cons", "KWH2500-4999"), ("unit", "KWH"), ("tax", "I_TAX"), ("currency", "PPS")],
              "Households using 2,500 to 4,999 kWh a year, all taxes included, PPS per kWh", (0.01, 1.5),
              since="2015-S1", max_age=1.6),
]


class ReadError(Exception):
    """A decision that should hold prices could not be read, or its prices look wrong."""


def num(s: str) -> float:
    return float(s.replace(" ", "").replace("\u00a0", "").replace(",", "."))


def iso(d: str) -> str:
    dd, mm, yy = d.split(".")
    return f"{yy}-{int(mm):02d}-{int(dd):02d}"


def list_decisions(page: str) -> list[dict]:
    """Price decisions (numbers starting with the Cyrillic letter Ц) on one of KEVR's yearly lists."""
    out = []
    for href, inner in re.findall(r'<a[^>]+href="([^"]*uploads/reshenia/[^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.S):
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()
        m = re.match(r"Решение № (Ц-\d+) от (\d{1,2}\.\d{1,2}\.\d{4})", title)
        if m:
            out.append({"decision": m[1], "date": iso(m[2]), "title": title,
                        "url": href if href.startswith("http") else SITE + href.lstrip("/")})
    return out


def kind(title: str) -> str:
    """'power', 'heat', 'no-change' or '' (not about these household prices)."""
    if "тягова" in title and "електропреносната" not in title:
        return ""            # electricity for trains only
    if "неоткриване на производство за изменение" in title:
        return "no-change" if re.search(r"електроразпределителните мрежи|топлинната енергия", title) else ""
    if "базова стойност на електрическата енергия" in title:
        return "power"
    if re.search(r"изменение на .*(електроразпределителните мрежи|цените, утвърдени)", title):
        return "power"
    if re.search(r"цени на топлинна(та)? енергия", title) and "сектор „Топлоенергетика" in title:
        return "heat"
    return ""


def clean(text: str) -> str:
    """The operative part of a decision (after "РЕШИ:") on one line, without page headers and footers."""
    parts = re.split(r"Р ?Е ?Ш ?И ?:", text)
    if len(parts) < 2:
        raise ReadError("No 'РЕШИ:' in the decision.")
    keep = [ln for ln in parts[-1].splitlines()
            if not re.search(r"TLP|Ниво 0|бул\. „Княз|тел\.:|www\.dker\.bg|стр\. \d+ от|^\s*\d{1,3}\s*$", ln)]
    return re.sub(r"\s+", " ", " ".join(keep))


def effective(text: str) -> str:
    m = re.search(r"считано от (\d{1,2}\.\d{1,2}\.\d{4})", text)
    if not m:
        raise ReadError("No 'считано от' date.")
    return iso(m[1])


def parse_power(text: str) -> tuple[str, list[dict]]:
    """(effective date, one row per supplier), EUR per kWh before VAT."""
    t = clean(text)
    i = t.find("ЦЕНИ, КОИТО БИТОВИЯТ КРАЕН КЛИЕНТ")
    if i < 0:
        raise ReadError("No table of the prices households pay.")
    table, start = t[i:], effective(t)
    lev = table.find("лв./kWh")
    euro = table.find("евро/kWh")
    per = 1.0 if 0 <= euro < lev or lev < 0 else BGN_PER_EUR
    energy = {}
    for key, word in (("energy_day", "[Дд]невна"), ("energy_night", "[Нн]ощна"), ("energy_single", "Една скала")):
        m = re.search(word + r" (0,\d+)", table)
        if not m:
            raise ReadError(f"No household price for {key}.")
        energy[key] = num(m[1]) / per
    price = r"в размер на (0,\d+) (евро|лв\.)/kWh"
    pat = (r"електроразпределителната мрежа на „([^“”]+)[“”] Е?АД – цена за достъп до електропреносната мрежа " + price
           + r".{0,30}?цена за пренос на електрическа енергия през електропреносната мрежа " + price
           + r".{0,30}?цена за достъп до електроразпределителната мрежа " + price
           + r".{0,30}?цена за пренос на електрическа енергия през електроразпределителната мрежа " + price)
    rows = []
    for m in re.finditer(pat, table):
        sid = next((v for k, v in GRIDS.items() if k in m[1]), None)
        if not sid:
            raise ReadError(f"Unknown grid company: {m[1]}.")
        charges = {c: num(m[2 + 2 * n]) / (1.0 if m[3 + 2 * n] == "евро" else BGN_PER_EUR)
                   for n, c in enumerate(CHARGES)}
        rows.append({"supplier": sid, **energy, **charges})
    if {r["supplier"] for r in rows} != set(GRIDS.values()):
        raise ReadError(f"Network charges found for {[r['supplier'] for r in rows]}, expected all four suppliers.")
    return start, rows


def parse_heat(text: str) -> tuple[str, list[dict]]:
    """(effective date, one row per company), EUR per MWh of heat in hot water, before VAT."""
    t = clean(text)
    start = effective(t)
    heads = list(re.finditer(r"\d+\. На „([^“”]+)[“”]", t))
    found = {}
    for i, h in enumerate(heads):
        cid = next((v for k, v in HEATERS.items() if re.search(rf"(?<!\w){k}(?!\w)", h[1], re.I)), None)
        if not cid or cid in found:
            continue
        seg = t[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(t)]
        m = re.search(r"топлинната енергия с топлоносител гореща вода\s*[–-]\s*(\d[\d ]*,\d+) ?(евро|лв\.)/MWh", seg)
        if m:
            found[cid] = num(m[1]) / (1.0 if m[2] == "евро" else BGN_PER_EUR)
    missing = set(HEATERS.values()) - set(found)
    if missing:
        raise ReadError(f"No heat price read for {sorted(missing)}.")
    return start, [{"company": c, "eur_per_mwh": v} for c, v in found.items()]


def total(r: dict, scale: str = "day") -> float:
    """Energy plus the network charges, EUR per kWh before VAT."""
    return float(r[f"energy_{scale}"]) + sum(float(r[c]) for c in CHARGES)


def check(rows: list[dict], old: list[dict], key: str, value, rng: tuple) -> None:
    for r in rows:
        v = value(r)
        if not rng[0] <= v <= rng[1]:
            raise ReadError(f"{r[key]}: {v:.4f} is outside {rng}.")
        prev = [o for o in old if o[key] == r[key]]
        if prev and abs(v / value(prev[-1]) - 1) > MAX_CHANGE:
            raise ReadError(f"{r[key]}: changed from {value(prev[-1]):.4f} to {v:.4f}.")


def get(url: str, tries: int = 3) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 or i == tries - 1:
                raise
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
        time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def pdf_text(data: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        return subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", f.name, "-"],
                              capture_output=True, check=True).stdout.decode("utf-8")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fields: list[str], rows: list[dict], digits: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: f"{r[k]:.{digits}f}" if isinstance(r[k], float) else r[k] for k in fields})


def update_kevr(today: date) -> int:
    meta = json.loads(KEVR_META.read_text()) if KEVR_META.exists() else {"reviews": []}
    power, heat = read_csv(POWER_CSV), read_csv(HEAT_CSV)
    years = [today.year - 1, today.year]
    decisions = []
    for y in years:
        try:
            decisions += list_decisions(get(LIST_URL.format(y)).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if not (e.code == 404 and y == today.year):   # January: the new year's list may not exist yet
                print(f"KEVR FETCH FAILED: {e}", file=sys.stderr)
                return 1
        except Exception as e:  # noqa: BLE001
            print(f"KEVR FETCH FAILED: {e}", file=sys.stderr)
            return 1
    if not decisions:
        print("KEVR: no price decisions found on the yearly lists; has the page changed?", file=sys.stderr)
        return 2
    done = {(r["decision"], r["decision_date"]) for r in power + heat} | {
        (r["decision"], r["date"]) for r in meta["reviews"]}
    code = 0
    for d in sorted(decisions, key=lambda d: d["date"]):
        k = kind(d["title"])
        if not k or d["date"] < FIRST or (d["decision"], d["date"]) in done:
            continue
        ref = {"decision": d["decision"], "decision_date": d["date"], "url": d["url"]}
        if k == "no-change":
            meta["reviews"].append({"decision": d["decision"], "date": d["date"], "url": d["url"]})
            print(f"KEVR {d['decision']} of {d['date']}: prices left unchanged")
            continue
        try:
            text = pdf_text(get(d["url"]))
        except Exception as e:  # noqa: BLE001
            print(f"KEVR FETCH FAILED for {d['decision']}: {e}", file=sys.stderr)
            code = max(code, 1)
            continue
        try:
            if k == "power":
                start, rows = parse_power(text)
                check(rows, power, "supplier", total, KWH_RANGE)
                power += [{**r, **ref, "effective_from": start} for r in rows]
            else:
                start, rows = parse_heat(text)
                check(rows, heat, "company", lambda r: float(r["eur_per_mwh"]), HEAT_RANGE)
                heat += [{**r, **ref, "effective_from": start} for r in rows]
            print(f"KEVR {d['decision']} of {d['date']}: {len(rows)} {k} prices from {start}")
        except ReadError as e:
            print(f"KEVR VALIDATION FAILED for {d['decision']} ({d['url']}): {e}", file=sys.stderr)
            code = 2
    write_csv(POWER_CSV, POWER_FIELDS, power, 5)
    write_csv(HEAT_CSV, HEAT_FIELDS, heat, 2)
    meta["retrieved"] = today.isoformat()
    KEVR_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return code


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    kevr = update_kevr(datetime.now(timezone.utc).date())
    eurostat = et.run(SERIES, DATA_DIR / "household-energy.csv", DATA_DIR / "meta.json")
    return max(kevr, eurostat)


if __name__ == "__main__":
    sys.exit(main())
