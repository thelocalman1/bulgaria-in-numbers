"""Small helpers shared by the Eurostat fetchers that need more than geo and time."""
from __future__ import annotations

import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
EU_MEMBERS = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU",
              "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
COUNTRY = {"AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CY": "Cyprus", "CZ": "Czechia",
           "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EL": "Greece", "ES": "Spain",
           "FI": "Finland", "FR": "France", "HR": "Croatia", "HU": "Hungary", "IE": "Ireland",
           "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "MT": "Malta",
           "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden",
           "SI": "Slovenia", "SK": "Slovakia"}


def url(dataset: str, params: list[tuple[str, str]]) -> str:
    return API + dataset + "?" + urllib.parse.urlencode(params)


RETRY_WAITS = (10, 30, 60)   # seconds before the 2nd, 3rd and 4th try


def retryable(e: Exception) -> bool:
    """Server errors (5xx), rate limiting (429), timeouts and dropped connections are worth
    another try; other client errors (400 bad query, 404 unknown dataset) are not."""
    code = getattr(e, "code", None)
    if code is not None:
        return code == 429 or code >= 500
    return isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError, OSError))


def download(u: str, waits: tuple = RETRY_WAITS, sleep=time.sleep) -> dict:
    """The Eurostat API sometimes answers 500 for a few minutes (Dec 16, 2026), so a failed
    request is tried up to len(waits) more times before the fetch gives up."""
    for attempt in range(len(waits) + 1):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if attempt == len(waits) or not retryable(e):
                raise
            print(f"Eurostat request failed ({e}); trying again in {waits[attempt]} s.")
            sleep(waits[attempt])
    raise RuntimeError("unreachable")


def rows(doc: dict) -> list[dict]:
    """JSON-stat 2.0 -> rows with every dimension as a key, plus value and status.
    'time' is renamed 'period'. Dimensions of size one are kept too."""
    ids, sizes, dims = doc["id"], doc["size"], doc["dimension"]
    cats = {}
    for d in ids:
        idx = dims[d]["category"]["index"]
        cats[d] = sorted(idx, key=idx.get) if isinstance(idx, dict) else list(idx)
    values, status = doc.get("value", {}), doc.get("status", {})
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    if isinstance(status, list):
        status = {str(i): s for i, s in enumerate(status) if s}
    out = []
    for flat, v in values.items():
        rem, r = int(flat), {}
        for d, n in zip(reversed(ids), reversed(sizes)):
            r["period" if d == "time" else d] = cats[d][rem % n]
            rem //= n
        r["value"] = float(v)
        r["status"] = status.get(str(flat), "")
        out.append(r)
    return out


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]


def write_csv(path: Path, data: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in data:
            w.writerow({k: (f"{r[k]:.2f}".rstrip("0").rstrip(".") if k == "value" else r[k]) for k in fields})
