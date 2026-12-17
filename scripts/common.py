"""Shared paths and helpers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "inflation"
SITE_DIR = ROOT / "site"
STATIC_DIR = ROOT / "site_static"

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def month_name(period: str) -> str:
    """'2026-10' -> 'October 2026'."""
    y, m = period.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def month_short(period: str) -> str:
    y, m = period.split("-")
    return f"{MONTHS[int(m) - 1][:3]} {y}"


def drop_flash(rows: list[dict], flag: str = "e", keys: tuple = ("geo",)) -> list[dict]:
    """Remove flash estimates, so the site shows only final official figures.

    Pesho's rule (Dec 17, 2026): inflation pages publish the final figure, never the
    flash estimate that comes a few weeks earlier. Eurostat marks a flash month with
    status "e" and NSI's workbook with "p" (column headed "Flash estimate"). Only the
    newest months of each series are dropped, so an old value that happens to carry
    the same flag stays. Rows must be sorted by series, then period.
    """
    out: list[dict] = []
    series: dict[tuple, list[dict]] = {}
    for r in rows:
        series.setdefault(tuple(r[k] for k in keys), []).append(r)
    for s in series.values():
        while s and flag in (s[-1].get("status") or ""):
            s.pop()
        out.extend(s)
    return out
