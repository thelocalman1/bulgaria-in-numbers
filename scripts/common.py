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
