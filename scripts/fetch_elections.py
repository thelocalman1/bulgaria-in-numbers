"""Fetch national election results and turnout from Bulgaria's Central Election Commission
(CIK, results.cik.bg), check them and store them.

CIK publishes one results page per national vote (rezultati/index.html), with the national
totals for each party or candidate pair and the national protocol (voters on the lists, voters
who signed, valid and invalid ballots). The list of votes is read from CIK's results index, so
a new election is picked up by itself once CIK has its page up.

Covered: elections for the National Assembly, President and European Parliament since 2021
(older pages use other layouts). Local elections and referendums are left out.

Only final results are stored: a vote whose national protocol shows fewer polling stations
reporting than exist (still counting on election night) is skipped until the count is complete.
When the Constitutional Court changed a result (pe202410 after decision 33/2024), CIK's page
with the corrected figures (slug ending in _ks) replaces the original.

Turnout is our calculation from CIK's protocol: voters who signed the lists (including people
added on election day), divided by voters on the lists plus people added on election day.

Exit codes: 0 = data OK, 1 = fetch failed, 2 = validation failed (nothing written).
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

BASE = "https://results.cik.bg/"
DATA_DIR = ROOT / "data" / "elections"
RESULTS_CSV = DATA_DIR / "results.csv"
TURNOUT_CSV = DATA_DIR / "turnout.csv"
META_PATH = DATA_DIR / "meta.json"
UA = {"User-Agent": "bulgaria-in-numbers/1.0 (+https://bulgariainnumbers.eu)"}
FIRST_YEAR = 2021
RESULT_FIELDS = ["election", "date", "kind", "round", "number", "name", "nominated_by", "votes", "share", "seats"]
TURNOUT_FIELDS = ["election", "date", "kind", "round", "registered", "added", "voted", "turnout",
                  "invalid", "none_of_the_above", "none_share", "valid_for_parties", "url"]
SLUG_RE = re.compile(r'href="(?:https?://results\.cik\.bg)?/?((?:pe|ns|pi|pvr|pvrns|europe)\d{4}(?:\d{2})?'
                     r'(?:_\d{2})?(?:_ks)?(?:/tur[12])?)/rezultati/index\.html"')
MONTHS = {"януари": 1, "февруари": 2, "март": 3, "април": 4, "май": 5, "юни": 6, "юли": 7,
          "август": 8, "септември": 9, "октомври": 10, "ноември": 11, "декември": 12}
TURNOUT_RANGE = (20.0, 90.0)
REGISTERED_RANGE = (5_000_000, 8_000_000)
SEATS = {"parliament": 240, "europe": 17}


class ValidationError(Exception):
    pass


def get(url: str, tries: int = 3) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            if i == tries - 1 or code in (403, 404):
                raise
            print(f"CIK request failed ({e}); trying again.")
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


class _Page(HTMLParser):
    """Collects the page title (h1), h3 headings and every table as rows of cell text,
    in document order: items are ("h1"|"h3", text) or ("table", class, rows)."""

    def __init__(self):
        super().__init__()
        self.items, self._text, self._tag = [], None, None
        self._table = self._row = self._cell = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self._cell is not None:
            self._cell.append("\n")      # a tag inside a cell starts a new line of its text
        if tag in ("h1", "h3") and self._table is None:
            self._tag, self._text = tag, []
        elif tag == "table":
            self._table = (a.get("class") or "", [])
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == self._tag and self._text is not None:
            self.items.append((tag, " ".join("".join(self._text).split())))
            self._tag = self._text = None
        elif tag in ("td", "th") and self._cell is not None:
            lines = (" ".join(x.split()) for x in "".join(self._cell).split("\n"))
            self._row.append("\n".join(x for x in lines if x))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self._table[1].append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.items.append(("table", *self._table))
            self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)
        elif self._text is not None:
            self._text.append(data)


def _int(s: str) -> int:
    return int(re.sub(r"[^\d]", "", s))


def slugs(index_html: str) -> list[str]:
    """National votes listed on CIK's results index, since FIRST_YEAR, oldest first. A court-
    corrected page (_ks) replaces its original."""
    found = []
    for s in SLUG_RE.findall(index_html):
        if s not in found:
            found.append(s)
    out = []
    for s in found:
        year = int(re.search(r"\d{4}", s).group())
        if year < FIRST_YEAR:
            continue
        base = s.split("/")[0]
        if not base.endswith("_ks") and any(f.split("/")[0] == base + "_ks" for f in found):
            continue
        out.append(s)
    return sorted(out, key=lambda s: (re.search(r"\d{4}(\d{2})?", s).group(), s))


DATE_RE = re.compile(r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(\d{4})")


def page_date(title: str) -> str:
    m = DATE_RE.search(title.lower())
    if not m:
        raise ValidationError(f"No date in the page title {title!r}.")
    return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"


def runoff_date(first: str, opendata_html: str) -> str | None:
    """Recent second-round pages repeat the first round's date in their title; the open data
    page names the runoff's own date. The earliest date 1 to 21 days after the first round."""
    from datetime import date
    d0 = date.fromisoformat(first)
    found = []
    for m in DATE_RE.finditer(opendata_html.lower()):
        d = date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        if 1 <= (d - d0).days <= 21:
            found.append(d)
    return min(found).isoformat() if found else None


def _kind(heading: str, header: list[str], slug: str, i: int) -> str:
    if any("Кандидатска двойка" in c for c in header) or "президент" in heading.lower() and "народни" not in heading.lower():
        return "president"
    if slug.startswith("europe") and i == 0:
        return "europe"
    return "parliament"


def _protocol(rows: list[list[str]]) -> dict:
    """Voters on the lists, added on the day and who signed, plus ballot counts, from CIK's
    national protocol table. Labels differ a little between elections, so match on words."""
    out = {}
    for r in rows:
        if len(r) < 2 or not re.search(r"\d", r[1]):
            continue
        label, n = " ".join(r[0].split()).lower(), _int(r[1])
        if "брой на избирателите в избирателните списъци" in label and "registered" not in out:
            out["registered"] = n
            if "включително" in label:
                out["added_included"] = True
        elif "вписани в допълнителните страници" in label and "added" not in out:
            out["added"] = n
        elif "брой на гласувалите избиратели" in label and "voted" not in out:
            out["voted"] = n
        elif "брой на сик, предали протокол" in label:
            out["stations_reported"] = n
        elif re.match(r"^б\. брой на сик", label):
            out["stations"] = n
        elif "недействителни" in label:
            out["invalid"] = n           # the last such line is the paper and machine total
        elif "не подкрепям никого" in label and ("бюлетините с отбелязан" in label or "общ" in label
                                                  or "сума" in label):
            out["none"] = n
    return out


def parse(html_text: str, slug: str, opendata_html: str = "") -> tuple[list[dict], list[dict]]:
    """(results rows, turnout rows) for one CIK results page. For a second round, the open
    data page is used to find the runoff's own date."""
    p = _Page()
    p.feed(html_text)
    title = next((t for k, t in p.items if k == "h1" and re.search(r"\d{4}", t)), "")
    d = page_date(title)
    rnd = int(slug[-1]) if "/tur" in slug else 1
    if rnd == 2 and opendata_html:
        d = runoff_date(d, opendata_html) or d
    heading, tables, protocols = "", [], []
    for it in p.items:
        if it[0] == "h3":
            heading = it[1]
        elif it[0] == "table":
            rows = it[2]
            if rows and rows[0] and rows[0][0].strip() == "№":
                tables.append((heading, rows))
            elif any("КОНСТАТИРА" in (r[0] if r else "") for r in rows[:3]):
                protocols.append(rows)
    if not tables:
        raise ValidationError(f"{slug}: no results table.")
    if len(protocols) != len(tables):
        raise ValidationError(f"{slug}: {len(tables)} results tables but {len(protocols)} protocols.")
    results, turnout = [], []
    for i, ((h, rows), prot) in enumerate(zip(tables, protocols)):
        kind = _kind(h, rows[0], slug, i)
        pr = _protocol(prot)
        if pr.get("stations") and pr.get("stations_reported", 0) < pr["stations"]:
            raise ValidationError(f"{slug}: count not complete ({pr.get('stations_reported')} of "
                                  f"{pr['stations']} polling stations).")
        for key in ("registered", "voted"):
            if key not in pr:
                raise ValidationError(f"{slug} {kind}: no '{key}' line in the protocol.")
        added = 0 if pr.get("added_included") else pr.get("added", 0)
        base = pr["registered"] + added
        valid = 0
        for r in rows[1:]:
            r = [" ".join(c.split()) if j != 1 else c for j, c in enumerate(r)]
            if len(r) < 4 or not r[0] or not re.search(r"\d", r[2]):
                continue                       # spacer rows and preference sub-rows
            if r[0] == "-":
                pr["none"] = _int(r[2])        # "I support no one", CIK's national total
                # In 2021 CIK's shares also counted these votes, so the parties' shares add up
                # to 100% minus this one.
                pr["none_share"] = float(r[3].rstrip("%")) if re.search(r"\d", r[3]) else 0.0
                continue
            share = r[3].rstrip("%").strip()
            seats = r[4] if len(r) > 4 else ""
            results.append({"election": slug, "date": d, "kind": kind, "round": rnd, "number": r[0],
                            "name": r[1].split("\n")[0], "nominated_by": " ".join(r[1].split("\n")[1:]), "votes": _int(r[2]),
                            "share": float(share) if share else "", "seats": _int(seats) if seats.strip() else ""})
            valid += _int(r[2])
        turnout.append({"election": slug, "date": d, "kind": kind, "round": rnd,
                        "registered": pr["registered"], "added": added, "voted": pr["voted"],
                        "turnout": round(pr["voted"] / base * 100, 2), "invalid": pr.get("invalid", ""),
                        "none_share": pr.get("none_share", 0.0),
                        "none_of_the_above": pr.get("none", ""), "valid_for_parties": valid,
                        "url": f"{BASE}{slug}/rezultati/index.html"})
    return results, turnout


def validate(results: list[dict], turnout: list[dict], old_turnout: list[dict]) -> list[str]:
    if not turnout:
        raise ValidationError("No elections read.")
    for t in turnout:
        if not TURNOUT_RANGE[0] <= t["turnout"] <= TURNOUT_RANGE[1]:
            raise ValidationError(f"Turnout outside {TURNOUT_RANGE}: {t}.")
        if not REGISTERED_RANGE[0] <= t["registered"] <= REGISTERED_RANGE[1]:
            raise ValidationError(f"Voters on the lists outside {REGISTERED_RANGE}: {t}.")
        rows = [r for r in results if r["election"] == t["election"] and r["kind"] == t["kind"]]
        if len(rows) < 2:
            raise ValidationError(f"{t['election']} {t['kind']}: fewer than two parties or candidates.")
        seats = sum(r["seats"] for r in rows if r["seats"] != "")
        if t["kind"] in SEATS and seats and seats != SEATS[t["kind"]]:
            raise ValidationError(f"{t['election']} {t['kind']}: seats add up to {seats}, not {SEATS[t['kind']]}.")
        shares = sum(r["share"] for r in rows if r["share"] != "") + float(t.get("none_share") or 0)
        if not 98.5 <= shares <= 101.5:
            raise ValidationError(f"{t['election']} {t['kind']}: shares add up to {shares:.2f}%.")
    notes = []
    new = {(t["election"], t["kind"]): t for t in turnout}
    for o in old_turnout:
        n = new.get((o["election"], o["kind"]))
        base = o["election"].split("/")[0]
        replaced = any(k[0].split("/")[0] == base + "_ks" for k in new)
        if n is None and not replaced:
            raise ValidationError(f"Previously stored election disappeared: {o['election']} {o['kind']}.")
        if n and abs(float(o["turnout"]) - n["turnout"]) > 0.005:
            notes.append(f"Turnout changed for {o['election']} {o['kind']}: {o['turnout']} -> {n['turnout']}")
    return notes


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        index = get(BASE)
    except Exception as e:  # noqa: BLE001
        print(f"FETCH FAILED: {e}\nURL: {BASE}", file=sys.stderr)
        return 1
    found = slugs(index)
    results, turnout, skipped = [], [], []
    for s in found:
        url = f"{BASE}{s}/rezultati/index.html"
        try:
            page = get(url)
        except Exception as e:  # noqa: BLE001
            print(f"FETCH FAILED: {e}\nURL: {url}", file=sys.stderr)
            return 1
        opendata = ""
        if s.endswith("/tur2"):
            try:
                opendata = get(f"{BASE}{s}/opendata/index.html")
            except Exception as e:  # noqa: BLE001  the date falls back to the results page title
                print(f"No open data page for {s} ({e}).")
        try:
            r, t = parse(page, s, opendata)
        except ValidationError as e:
            if "count not complete" in str(e):
                print(f"Skipped for now: {e}")
                skipped.append(s)
                continue
            print(f"VALIDATION FAILED: {e}", file=sys.stderr)
            return 2
        results += r
        turnout += t
        time.sleep(1)
    old = []
    if TURNOUT_CSV.exists():
        with TURNOUT_CSV.open(newline="") as f:
            old = [o for o in csv.DictReader(f) if o["election"] not in skipped]
    try:
        notes = validate(results, turnout, old)
    except ValidationError as e:
        print(f"VALIDATION FAILED: {e}", file=sys.stderr)
        return 2
    _write(RESULTS_CSV, results, RESULT_FIELDS)
    _write(TURNOUT_CSV, sorted(turnout, key=lambda t: (t["date"], t["kind"])), TURNOUT_FIELDS)
    meta = {"institution": "Central Election Commission (CIK)", "index_url": BASE,
            "elections": found, "skipped_incomplete": skipped, "retrieved": now.strftime("%Y-%m-%d")}
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for n in notes:
        print(n)
    for t in turnout:
        print(f"{t['date']} {t['kind']} round {t['round']}: turnout {t['turnout']}%")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
