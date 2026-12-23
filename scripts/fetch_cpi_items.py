"""Read single-item price changes (tomatoes, A95 petrol, ...) from NSI's monthly CPI press
release PDF, and store them in data/inflation/nsi_items.json.

NSI publishes these items only as sentences in the Bulgarian PDF attached to the final CPI
press release ("Инфлация и индекси на потребителските цени - <month> <year> година"), not in
a data file. We find the newest final release on https://www.nsi.bg/statistical-data/117,
download its PDF, convert it with pdftotext and read the lists "name - с X.X%" after fixed
lead-in phrases. English names come from the hand-kept data/inflation/nsi_item_names.csv.

Exit codes: 0 = OK, 1 = fetch failed, 2 = PDF could not be read (nothing written),
3 = data written but some item names have no English translation yet (those items are left
out until a name is added to the CSV). Any non-zero exit fails the step, which opens the
pipeline alert, so a person gets told.
"""
from __future__ import annotations

import csv
import http.client
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

DATA_DIR = ROOT / "data" / "inflation"
OUT = DATA_DIR / "nsi_items.json"
NAMES = DATA_DIR / "nsi_item_names.csv"
SITE = "https://www.nsi.bg"
LIST_PAGE = SITE + "/statistical-data/117"
# In March one release carries the final January data and February, titled "януари <year> година -
# окончателни данни и февруари <year> година"; its item lists are for February.
RELEASE_LINK = re.compile(r'href="(/press-release/inflaciya-i-indeksi-na-potrebitelskite-ceni-'
                          r'(?:yanuari-\d{4}-godina-okonchatelni-danni-i-)?'
                          r'([a-z]+)-(\d{4})-godina-(\d+))"')
MONTHS_BG = ["yanuari", "fevruari", "mart", "april", "may", "yuni", "yuli", "avgust",
             "septemvri", "oktomvri", "noemvri", "dekemvri"]
MONTHS_BG_TEXT = ["януари", "февруари", "март", "април", "май", "юни", "юли", "август",
                  "септември", "октомври", "ноември", "декември"]
SECTIONS = {  # key -> (lead-in phrase, sign of the change)
    "food_up": ("са увеличени цените на следните хранителни продукти:", 1),
    "food_down": ("Намалени са цените на следните хранителни продукти:", -1),
    "other_up": ("регистрирано увеличение на цените при:", 1),
    "other_down": ("регистрирано намаление на цените при:", -1),
    "health_up": ("Регистрирано е увеличение на цените на", 1),
}
ITEM = re.compile(r"(?:^|,)\s*([^,]+?)\s+[-–]\s+(?:със|с)\s+(\d{1,3}\.\d)%")


class ParseError(Exception):
    pass


def get(url: str, tries: int = 4) -> bytes:
    """Download with retries: nsi.bg sometimes cuts a response short (IncompleteRead)."""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bulgaria-in-numbers/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:
            if i == tries - 1:
                raise OSError(f"{url}: {e!r}") from e
            time.sleep(5 * (i + 1))


def latest_release(html: str) -> tuple[str, str]:
    """(url, 'YYYY-MM') of the newest final CPI release; flash releases have other slugs."""
    found = []
    for path, mon, year, num in RELEASE_LINK.findall(html):
        if mon in MONTHS_BG:
            found.append((int(year), MONTHS_BG.index(mon) + 1, int(num), path))
    if not found:
        raise ParseError("No final CPI press release linked from " + LIST_PAGE)
    y, m, _n, path = max(found)
    return SITE + path, f"{y}-{m:02d}"


def pdf_link(html: str) -> str:
    m = re.search(r'href="(/file/\d+/[^"]+\.pdf)"', html)
    if not m:
        raise ParseError("The press release page has no PDF.")
    return SITE + m.group(1)


def pdf_text(data: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], check=True,
                              capture_output=True, text=True).stdout


def parse(text: str, period: str) -> dict[str, list[dict]]:
    t = re.sub(r"\s+", " ", text)
    y, m = period.split("-")
    if f"месец {MONTHS_BG_TEXT[int(m) - 1]} {y} г." not in t:
        raise ParseError(f"The PDF does not mention 'месец {MONTHS_BG_TEXT[int(m) - 1]} {y} г.'")
    out = {}
    for key, (lead, sign) in SECTIONS.items():
        i = t.find(lead)
        if i < 0:
            raise ParseError(f"Lead-in not found: {lead!r}")
        seg = t[i + len(lead):i + len(lead) + 4000]
        stop = re.search(r"и други\.|%\.", seg)
        if not stop:
            raise ParseError(f"No end of the list after {lead!r}")
        seg = seg[:stop.end()]
        items = [{"bg": re.sub(r"^и ", "", n.strip(" ,")), "value": sign * float(v)}
                 for n, v in ITEM.findall(seg)]
        if len(items) < (3 if key == "health_up" else 5):
            raise ParseError(f"Only {len(items)} items read after {lead!r}")
        for it in items:
            if not 0 <= abs(it["value"]) <= 80 or len(it["bg"]) > 90:
                raise ParseError(f"Implausible item {it}")
        out[key] = items
    return out


def names() -> dict[str, dict]:
    with NAMES.open(newline="") as f:
        return {r["bg"]: r for r in csv.DictReader(f)}


def run(list_html: str, fetch, now: datetime) -> tuple[dict, list[str]]:
    url, period = latest_release(list_html)
    pdf = pdf_link(fetch(url).decode("utf-8", "replace"))
    lists = parse(pdf_text(fetch(pdf)), period)
    known, missing = names(), []
    for items in lists.values():
        for it in items:
            n = known.get(it["bg"])
            if n:
                it["en"], it["tag"] = n["en"], n["tag"]
            else:
                missing.append(it["bg"])
    lists = {k: [it for it in v if "en" in it] for k, v in lists.items()}
    return {"period": period, "release_url": url, "pdf_url": pdf,
            "retrieved": now.strftime("%Y-%m-%d"), **lists}, missing


def main() -> int:
    try:
        list_html = get(LIST_PAGE).decode("utf-8", "replace")
    except OSError as e:
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    try:
        data, missing = run(list_html, get, datetime.now(timezone.utc))
    except OSError as e:
        print(f"FETCH FAILED: {e}", file=sys.stderr)
        return 1
    except (ParseError, subprocess.CalledProcessError) as e:
        print(f"COULD NOT READ NSI PRESS RELEASE PDF: {e}", file=sys.stderr)
        return 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    n = sum(len(v) for k, v in data.items() if isinstance(v, list))
    print(f"NSI items {data['period']}: {n} items from {data['pdf_url']}")
    if missing:
        print("NEW ITEM NAMES without English translation (add them to data/inflation/"
              f"nsi_item_names.csv): {missing}", file=sys.stderr)
        return 3
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
