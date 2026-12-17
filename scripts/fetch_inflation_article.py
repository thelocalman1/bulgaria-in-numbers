"""Fetch the official data behind the analysis article on November 2026 inflation
(analysis_inflation_nov.py). The article is dated, so this runs once: when its meta.json
exists the script does nothing, and the stored files stay as published.
Run with --refresh to fetch again (this would change a published article; note it as a
correction).

Source: Eurostat prc_hicp_minr (HICP, ECOICOP 2), annual rate of change (RCH_A):
1. all items (TOTAL) for every EU member, the euro area and the EU, from START;
2. main groups and special aggregates (goods, services, energy and so on) for Bulgaria and
   the euro area, from START.

The data is already stored, so the daily workflow does not run this script; run it by hand
with --refresh only for a dated correction.

Exit codes: 0 = OK or nothing to do, 1 = fetch failed, 2 = validation failed.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

OUT = ROOT / "data" / "analysis" / "inflation-november-2026"
META = OUT / "meta.json"
PERIOD = "2026-11"      # the month the article is about
START = "2025-01"
CODES = (["TOTAL"] + [f"CP{n:02d}" for n in range(1, 14)]
         + ["GD", "SERV", "NRG", "FOOD", "IGD",
            "CP0722", "CP07221", "CP07222", "CP045", "CP0451", "CP111", "CP112", "CP094", "CP062"])
FIELDS = ["geo", "coicop", "period", "value", "status"]


class ValidationError(Exception):
    pass


def fetch(geos: list[str], codes: list[str]) -> tuple[list[dict], dict]:
    params = ([("unit", "RCH_A"), ("sinceTimePeriod", START), ("untilTimePeriod", PERIOD), ("lang", "EN")]
              + [("geo", g) for g in geos] + [("coicop18", c) for c in codes])
    u = es.url("prc_hicp_minr", params)
    doc = es.download(u)
    labels = doc["dimension"]["coicop18"]["category"].get("label", {})
    rows = [{"geo": r["geo"], "coicop": r["coicop18"], "period": r["period"], "value": r["value"],
             "status": r["status"]} for r in es.rows(doc)]
    rows.sort(key=lambda r: (r["geo"], r["coicop"], r["period"]))
    used = sorted({r["coicop"] for r in rows})
    return rows, {"query_url": u, "updated": doc.get("updated", ""),
                  "labels": {c: labels.get(c, c) for c in used}}


def main() -> int:
    if META.exists() and "--refresh" not in sys.argv:
        print(f"{META.relative_to(ROOT)} exists; the article's data is frozen. Nothing to do.")
        return 0
    try:
        countries, cmeta = fetch(es.EU_MEMBERS + ["EA", "EU27_2020"], ["TOTAL"])
        groups, gmeta = fetch(["BG", "EA"], CODES)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        now_c = {r["geo"]: r for r in countries if r["period"] == PERIOD}
        for g in ("BG", "EA"):
            if g not in now_c:
                raise ValidationError(f"No {PERIOD} figure for {g}.")
            if now_c[g]["status"]:
                raise ValidationError(f"{g} {PERIOD} still has status {now_c[g]['status']!r} (flash?).")
        if len([g for g in es.EU_MEMBERS if g in now_c]) < 20:
            raise ValidationError("Fewer than 20 EU countries have a figure for the month.")
        have = {r["coicop"] for r in groups if r["geo"] == "BG" and r["period"] == PERIOD}
        miss = [c for c in ("TOTAL", "SERV", "GD", "NRG", "CP07", "CP11") if c not in have]
        if miss:
            raise ValidationError(f"Missing BG groups for {PERIOD}: {miss}")
        bg_total = next(r["value"] for r in groups if r["geo"] == "BG" and r["coicop"] == "TOTAL"
                        and r["period"] == PERIOD)
        if bg_total != now_c["BG"]["value"]:
            raise ValidationError("The two queries disagree on Bulgaria's all-items rate.")
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    es.write_csv(OUT / "hicp_by_country.csv", countries, FIELDS)
    es.write_csv(OUT / "hicp_by_group.csv", groups, FIELDS)
    meta = {
        "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "period": PERIOD,
        "institution": "Eurostat",
        "dataset": "prc_hicp_minr",
        "dataset_label": ("Harmonised index of consumer prices (HICP) - ECOICOP ver.2 - indices and "
                          "rates of change, monthly data"),
        "unit": "RCH_A (annual rate of change, %)",
        "countries": cmeta,
        "groups": gmeta,
    }
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"{PERIOD}: " + ", ".join(f"{g} {r['value']}" for g, r in sorted(now_c.items())))
    for r in groups:
        if r["period"] == PERIOD:
            print(r)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
