"""Read the daily open-data archives of the Commission for Consumer Protection (KZP),
published on its "Kolko struva" portal, and turn them into median prices for a fixed
basket of staple foods. Pure functions; downloading is in fetch_basket.py.

Archive format (as published at https://kolkostruva.bg/opendata): a ZIP named
YYYY-MM-DD.zip holding one CSV per retailer (legal entity), named
"<brand>_<company number>.csv". Each CSV has seven columns in a fixed order:
settlement code (EKATTE), store, product name, retailer's product code, KZP product
group (1 to 101), regular retail price, promotional price. Prices are in euros.

How a basket price is worked out, for each item:
1. Take every row in the item's KZP product group from physical stores (rows whose store
   name says it is an online shop are left out). Duplicate rows for the same retailer,
   store and product code count once.
2. Use the regular shelf price, before any promotion.
3. Convert to the item's unit (1 liter, 1 kilogram or 10 eggs), using the pack size in
   the product name where the group allows a range of sizes. Rows whose name shows a pack
   size outside the group's definition are left out, because retailers sometimes file a
   product under the wrong group (a 2-liter bottle among the 1-liter milks, for example).
4. The item's price is the median of what is left: half of the price tags were higher
   and half were lower.
The basket total is the sum of the item prices, one unit of each.
"""
from __future__ import annotations

import csv
import io
import re
import statistics
import zipfile

# One unit of each item. "group" is the KZP product group number (Art. 68p of the
# Consumer Protection Act list); "kind" says how the price is converted:
#   fixed   the group is defined as exactly this size (1 kg, 1 l); price used as filed
# "exclude" drops names of a different product that retailers file in the same group.
#   loose   sold by weight, price is per kg as filed
#   weight  packs within a range; price converted to per kg from the pack size in the name
#   count   eggs; price converted to per 10 eggs from the count in the name
BASKET = [
    {"id": "bread", "group": 1, "name": "White bread", "unit": "1 kg", "kind": "weight", "range": (0.5, 1.0)},
    {"id": "flour", "group": 40, "name": "Flour, type 500", "unit": "1 kg", "kind": "fixed", "qty": (1.0, "kg")},
    {"id": "rice", "group": 35, "name": "Rice", "unit": "1 kg", "kind": "fixed", "qty": (1.0, "kg")},
    {"id": "beans", "group": 33, "name": "Dry beans", "unit": "1 kg", "kind": "fixed", "qty": (1.0, "kg")},
    {"id": "sugar", "group": 38, "name": "White sugar", "unit": "1 kg", "kind": "fixed", "qty": (1.0, "kg")},
    {"id": "oil", "group": 42, "name": "Sunflower oil", "unit": "1 liter", "kind": "fixed", "qty": (1.0, "l")},
    {"id": "milk", "group": 6, "name": "Fresh milk", "unit": "1 liter", "kind": "fixed", "qty": (1.0, "l")},
    {"id": "yogurt", "group": 7, "name": "Yogurt", "unit": "1 kg", "kind": "weight", "range": (0.37, 0.5)},
    {"id": "cheese", "group": 8, "name": "White brine cheese, loose", "unit": "1 kg", "kind": "loose"},
    {"id": "eggs", "group": 31, "name": "Eggs, size M", "unit": "10 eggs", "kind": "count", "range": (6, 10)},
    {"id": "chicken", "group": 15, "name": "Whole chicken, fresh", "unit": "1 kg", "kind": "loose"},
    {"id": "mince", "group": 25, "name": "Minced pork and beef", "unit": "1 kg", "kind": "loose"},
    {"id": "potatoes", "group": 61, "name": "Potatoes", "unit": "1 kg", "kind": "loose",
     "exclude": r"сладк|sweet|батат"},
    {"id": "onions", "group": 55, "name": "Onions", "unit": "1 kg", "kind": "loose"},
    {"id": "tomatoes", "group": 54, "name": "Tomatoes", "unit": "1 kg", "kind": "loose",
     "exclude": r"чери|cherry"},
    {"id": "apples", "group": 53, "name": "Apples", "unit": "1 kg", "kind": "loose"},
    {"id": "bananas", "group": 52, "name": "Bananas", "unit": "1 kg", "kind": "loose"},
]
GROUPS = {b["group"]: b for b in BASKET}

ONLINE = re.compile(r"онлайн|online|интернет|e-?shop|\.bg\b|\.com\b", re.I)
NUM = r"(\d+(?:[.,]\d+)?)"
MULTI = re.compile(NUM + r"\s*[xх×*]\s*" + NUM + r"\s*(кг|kg|гр?|g|мл|ml|л|l)\b\.?", re.I)
SIZE = re.compile(NUM + r"\s*(кг|kg|гр|г|g|мл|ml|л|l|ltr|литра?)(?![a-zа-я])", re.I)
COUNT = re.compile(r"(\d+)\s*(?:бр|броя|pcs|pc|шт)(?![a-zа-я])|(\d+)\s*(?:яйца|eggs)"
                   r"|(?<![a-zа-я])[MМ]\s*\(?(\d+)\)?(?![\d.,])", re.I)


def to_float(s: str) -> float | None:
    s = (s or "").strip().replace(",", ".")
    if not s or s.endswith("."):  # "3." is ambiguous (seen in real files), so it is rejected
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 else None


def pack_size(name: str) -> tuple[float, str] | None:
    """Total pack size from a product name, as (quantity, 'kg' or 'l'); None if not shown.
    A multipack such as '6x1.5л' returns its total (9.0, 'l')."""
    m = MULTI.search(name)
    if m:
        n, q, u = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", ".")), m.group(3)
        base = _base(q, u)
        return (round(n * base[0], 4), base[1])
    sizes = [_base(float(q.replace(",", ".")), u) for q, u in SIZE.findall(name)]
    if not sizes:
        return None
    # Names like "мляко 3% 1л" carry one size. With several (rare), use the largest.
    return max(sizes, key=lambda s: s[0])


def _base(q: float, u: str) -> tuple[float, str]:
    u = u.lower()
    if u in ("кг", "kg"):
        return (q, "kg")
    if u in ("г", "гр", "g"):
        return (q / 1000, "kg")
    if u in ("мл", "ml"):
        return (q / 1000, "l")
    return (q, "l")


def egg_count(name: str) -> int | None:
    m = COUNT.search(name)
    if not m:
        return None
    return int(m.group(1) or m.group(2) or m.group(3))


def unit_price(item: dict, name: str, price: float) -> float | None:
    """Price for one unit of the item, or None if the row does not fit the item."""
    if item.get("exclude") and re.search(item["exclude"], name, re.I):
        return None  # another product filed in the same group (sweet potatoes, cherry tomatoes)
    kind = item["kind"]
    if kind == "fixed":
        size = pack_size(name)
        if size is None:
            return price
        q, u = item["qty"]
        return price if size[1] == u and abs(size[0] - q) <= 0.02 * q else None
    if kind == "loose":
        size = pack_size(name)
        if size is None or (size[1] == "kg" and abs(size[0] - 1) <= 0.02):
            return price
        return None  # a packed product (e.g. 250 g cherry tomatoes) filed among loose ones
    if kind == "weight":
        size = pack_size(name)
        lo, hi = item["range"]
        if size is None or size[1] != "kg" or not lo - 1e-9 <= size[0] <= hi + 1e-9:
            return None
        return price / size[0]
    if kind == "count":
        n = egg_count(name)
        lo, hi = item["range"]
        if n is None or not lo <= n <= hi:
            return None
        return price / n * 10
    raise ValueError(kind)


def read_rows(raw: bytes):
    """Yield the seven columns of each data row of one retailer CSV."""
    text = raw.decode("utf-8-sig", errors="replace")
    header = text.split("\n", 1)[0]
    delim = ";" if header.count(";") > header.count(",") else ","
    if delim == ",":
        # Some files escape quotes inside names as ;" (seen in Lidl's files); a strict reader
        # would then merge thousands of lines. Turning ;" into an apostrophe fixes them.
        text = text.replace(';"', "'")
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    next(reader, None)  # header
    for row in reader:
        if len(row) >= 7:
            yield [c.strip() for c in row[:7]]


def parse_archive(data: bytes) -> dict:
    """Read one daily ZIP. Returns per-item unit prices plus coverage counts."""
    zf = zipfile.ZipFile(io.BytesIO(data))
    members = [n for n in zf.namelist() if n.lower().endswith(".csv")]
    prices = {b["id"]: [] for b in BASKET}
    stores_by_item = {b["id"]: set() for b in BASKET}
    retailers_by_item = {b["id"]: set() for b in BASKET}
    rows = 0
    all_stores = set()
    for n in members:
        info = zf.getinfo(n)
        if info.file_size > 200 * 1024 * 1024:
            raise ValueError(f"Member too large: {n} ({info.file_size} bytes)")
        retailer = n.rsplit("/", 1)[-1].rsplit(".", 1)[0].rsplit("_", 1)[-1] or n
        seen = set()
        for ekatte, store, name, code, group, regular, _promo in read_rows(zf.read(n)):
            rows += 1
            all_stores.add((retailer, store.lower()))
            if not group.isdigit() or int(group) not in GROUPS:
                continue
            if ONLINE.search(store):
                continue
            key = (store.lower(), code)
            if key in seen:
                continue
            seen.add(key)
            price = to_float(regular)
            if price is None:
                continue
            item = GROUPS[int(group)]
            up = unit_price(item, name, price)
            if up is None:
                continue
            prices[item["id"]].append(up)
            stores_by_item[item["id"]].add((retailer, store.lower()))
            retailers_by_item[item["id"]].add(retailer)
    items = {}
    for b in BASKET:
        p = prices[b["id"]]
        items[b["id"]] = {
            "value": round(statistics.median(p), 2) if p else None,
            "listings": len(p),
            "stores": len(stores_by_item[b["id"]]),
            "retailers": len(retailers_by_item[b["id"]]),
        }
    return {"files": len(members), "rows": rows, "stores": len(all_stores), "items": items}


def basket_total(items: dict) -> float | None:
    """Sum of the item prices; None if any item has no price."""
    vals = [items[b["id"]]["value"] for b in BASKET]
    return None if any(v is None for v in vals) else round(sum(vals), 2)
