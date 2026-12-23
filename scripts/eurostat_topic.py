"""Shared fetch, check and store for topic pages built from several small Eurostat queries
(health, education, tourism).

A topic is a list of Series. Each one is a single Eurostat query whose rows are stored in one
long CSV per topic (series, geo, period, value, status), so a page reads every figure from one
file. Nothing is written unless every series passes its checks.
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import eurostat as es
from common import drop_flash

FIELDS = ["series", "geo", "period", "value", "status"]
ALL_GEOS = es.EU_MEMBERS + ["EU27_2020"]


class ValidationError(Exception):
    pass


@dataclass
class Series:
    key: str                      # name in the CSV
    dataset: str                  # Eurostat dataset code
    params: list                  # (dimension, code) pairs, without geo
    label: str                    # what the series is, for the source box
    value_range: tuple            # allowed range for every value
    geos: list = field(default_factory=lambda: list(ALL_GEOS))
    since: str = "2005"
    max_age: float = 3            # years the BG data may lag (months or quarters count as fractions)
    max_revision: float | None = None   # largest allowed change to a stored BG value
    final_only: bool = False      # leave out flash estimates (newest months with status e)
    pick: dict | None = None      # dimension -> codes in order of preference, one row per geo/period

    def query(self) -> str:
        return es.url(self.dataset, list(self.params) + [("sinceTimePeriod", self.since)]
                      + [("geo", g) for g in self.geos] + [("lang", "EN")])


def rows_for(s: Series, doc: dict) -> list[dict]:
    raw = [r for r in es.rows(doc) if r["geo"] in s.geos]
    if s.pick:
        # Keep one row per geo and period: the first code in the preference list that has data.
        (dim, order), = s.pick.items()
        best = {}
        for r in raw:
            k = (r["geo"], r["period"])
            if r.get(dim) not in order:
                continue
            if k not in best or order.index(r[dim]) < order.index(best[k][dim]):
                best[k] = r
        raw = list(best.values())
    out = [{"series": s.key, "geo": r["geo"], "period": r["period"], "value": r["value"],
            "status": r["status"]} for r in raw]
    seen = set()
    for r in out:
        k = (r["geo"], r["period"])
        if k in seen:
            raise ValidationError(f"{s.key}: more than one value for {k}; the query is not specific enough.")
        seen.add(k)
    out.sort(key=lambda r: (r["geo"], r["period"]))
    return drop_flash(out) if s.final_only else out


def _age(period: str, now: datetime) -> float:
    """Years between a period ('2025', '2026-08', or the last month of '2026-Q3') and now."""
    if "-Q" in period:
        return now.year - int(period[:4]) + (now.month - 3 * int(period[-1])) / 12
    if "-S" in period:
        return now.year - int(period[:4]) + (now.month - 6 * int(period[-1])) / 12
    if len(period) == 7:
        return now.year - int(period[:4]) + (now.month - int(period[5:])) / 12
    return now.year - int(period[:4])


def validate(s: Series, new: list[dict], old: list[dict], now: datetime) -> list[str]:
    bg = [r for r in new if r["geo"] == "BG"]
    if not bg:
        raise ValidationError(f"{s.key}: no Bulgarian data.")
    lo, hi = s.value_range
    for r in new:
        if not lo <= r["value"] <= hi:
            raise ValidationError(f"{s.key}: value outside {lo}..{hi}: {r}.")
    if _age(bg[-1]["period"], now) > s.max_age:
        raise ValidationError(f"{s.key}: latest Bulgarian value is for {bg[-1]['period']}.")
    notes = []
    by = {(r["geo"], r["period"]): r for r in new}
    for o in old:
        if o["series"] != s.key or o["geo"] != "BG":
            continue
        n = by.get(("BG", o["period"]))
        if n is None:
            raise ValidationError(f"{s.key}: previously stored point disappeared: {o}.")
        diff = abs(n["value"] - o["value"])
        if diff > 1e-9:
            if s.max_revision is not None and diff > s.max_revision and "e" not in o["status"]:
                raise ValidationError(f"{s.key}: large revision {o} -> {n['value']}.")
            notes.append(f"Revised BG {s.key} {o['period']}: {o['value']} -> {n['value']}")
    return notes


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: r[k] for k in FIELDS}, "value": f"{r['value']:.10g}"})


def run(series: list[Series], csv_path: Path, meta_path: Path, download=es.download) -> int:
    """Fetch every series, check, then write the CSV and meta.json together.
    Exit codes: 0 = OK, 1 = fetch failed, 2 = validation failed (nothing written)."""
    now = datetime.now(timezone.utc)
    docs = {}
    for s in series:
        q = s.query()
        try:
            docs[s.key] = (q, download(q))
        except Exception as e:  # noqa: BLE001
            print(f"FETCH FAILED for {s.key}: {e}\nURL: {q}", file=sys.stderr)
            return 1
    old = load(csv_path)
    rows, notes, meta_series = [], [], {}
    try:
        for s in series:
            q, doc = docs[s.key]
            got = rows_for(s, doc)
            notes += validate(s, got, old, now)
            rows += got
            meta_series[s.key] = {"dataset": s.dataset, "dataset_label": doc.get("label", ""),
                                  "series": s.label, "eurostat_updated": doc.get("updated", ""),
                                  "query_url": q}
    except (ValidationError, KeyError, ValueError) as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    write(csv_path, rows)
    meta = {"institution": "Eurostat", "series": meta_series,
            "eurostat_updated": max(m["eurostat_updated"] for m in meta_series.values()),
            "retrieved": now.strftime("%Y-%m-%d")}
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    for s in series:
        bg = [r for r in rows if r["series"] == s.key and r["geo"] == "BG"]
        print(f"BG {s.key}, latest {bg[-1]['period']}: {bg[-1]['value']:g}")
    print("OK")
    return 0


def by_series(rows: list[dict]) -> dict:
    """(series, geo) -> rows sorted by period."""
    out = {}
    for r in rows:
        out.setdefault((r["series"], r["geo"]), []).append(r)
    for v in out.values():
        v.sort(key=lambda r: r["period"])
    return out
