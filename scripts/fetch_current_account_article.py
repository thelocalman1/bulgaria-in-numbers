"""Freeze the official data behind the article on Bulgaria's current account deficit
(analysis_current_account.py). The article is dated, so this runs once: when its meta.json
exists the script does nothing, and the stored files stay as published.
Run with --refresh to build the files again (this would change a published article; note it
as a correction).

Sources:
1. BNB balance of payments, FDI and trade-partner tables, as stored in data/trade/ by
   fetch_trade.py on the day of BNB's release. They are copied here because BNB revises earlier
   months every month, and the article must keep the figures it was written with.
2. Eurostat bop_gdp6_q, current account balance as a share of GDP, annual, for the EU members
   from 2000.

Exit codes: 0 = OK or nothing to do, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

OUT = ROOT / "data" / "analysis" / "current-account-2026"
META = OUT / "meta.json"
TRADE = ROOT / "data" / "trade"
PERIOD = "2026-10"       # the last BNB balance of payments month the article reads
BNB_AS_OF = "18 December 2026"
YEAR = "2025"            # the last full year in Eurostat's share-of-GDP table
FILES = ["balance_of_payments.csv", "fdi_monthly.csv", "trade_partners.csv"]
FIELDS = ["geo", "period", "value", "status"]


class ValidationError(Exception):
    pass


def main() -> int:
    if META.exists() and "--refresh" not in sys.argv:
        print(f"{META.relative_to(ROOT)} exists; the article's data is frozen. Nothing to do.")
        return 0
    tmeta = json.loads((TRADE / "meta.json").read_text())
    try:
        if tmeta["bop"].get("as_of") != BNB_AS_OF:
            raise ValidationError(f"data/trade is BNB's release of {tmeta['bop'].get('as_of')}, "
                                  f"not {BNB_AS_OF}.")
        last = (TRADE / "balance_of_payments.csv").read_text().strip().splitlines()[-1].split(",")[0]
        if last < PERIOD:
            raise ValidationError(f"Balance of payments ends {last}, before {PERIOD}.")
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2

    params = [("freq", "A"), ("unit", "PC_GDP"), ("bop_item", "CA"), ("stk_flow", "BAL"),
              ("partner", "WRL_REST"), ("s_adj", "NSA"), ("sinceTimePeriod", "2000"),
              ("untilTimePeriod", YEAR), ("lang", "EN")] + [("geo", g) for g in es.EU_MEMBERS]
    u = es.url("bop_gdp6_q", params)
    try:
        doc = es.download(u)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    rows = sorted(({"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
                   for r in es.rows(doc)), key=lambda r: (r["geo"], r["period"]))
    try:
        now = {r["geo"] for r in rows if r["period"] == YEAR}
        if "BG" not in now or len(now) < 25:
            raise ValidationError(f"{YEAR}: only {len(now)} countries, Bulgaria {'BG' in now}.")
        if not any(r["geo"] == "BG" and r["period"] == "2007" for r in rows):
            raise ValidationError("No Bulgarian figure for 2007.")
        bad = [r for r in rows if not -60 <= r["value"] <= 60]
        if bad:
            raise ValidationError(f"Values outside -60..60% of GDP: {bad[:3]}")
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2

    OUT.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        shutil.copyfile(TRADE / f, OUT / f)
    es.write_csv(OUT / "ca_share_of_gdp.csv", rows, FIELDS)
    meta = {
        "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "period": PERIOD,
        "year": YEAR,
        "bnb": {k: tmeta[k] for k in ("institution", "bop", "fdi", "trade")},
        "bnb_retrieved": tmeta.get("retrieved", ""),
        "eurostat": {"dataset": "bop_gdp6_q",
                     "dataset_label": doc.get("label", ""),
                     "unit": "PC_GDP (percentage of GDP), current account balance, rest of the world",
                     "query_url": u, "updated": doc.get("updated", "")},
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"BG: " + ", ".join(f"{r['period']} {r['value']}" for r in rows if r["geo"] == "BG"))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
