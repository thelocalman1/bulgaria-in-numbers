"""Read cell values from an .xlsx file with the standard library only.

Enough for NSI's statistical workbooks: shared strings, inline strings and
numbers. Formulas are read as their cached values. Styles and dates are ignored.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(f"{{{NS['m']}}}t"))


def read_workbook(data: bytes) -> dict[str, list[list]]:
    """Return {sheet name: rows}, each row a list of cell values (str, float or None)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        shared = [_text(si) for si in root.findall("m:si", NS)]
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    targets = {r.get("Id"): r.get("Target") for r in rels.findall("rel:Relationship", NS)}
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    out = {}
    for s in wb.find("m:sheets", NS).findall("m:sheet", NS):
        target = targets[s.get(f"{{{NS['r']}}}id")].lstrip("/")
        path = target if target.startswith("xl/") else "xl/" + target
        out[s.get("name")] = _read_sheet(z.read(path), shared)
    return out


def _read_sheet(xml: bytes, shared: list[str]) -> list[list]:
    root = ET.fromstring(xml)
    rows: list[list] = []
    for row in root.iter(f"{{{NS['m']}}}row"):
        r = int(row.get("r")) - 1
        while len(rows) <= r:
            rows.append([])
        cells = rows[r]
        for c in row.findall("m:c", NS):
            i = _col_index(c.get("r"))
            t = c.get("t", "n")
            v = c.find("m:v", NS)
            if t == "s":
                val = shared[int(v.text)] if v is not None else None
            elif t == "inlineStr":
                is_ = c.find("m:is", NS)
                val = _text(is_) if is_ is not None else None
            elif t in ("str", "e"):
                val = v.text if v is not None else None
            elif t == "b":
                val = bool(int(v.text)) if v is not None else None
            else:
                val = float(v.text) if v is not None and v.text not in (None, "") else None
            while len(cells) <= i:
                cells.append(None)
            cells[i] = val
    return rows
