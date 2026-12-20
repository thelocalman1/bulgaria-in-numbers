"""Freeze the data for the budget deficit and debt article (published December 19, 2026).

The article reads only data/analysis/budget-debt-2026/, so its figures stay as written when
new Ministry of Finance bulletins or Eurostat releases arrive. This copies the CSVs the site
already holds (Ministry of Finance bulletins read from inbox/minfin/, Eurostat and IMF series
from fetch_public_finances.py) and reads a few extra figures from the archived bulletin texts:
the year-earlier totals and the international bond figures. Run once; it does nothing when
meta.json exists.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "analysis" / "budget-debt-2026"
MINFIN = ROOT / "data" / "minfin"
PF = ROOT / "data" / "public-finances"
PERIOD = "2026-10"


def _text(pdf: Path) -> str:
    return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True,
                          capture_output=True, text=True).stdout


def _num(s: str) -> float:
    return float(s.replace("\u00a0", "").replace(" ", "").replace(",", "."))


def _find(pattern: str, text: str, label: str) -> re.Match:
    m = re.search(pattern, re.sub(r"\s+", " ", text))
    if not m:
        raise SystemExit(f"freeze_budget_article: could not read {label}")
    return m


def main() -> None:
    if (OUT / "meta.json").exists():
        print("Budget article data already frozen.")
        return
    budget = [r for r in csv.DictReader((MINFIN / "budget_monthly.csv").open()) if r["period"] == PERIOD]
    if not budget:
        raise SystemExit(f"freeze_budget_article: no bulletin for {PERIOD}")
    b = budget[0]
    OUT.mkdir(parents=True, exist_ok=True)
    for src in (MINFIN / "budget_monthly.csv", MINFIN / "kfp_monthly.csv", MINFIN / "debt_monthly.csv",
                PF / "deficit_debt_yearly.csv", PF / "debt_quarterly.csv", PF / "imf_forecasts.csv"):
        shutil.copy(src, OUT / src.name)
    shutil.copy(PF / "meta.json", OUT / "public_finances_meta.json")

    bt = _text(MINFIN / "bulletins" / b["file"])
    n = r"(\d{1,3}(?: \d{3})*,\d)"
    rev_up = _num(_find(r"Постъпленията нарастват с [\d,]+ % \(" + n + r" млн", bt, "revenue growth").group(1))
    tax_pct = _num(_find(r"номинално спрямо октомври 2025 г\. с ([\d,]+) %", bt, "tax revenue growth").group(1))
    grants_up = _num(_find(r"помощите и даренията, които нарастват с " + n + r" млн", bt, "grants growth").group(1))
    nontax_down = _num(_find(r"Неданъчните приходи са по-ниски с " + n + r" млн", bt, "non-tax fall").group(1))
    int_up = _num(_find(r"Лихвените плащания са в размер на [\d ,]+ млн\. евро, [\d,]+ % от планираните за "
                        r"годината и ръст от " + n + r" млн", bt, "interest growth").group(1))
    noninterest = _find(r"Нелихвените разходи по КФП са в размер на " + n + r" млн\. евро.*?ръст от " + n
                        + r" млн\. евро \(([\d,]+) %\)", bt, "non-interest spending")

    debt_file = list(csv.DictReader((MINFIN / "debt_monthly.csv").open()))[-1]["file"]
    dt = _text(MINFIN / "debt" / debt_file)
    m = _find(r"Общо дълг на подсектор ЦУ ((?:[\d ]+\.\d\*? ?){5})", dt, "debt totals")
    bonds = _find(r"І\. ДЦК, емитирани на МКП ((?:\d{1,3}(?: \d{3})*\.\d\*? ?){5})", dt, "international bonds")
    bond_vals = [float(v.replace(" ", "")) for v in re.findall(r"\d{1,3}(?: \d{3})*\.\d", bonds.group(1))]
    proceeds = _find(r"ІI\. ДЦК, емитирани на МКП (\d{1,3}(?: \d{3})*\.\d)", dt, "bond proceeds")
    gdp = _find(r"за 2026 г\. – (\d{1,3}(?: \d{3})*) млн\. евро, съгласно (Есенна макроикономическа прогноза 2026 г\.)",
                dt, "GDP forecast")
    if len(re.findall(r"\d{1,3}(?: \d{3})*\.\d", m.group(1))) != 5 or len(bond_vals) != 5:
        raise SystemExit("freeze_budget_article: debt table layout changed")

    rev, exp = float(b["revenue"]), float(b["expenditure"])
    extra = {
        "period": PERIOD,
        "revenue_prev_year": round(rev - rev_up, 1),
        "expenditure_prev_year": float(b["expenditure_prev_year"]),
        "tax_revenue_growth_pct": tax_pct,
        "grants_prev_year": round(float(b["grants"]) - grants_up, 1),
        "nontax_fall": nontax_down,
        "interest_prev_year": round(float(b["interest"]) - int_up, 1),
        "noninterest": _num(noninterest.group(1)),
        "noninterest_growth": _num(noninterest.group(2)),
        "noninterest_growth_pct": _num(noninterest.group(3)),
        "intl_bonds_start": bond_vals[0],
        "intl_bonds_end": bond_vals[-1],
        "intl_bond_proceeds_ytd": float(proceeds.group(1).replace(" ", "")),
        "gdp_forecast_2026": float(gdp.group(1).replace(" ", "")),
        "gdp_forecast_source": "Ministry of Finance, Autumn Macroeconomic Forecast 2026",
    }
    if abs(rev - exp - float(b["balance"])) > 0.2:
        raise SystemExit("freeze_budget_article: revenue minus spending does not give the balance")
    (OUT / "extra.json").write_text(json.dumps(extra, indent=2, ensure_ascii=False) + "\n")
    meta = {"frozen": date.today().isoformat(), "period": PERIOD, "budget_file": b["file"],
            "budget_published": b["published"], "debt_file": debt_file}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(extra, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
