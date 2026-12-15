"""Fetch AI use and innovation by enterprises from Eurostat, validate, store.

Sources:
1. Eurostat isoc_e_aits (Enterprises using AI technologies, by type of AI technology and size
   class), ai_tech ANY (any of the AI technologies), sizeclas GE10 (10 employees or more),
   unit PC_ENT (percentage of enterprises), all activities without agriculture, mining and the
   financial sector. Annual ICT usage survey; first published for 2026 on December 15, 2026,
   with the series back to 2021. It replaced isoc_eb_ai (NACE Rev. 2, stopped at 2025).
2. Eurostat inn_cis14_bas (Community Innovation Survey 2024, covering 2022 to 2024),
   enterpr INN (innovation-active enterprises), indic_inn ENT, unit PC, sizeclas TOTAL,
   nace_r2 B-M73_INN (activities covered by the CIS regulation). Published December 2026.
3. Eurostat inn_cis13_bas (CIS 2022), same codes, Bulgaria and the EU, for comparison.

The survey codes change with every new CIS wave (cis13 -> cis14) and when the ICT survey moves
to a new classification. When a newer wave appears the fetch keeps working; the page shows the
newest dataset listed in CIS_DATASETS that has data.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed.
On any non-zero exit nothing is written, so nothing gets published.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
import eurostat as es  # noqa: E402

DATA_DIR = ROOT / "data" / "innovation"
AI_CSV = DATA_DIR / "ai_use.csv"
INN_CSV = DATA_DIR / "innovation_active.csv"
META_PATH = DATA_DIR / "meta.json"
GEOS = es.EU_MEMBERS + ["EU27_2020"]

AI_DATASET = "isoc_e_aits"
AI_PARAMS = ([("ai_tech", "ANY"), ("sizeclas", "GE10"), ("unit", "PC_ENT")]
             + [("geo", g) for g in GEOS] + [("lang", "EN")])
# Newest first. Each wave is a separate Eurostat dataset with one reference year.
CIS_DATASETS = ["inn_cis14_bas", "inn_cis13_bas"]
CIS_PARAMS = ([("enterpr", "INN"), ("indic_inn", "ENT"), ("unit", "PC"), ("sizeclas", "TOTAL"),
               ("nace_r2", "B-M73_INN")] + [("geo", g) for g in GEOS] + [("lang", "EN")])
FIELDS = ["geo", "period", "value", "status"]

MAX_REVISION = 3.0   # percentage points, change to a stored BG value
MAX_STALENESS_YEARS = 3


class ValidationError(Exception):
    pass


def select(raw: list[dict]) -> list[dict]:
    out = [{"geo": r["geo"], "period": r["period"], "value": r["value"], "status": r["status"]}
           for r in raw if r["geo"] in GEOS]
    out.sort(key=lambda r: (r["geo"], r["period"]))
    return out


def validate(ai: list[dict], inn: list[dict], old_ai: list[dict], year: int) -> list[str]:
    for name, data in (("AI use", ai), ("innovation", inn)):
        if not [r for r in data if r["geo"] == "BG"]:
            raise ValidationError(f"No Bulgarian {name} figure.")
        if not [r for r in data if r["geo"] == "EU27_2020"]:
            raise ValidationError(f"No EU {name} figure.")
        for r in data:
            if not 0 <= r["value"] <= 100:
                raise ValidationError(f"Share outside 0 to 100: {r}.")
    bg = [r for r in ai if r["geo"] == "BG"]
    if year - int(bg[-1]["period"]) > MAX_STALENESS_YEARS:
        raise ValidationError(f"Latest BG AI figure is for {bg[-1]['period']}.")
    notes = []
    new = {(r["geo"], r["period"]): r for r in ai}
    for o in old_ai:
        n = new.get((o["geo"], o["period"]))
        if n is None:
            if o["geo"] == "BG":
                raise ValidationError(f"Previously stored point disappeared: {o}.")
            notes.append(f"Dropped by Eurostat: {o}")
            continue
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9 and o["geo"] == "BG":
            if diff > MAX_REVISION:
                raise ValidationError(f"Large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG AI {o['period']}: {o['value']} -> {n['value']}")
    return notes


def main() -> int:
    now = datetime.now(timezone.utc)
    ai_q = es.url(AI_DATASET, AI_PARAMS)
    try:
        ai_doc = es.download(ai_q)
        cis = []
        for ds in CIS_DATASETS:
            q = es.url(ds, CIS_PARAMS)
            try:
                cis.append((ds, q, es.download(q)))
            except Exception as e:  # noqa: BLE001
                print(f"{ds}: {e}", file=sys.stderr)
        if not cis:
            raise RuntimeError("No Community Innovation Survey dataset could be read.")
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {ai_q}", file=sys.stderr)
        return 1
    try:
        ai = select(es.rows(ai_doc))
        inn = []
        waves = []
        for ds, q, doc in cis:
            rows = select(es.rows(doc))
            if not rows:
                continue
            inn += rows
            waves.append({"dataset": ds, "dataset_label": doc.get("label", ""), "query_url": q,
                          "eurostat_updated": doc.get("updated", ""),
                          "period": max(r["period"] for r in rows)})
        inn.sort(key=lambda r: (r["geo"], r["period"]))
        notes = validate(ai, inn, es.load_csv(AI_CSV), now.year)
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        print("Dimensions:", {k: list(ai_doc["dimension"][k]["category"]["index"])[:12]
                              for k in ai_doc.get("id", [])}, file=sys.stderr)
        return 2
    es.write_csv(AI_CSV, ai, FIELDS)
    es.write_csv(INN_CSV, inn, FIELDS)
    meta = {
        "institution": "Eurostat",
        "ai": {"dataset": AI_DATASET, "dataset_label": ai_doc.get("label", ""),
               "series": "ai_tech ANY, sizeclas GE10, unit PC_ENT",
               "eurostat_updated": ai_doc.get("updated", ""), "query_url": ai_q},
        "innovation": waves,
        "retrieved": now.strftime("%Y-%m-%d"),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    bg = [r for r in ai if r["geo"] == "BG"]
    for n in notes:
        print(n)
    print(f"BG AI use {bg[0]['period']} to {bg[-1]['period']}, latest {bg[-1]['value']}%. "
          f"Innovation waves: {[(w['dataset'], w['period']) for w in waves]}.")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
