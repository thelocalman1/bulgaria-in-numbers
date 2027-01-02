"""Square posters for social media, at least three for every page with figures and every article.

Run after build_site.py. The script reads the pages in site/embed/, where build_site.py puts every
chart, ranking, map and headline figure, and redraws each one as a bold 1440x1440 poster: one big
number, a few words and a simple graph. The numbers are the ones printed on the site, and the words
("Third highest in the EU", "Lowest since 2008") are worked out from them here. A new page or article
gets its posters without any change to this file, as long as its charts go through embed.py.

Output: private/social-images/<name>.png and gallery.html, which has a caption for each picture. They
are not part of the public site: only the owner sees them, at /my-images/. Every run draws all of
them again under the same names, so a new figure replaces the old picture. A poster whose text does not fit is left out and the run is flagged.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chrome_pipe import Chrome  # noqa: E402
from common import ROOT, SITE_DIR  # noqa: E402
from eurostat import COUNTRY, EU_MEMBERS  # noqa: E402
from social_cards import find_chrome, png_size  # noqa: E402

# Outside site/, so never part of the public website. deploy_ftps.py uploads this folder next to
# public_html and /my-images/ (templates/my_images.php) shows it to the signed-in owner only.
OUT_DIR = ROOT / "private" / "social-images"
SITE_URL = "https://bulgariainnumbers.eu"
SIZE, SCALE = 1200, 1.2          # CSS pixels; pictures come out 1440x1440
MIN_IMAGES = 3                   # per page
# The website's own colors: its blue with white, and the red and green of the charts and the logo in
# the shade the site uses on dark backgrounds. As on the site, red means higher and green lower.
BLUE, BAR, SOFT, WHITE, INK = "#2338D4", "#7D8EFF", "#D3D9FF", "#fff", "#10133A"
RED, GREEN = "#FF6B57", "#3CC49A"
HOT, ALT = "var(--hot)", "var(--alt)"  # set for each poster by its tone, see poster()
LINES = [HOT, WHITE, "#A9B5FF", ALT]
LEFT, RIGHT, TOP, BASE = 60, 1140, 540, 1070    # the graph area of a poster
EU = {COUNTRY[g] for g in EU_MEMBERS}
ORDINAL = ["", "", "Second ", "Third ", "Fourth ", "Fifth ", "Sixth ", "Seventh ", "Eighth ", "Ninth ", "Tenth "]
INSTITUTIONS = [("eurostat", "Eurostat"), ("ministry of interior", "Ministry of Interior"), ("mvr", "Ministry of Interior"),
                ("national statistical institute", "NSI"), ("nsi", "NSI"), ("bulgarian national bank", "BNB"),
                ("weekly oil bulletin", "European Commission"), ("european commission", "European Commission"),
                ("central election commission", "Central Election Commission"),
                ("national social security institute", "National Social Security Institute"),
                ("commission for consumer protection", "Commission for Consumer Protection"),
                ("kevr", "KEVR"), ("council of ministers", "Council of Ministers"), ("ibex", "IBEX"),
                ("ember", "Ember"), ("citub", "CITUB")]
esc = html.escape


# --- reading the site's own pages -------------------------------------------------------------

class Node:
    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag, self.attrs, self.parent, self.kids = tag, attrs, parent, []

    def has(self, cls: str) -> bool:
        return cls in (self.attrs.get("class") or "").split()

    def all(self, cls: str = "", tag: str = "") -> list["Node"]:
        out = []
        for k in self.kids:
            if isinstance(k, Node):
                if (not cls or k.has(cls)) and (not tag or k.tag == tag):
                    out.append(k)
                out.extend(k.all(cls, tag))
        return out

    def one(self, cls: str = "", tag: str = "") -> "Node | None":
        return next(iter(self.all(cls, tag)), None)

    def text(self) -> str:
        return re.sub(r"\s+", " ", "".join(k if isinstance(k, str) else k.text() for k in self.kids)).strip()


class Tree(HTMLParser):
    VOID = {"br", "img", "meta", "link", "input", "hr", "line", "rect", "path", "circle"}

    def __init__(self, page: str):
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node("", {}, None)
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        n = Node(tag, dict(attrs), self.at)
        self.at.kids.append(n)
        # chart.py writes both <rect .../> and <rect><title>..</title></rect>, so a void SVG tag is
        # only closed by handle_startendtag or by its end tag.
        if tag not in self.VOID or tag == "rect":
            self.at = n

    def handle_startendtag(self, tag, attrs):
        self.at.kids.append(Node(tag, dict(attrs), self.at))

    def handle_endtag(self, tag):
        n = self.at
        while n.parent and n.tag != tag:
            n = n.parent
        if n.parent:
            self.at = n.parent

    def handle_data(self, data):
        self.at.kids.append(data)


def number(s: str) -> float | None:
    """The number in a printed value: '−€9.2 bn' -> -9.2, '€16,201' -> 16201, '11.4c' -> 11.4."""
    m = re.search(r"([−-]?)[€$]?(\d[\d,]*(?:\.\d+)?)", s)
    return (-1 if m.group(1) else 1) * float(m.group(2).replace(",", "")) if m else None


def width(li: Node) -> str:
    """The bar's printed length: finer than the rounded value, so it tells real ties apart."""
    i = li.one(tag="i")
    m = re.search(r"width:([\d.]+)%", i.attrs.get("style", "")) if i else None
    return m.group(1) if m else ""


MONTHS = "January February March April May June July August September October November December".split()
_M = "(?:" + "|".join(m if len(m) < 4 else f"{m[:3]}(?:{m[3:]})?" for m in MONTHS) + ")"
_P = rf"(?:[QH]\d \d{{4}}|{_M} \d{{1,2}},? \d{{4}}|(?:{_M} to )?{_M} \d{{4}}|\d{{4}})"
SPAN = re.compile(rf",? (?:from )?(?:week of )?{_P} to (?:week of )?{_P}(?=$|[ ,)])")


def short_title(t: str) -> str:
    """The chart title without its date range, which the graph's own axis shows."""
    return SPAN.sub("", t).strip(" ,").removesuffix(" on")


def dated(label: str) -> bool:
    """False for running totals ('End of January', 'Month 3 with the euro'), which only ever grow."""
    return bool(re.search(r"\d{4}|^[A-Z][a-z]{2} \d", label))


def within(label: str) -> str:
    """A period inside a sentence: 'Week of July 20, 2026' -> 'the week of July 20, 2026'."""
    return re.sub(r"^(Week|End) of", lambda m: f"the {m.group(1).lower()} of", label)


def when(label: str) -> str:
    day = re.search(rf"\d{{1,2}} {_M} \d{{4}}|{_M} \d{{1,2}}(,|$)", label) and not label.startswith("Week")
    return ("on " if day else "in ") + within(label)


def minus(text: str) -> str:
    return re.sub(r"^-(?=[€\d])", "−", text)


def institutions(credit: str) -> str:
    low, out = credit.lower(), []
    for key, name in INSTITUTIONS:
        if re.search(rf"\b{key}\b", low) and name not in out:
            out.append(name)
    return ", ".join(out[:3]) or credit.split(",")[0]


# --- the words --------------------------------------------------------------------------------

def place(rows: list[tuple[str, float, str]], i: int, change: bool, group: str) -> str:
    """'Third highest in the EU' for row i of a sorted list; '... of 26 EU countries' if some are missing."""
    me = rows[i]
    tied = sum(1 for r in rows if r is not me and r[1:] == me[1:])
    above = sum(1 for r in rows if r[1] > me[1] or (r[1] == me[1] and r[2] != me[2] and _before(rows, r, me)))
    below = len(rows) - 1 - tied - above
    high = above <= below
    n = (above if high else below) + 1
    word = "highest" if high else "lowest"
    if change and high and me[1] > 0:
        word = "biggest rise"
    elif change and not high and me[1] < 0:
        word = "biggest fall"
    s = (ORDINAL[n] if n < len(ORDINAL) else f"{n}{_suffix(n)} ") + word
    return ("Joint " + s.lower() if tied else s[0].upper() + s[1:]) + " " + group


def _before(rows, r, me) -> bool:
    """Same printed value, different bar length: the list's own order says which is higher."""
    down = rows[0][1] >= rows[-1][1]
    return (rows.index(r) < rows.index(me)) == down


def _suffix(n: int) -> str:
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def trend_words(pts: list[tuple[str, float, str]], other: tuple[str, float, str] | None, forecast: bool) -> str:
    """What the last point of a line means, from the points themselves."""
    _lab, last, _t = pts[-1]
    if other and not forecast and re.match(r"(EU|EU average|Euro area)(,|$)", other[0]):
        name = "the euro area’s" if other[0].startswith("Euro area") else "the EU’s"
        if other[1] != last:
            return f"{'Above' if last > other[1] else 'Below'} {name} {other[2]}"
    if other and not dated(_lab):
        return f"{other[0]}: {other[2]}"
    before = pts[:-1]
    if len(pts) >= 8 and not forecast and dated(_lab):
        far = max(4, len(pts) // 5)
        for word, beats in (("Highest", lambda v: v >= last), ("Lowest", lambda v: v <= last)):
            hit = next((i for i in range(len(before) - 1, -1, -1) if beats(before[i][1])), None)
            if hit is None:
                return f"{word} since at least {within(pts[0][0])}"
            if len(before) - hit > far:
                return f"{word} since {within(before[hit][0])}"
    lab, first, text = pts[0]
    if first == last:
        return f"Same as {when(lab)}"
    return f"{'Up' if last > first else 'Down'} from {text} {when(lab)}"


# --- drawing ----------------------------------------------------------------------------------

def bar(x: float, y0: float, y1: float, w: float, color: str) -> str:
    top, h = min(y0, y1), max(abs(y0 - y1), 2)
    return f'<rect x="{x:.1f}" y="{top:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{min(4, h / 2):.1f}" fill="{color}"/>'


def label(x: float, y: float, s: str, color: str = WHITE, anchor: str = "start", cls: str = "l") -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" fill="{color}" text-anchor="{anchor}">{esc(s)}</text>'


def columns(rows: list[tuple[str, float, str]], hot: int, also: set[int] = frozenset()) -> str:
    """One column per row, lowest on the left, names inside the columns; `hot` is highlighted."""
    order = sorted(range(len(rows)), key=lambda i: (rows[i][1], i))
    vals = [r[1] for r in rows]
    lo, hi = min(0, *vals), max(0, *vals)
    top, base = TOP + 60, BASE
    slot = (RIGHT - LEFT) / len(rows)
    w, size = slot * .9, min(25, slot * .56)
    need = {r[0]: len(r[0]) * size * .56 + 26 for r in rows}
    px = (base - top) / ((hi - lo) or 1)
    zero = base + lo * px
    if lo < 0:  # leave room for the names that stand on the free side of the zero line
        while True:
            up = max([hi * px] + [need[r[0]] for r in rows if r[1] < 0 and -r[1] * px <= need[r[0]]])
            down = max([-lo * px] + [need[r[0]] for r in rows if r[1] >= 0 and r[1] * px <= need[r[0]]])
            if up + down <= base - top or px * (hi - lo) < 150:
                break
            px *= .97
        zero = top + up
    y = lambda v: zero - v * px
    out = []
    for k, i in enumerate(order):
        name, v, text = rows[i]
        x, h = LEFT + k * slot + (slot - w) / 2, abs(y(v) - y(0))
        color = HOT if i == hot else WHITE if i in also else BAR
        out.append(bar(x, y(0), y(v), w, color))
        inside = h > need[name]
        ink = INK if inside else WHITE if color == BAR else color
        # Names stand on the zero line inside their column, or on the free side of it.
        if inside:
            ty, anchor = (y(0) - 14, "start") if v >= 0 else (y(0) + 14, "end")
        elif lo < 0:
            ty, anchor = (y(0) + 12, "end") if v >= 0 else (y(0) - 12, "start")
        else:
            ty, anchor = y(v) - 12, "start"
        out.append(f'<text transform="translate({x + w / 2 + size * .35:.1f} {ty:.1f}) rotate(-90)" class="n" '
                   f'style="font-size:{size:.1f}px" fill="{ink}" text-anchor="{anchor}">{esc(name)}</text>')
    # The value over the highlighted column, and over the highest one.
    def tag(i: int, color: str, taken: float | None = None, name: str = "") -> float:
        k = order.index(i)
        text = rows[i][2]
        name = name or rows[i][0]
        s = f"{name} {text}"
        half = len(s) * 9.4
        cx = min(max(LEFT + (k + .5) * slot, LEFT + half), RIGHT - half)
        # Clear every column (and name above a short one) the label runs over.
        reach = [j for j in range(len(order)) if abs(LEFT + (j + .5) * slot - cx) < half + slot]
        tops = []
        for j in reach:
            nm, vv, _t = rows[order[j]]
            free = lo < 0 and vv < 0 or lo >= 0
            up = min(y(vv), y(0))
            tops.append(up - (need[nm] if abs(y(vv) - y(0)) <= need[nm] and free else 0))
        ly = min(tops) - 18
        if taken is not None and abs(ly - taken) < 44:
            ly = taken - 46
        out.append(label(cx, ly, s, color, "middle"))
        return ly
    used = tag(hot, HOT)
    peak = max(range(len(rows)), key=lambda i: (rows[i][1], i == hot))
    if peak != hot and rows[peak][1] != rows[hot][1] and not (rows[peak][1] < 0):
        level = sorted(r[0] for r in rows if r[2] == rows[peak][2])
        tag(peak, WHITE, used, ", ".join(level) if len(level) == 2 else "")
    return "".join(out)


def rows_chart(rows: list[tuple[str, float, str]], hot: int, pairs: list[tuple[float, str]] | None = None) -> str:
    """Horizontal bars, for names that are too long for columns. pairs adds a second bar to each row."""
    n, top = len(rows), TOP - 30
    step = min(150, (BASE - top) / n)
    size = min(32, step * .52)
    names = min(480, max(len(r[0]) for r in rows) * size * .53 + 20)
    vals = [r[1] for r in rows] + [p[0] for p in pairs or []]
    lo, hi = min(0, *vals), max(0, *vals)
    room = max(len(r[2]) for r in rows) * size * .62 + 24
    x0 = LEFT + names + (room if lo < 0 else 0)
    sc = (RIGHT - room - x0) / ((hi - lo) or 1)
    zero, out = x0 - lo * sc, []
    for k, (name, v, text) in enumerate(rows):
        y, color = top + k * step, HOT if k == hot else BAR
        ink = HOT if k == hot else WHITE
        most = int(names / (size * .53))
        short = re.search(r"\(([A-Z][A-Z-]+)\)$", name)
        if short and len(name) > most:  # a party's own abbreviation reads better than a cut name
            name = short.group(1)
        shown = name if len(name) <= most else name[:most - 1].rstrip() + "…"
        out.append(label(LEFT, y + step * .5 + size * .34, shown, ink, cls="n").replace('class="n"', f'class="n" style="font-size:{size:.0f}px"'))
        bars = [(v, text, color)] + ([(pairs[k][0], pairs[k][1], WHITE)] if pairs else [])
        h = step * .76 / len(bars)
        for j, (bv, bt, bc) in enumerate(bars):
            by = y + step * .12 + j * h
            out.append(f'<rect x="{min(zero, zero + bv * sc):.1f}" y="{by:.1f}" width="{max(3, abs(bv * sc)):.1f}" height="{h - (3 if pairs else 0):.1f}" rx="4" fill="{bc}"/>')
            tx, an = (zero + bv * sc + 12, "start") if bv >= 0 else (zero + bv * sc - 12, "end")
            fs = min(size, h * .95)
            out.append(label(tx, by + h * .5 + fs * .32, bt, ink if not pairs else SOFT if bc == BAR else bc, an, "v").replace('class="v"', f'class="v" style="font-size:{fs:.0f}px"'))
    return "".join(out)


def even_ticks(ticks: list[tuple[float, str]], lo: float, hi: float) -> list[tuple[float, str]]:
    """Every tick, or every second, third ... counted back from the last one, so the steps stay equal."""
    for step in range(1, len(ticks) + 1):
        out = [(min(max(x, lo + len(t) * 6.8), hi - len(t) * 6.8), t) for x, t in ticks[::-1][::step]][::-1]
        if all(b[0] - a[0] > (len(a[1]) + len(b[1])) * 6.8 + 14 for a, b in zip(out, out[1:])):
            return out
    return []


def line_graph(ch: dict) -> str:
    """The site's line chart at poster size, from the same coordinates."""
    ys = [t[0] for t in ch["yticks"]]
    y0, y1 = min(ys), max(ys)
    allx = [p[0] for s in ch["series"] for p in s["pts"]]
    x0, x1 = min(allx), max(allx)
    def end(s):
        p = s["pts"][-1]
        return p[3] if p[0] >= x1 - .5 else f"{p[3]} ({p[2]})"

    def split(name):  # a long name takes two lines
        cut = min((i for i, c in enumerate(name) if c == " "), key=lambda i: abs(i - len(name) / 2), default=0)
        return [name[:cut], name[cut + 1:]] if len(name) > 18 and cut else [name]
    one = len(ch["series"]) == 1
    wide = 0 if one else max(max(len(n) for s in ch["series"] for n in split(s["name"])) * 15.5,
                               max(len(end(s)) for s in ch["series"]) * 18.5) + 24
    r = RIGHT - max(wide, 14)
    left = LEFT + max(len(t[1]) for t in ch["yticks"]) * 13 + 14
    X = lambda x: left + (x - x0) / ((x1 - x0) or 1) * (r - left)
    base = BASE - 40
    Y = lambda y: TOP + (y - y0) / ((y1 - y0) or 1) * (base - TOP)
    out = []
    for y, t in ch["yticks"]:
        zero = number(t) == 0
        out.append(f'<path d="M{left} {Y(y):.1f}H{r}" stroke="{SOFT if zero else BAR}" stroke-width="{2.5 if zero else 1.5}" opacity="{1 if zero else .75}"/>')
        out.append(label(left - 14, Y(y) + 8, t, SOFT, "end", "t"))
    for cx, t in even_ticks([(X(x), t) for x, t in ch["xticks"]], left - 10, r + 10):
        out.append(label(cx, BASE, t, SOFT, "middle", "t"))
    if one:
        p = ch["series"][0]["pts"]
        z = next((Y(y) for y, t in ch["yticks"] if number(t) == 0), None)
        if z is not None:
            d = " ".join(f"L{X(a[0]):.1f} {Y(a[1]):.1f}" for a in p)
            out.append(f'<path d="M{X(p[0][0]):.1f} {z:.1f} {d} L{X(p[-1][0]):.1f} {z:.1f}Z" fill="{HOT}" opacity=".16"/>')
    labels = []
    for i in range(len(ch["series"]) - 1, -1, -1):
        s, c = ch["series"][i], LINES[i % len(LINES)]
        p = s["pts"]
        d = "M" + "L".join(f"{X(a[0]):.1f} {Y(a[1]):.1f}" for a in p)
        out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{9 if i == 0 else 6}" stroke-linejoin="round" stroke-linecap="round"/>')
        out.append(f'<circle cx="{X(p[-1][0]):.1f}" cy="{Y(p[-1][1]):.1f}" r="{13 if i == 0 else 9}" fill="{c}"/>')
        labels.append([Y(p[-1][1]), split(s["name"]), end(s), c])
    if not one:
        labels.sort()
        gap = [76 + 32 * (len(x[1]) - 1) for x in labels]
        for i in range(1, len(labels)):
            labels[i][0] = max(labels[i][0], labels[i - 1][0] + gap[i])
        over = labels[-1][0] + 34 - base
        if over > 0:
            labels[-1][0] -= over
            for i in range(len(labels) - 2, -1, -1):
                labels[i][0] = min(labels[i][0], labels[i + 1][0] - gap[i + 1])
        for y, name, text, c in labels:
            for j, part in enumerate(reversed(name)):
                out.append(label(r + 24, y - 4 - 32 * j, part, c, cls="e"))
            out.append(label(r + 24, y + 32, text, c, cls="l"))
    return "".join(out)


def spark_graph(sp: dict, cap: str) -> str:
    x = lambda v: LEFT + v / 300 * (RIGHT - LEFT)
    top, base = 790, 1015
    y = lambda v: top + (v - 4) / 38 * (base - top)
    out = []
    if sp["bars"]:
        for i, (bx, bw, by, bh) in enumerate(sp["bars"]):
            out.append(f'<rect x="{x(bx):.1f}" y="{y(by):.1f}" width="{x(bw) - LEFT:.1f}" height="{max(2, bh / 38 * (base - top)):.1f}" rx="4" fill="{HOT if i == len(sp["bars"]) - 1 else BAR}"/>')
        if sp["zero"] is not None:
            out.append(f'<path d="M{LEFT} {y(sp["zero"]):.1f}H{RIGHT}" stroke="{SOFT}" stroke-width="2"/>')
    else:
        d = "M" + "L".join(f"{x(a):.1f} {y(b):.1f}" for a, b in sp["line"])
        a, b = sp["line"][-1]
        out.append(f'<path d="{d}" fill="none" stroke="{HOT}" stroke-width="9" stroke-linejoin="round" stroke-linecap="round"/>'
                   f'<circle cx="{x(a) - 4:.1f}" cy="{y(b):.1f}" r="14" fill="{HOT}"/>')
    out.append(label(LEFT, BASE, cap, SOFT, cls="t"))
    return "".join(out)


def running_total(steps: list[tuple[str, float]], fmt) -> str:
    """Large columns that add up to the headline number, one per year."""
    top, base = 520, 1036
    totals = [sum(v for _, v in steps[:i + 1]) for i in range(len(steps))]
    pitch = (RIGHT - LEFT) / len(steps)
    marked = set(range(len(steps) - 1, -1, -6))
    out = [label(LEFT, 640, f"Total since {steps[0][0]},"), label(LEFT, 682, "added up year by year")]
    for i, ((year, _), t) in enumerate(zip(steps, totals)):
        x, last = LEFT + pitch * i, i == len(steps) - 1
        y = base - t / totals[-1] * (base - top)
        out.append(bar(x + 4, y, base, pitch - 8, HOT if last else WHITE))
        if last:
            out.append(label(x + pitch - 4, y - 16, fmt(t), HOT, "end"))
        elif i in marked:
            out.append(label(x + pitch - 4, y - 16, fmt(t), WHITE, "end") if i else label(LEFT + 4, y - 40, fmt(t)))
        if i in marked:
            out.append(label(x + pitch / 2, BASE, year, SOFT, "middle", "t"))
    return "".join(out)


def eu_money_total() -> str:
    import page_eu_money as m
    v, years = m.load()[:2]
    return running_total([(y, m.received(v, y)) for y in years], lambda t: f"€{t / 1000:.1f}bn")


# Headline figures that are a sum over many years: the small trend line under them says little, so
# the picture shows how the sum grew.
TOTALS = {"eu-money-headline": eu_money_total}


def fonts() -> str:
    def b64(n):
        return base64.b64encode((ROOT / "social" / "fonts" / f"{n}-normal.woff2").read_bytes()).decode()
    return "".join(f"@font-face{{font-family:{fam};font-weight:{w};src:url(data:font/woff2;base64,{b64(n)})}}"
                   for fam, w, n in (("M", 900, "merriweather-latin-900"), ("P", 500, "ibm-plex-sans-latin-500"),
                                     ("P", 600, "ibm-plex-sans-latin-600")))


CSS = f"""*{{margin:0;box-sizing:border-box}}body{{width:{SIZE}px;height:{SIZE}px;background:{BLUE};position:relative;color:#fff;
font-family:P,sans-serif;overflow:hidden}}
text{{font-family:P,sans-serif;font-variant-numeric:tabular-nums}}.n{{font-weight:500}}.l{{font-weight:600;font-size:34px}}.v,.e{{font-weight:600;font-size:28px}}
.t{{font-weight:500;font-size:24px}}
svg{{position:absolute;left:0;top:0}}
#k{{position:absolute;left:60px;right:60px;top:50px;font:600 40px/1.22 P}}
#top{{position:absolute;left:60px;right:60px;display:flex;align-items:center;gap:44px;height:300px}}
#b{{font:900 280px/1 M;color:#fff;letter-spacing:-.022em;white-space:nowrap;flex:none}}
#s{{min-width:0}}#s p{{font:600 32px/1.3 P;color:{SOFT};margin-bottom:10px}}#s h2{{font:900 72px/1.12 M}}
#top.stack{{flex-direction:column;align-items:flex-start;justify-content:center;gap:20px}}#top.stack #s h2{{font-size:52px}}#top.stack #s p{{margin-bottom:4px}}
#fig{{position:absolute;left:60px;right:60px;top:170px}}#fig #b{{font-size:360px;line-height:1.14}}#fig h2{{font:900 54px/1.22 M;margin-top:6px}}
#fig p{{font:600 34px/1.35 P;margin-top:16px;color:{SOFT};white-space:pre-wrap}}
#art{{position:absolute;left:60px;right:60px;top:130px;bottom:130px;display:flex;flex-direction:column;justify-content:center}}
#art h1{{font:900 104px/1.14 M}}#art p{{font:500 40px/1.4 P;margin-top:44px}}
#map{{position:absolute;left:60px;right:60px;top:520px;height:560px;display:grid;gap:8px}}#map div{{border-radius:4px;padding:8px 10px;overflow:hidden;display:flex;flex-direction:column;justify-content:space-between;font:500 19px/1.1 P}}
#map b{{font:600 27px P}}
#heat{{position:absolute;left:60px;right:60px;top:500px;height:580px;display:grid;grid-template-columns:80px repeat(12,1fr);gap:5px;font:500 24px P;color:{SOFT}}}
#heat span{{display:flex;align-items:center;justify-content:center;border-radius:3px}}#heat .y{{justify-content:flex-start}}
#f{{color:{SOFT};position:absolute;left:60px;right:60px;top:1112px;display:flex;justify-content:space-between;font:500 26px P}}"""

# Shrinks the number and the words until they fit their box, then reports what still does not.
FIT = """(async()=>{await document.fonts.ready;const q=s=>document.querySelector(s),bad=[];
const px=e=>parseFloat(getComputedStyle(e).fontSize),k=q('#k'),t=q('#top'),b=q('#b'),h=q('#s h2,#fig h2');
const shrink=(e,min,over)=>{let z=px(e);while(over()&&z>min){z-=2;e.style.fontSize=z+'px'}return !over()};
if(k&&!shrink(k,28,()=>k.offsetHeight>104))bad.push('title');
if(t){t.style.top=(k.offsetTop+k.offsetHeight+18)+'px';t.style.height=(470-k.offsetTop-k.offsetHeight-18)+'px';
const side=q('#s'),room=()=>side.scrollWidth>side.clientWidth+1||side.offsetHeight>t.clientHeight;
if(!shrink(b,175,()=>b.offsetWidth>650||b.offsetHeight>t.clientHeight)||!shrink(h,44,room)){
t.className='stack';b.style.fontSize='200px';h.style.fontSize='';
const over=()=>b.offsetHeight+side.offsetHeight+20>t.clientHeight;
if(!shrink(b,110,()=>b.offsetWidth>1080))bad.push('number');
if(!shrink(h,36,over)&&!shrink(b,110,over))bad.push('words')}}
const g=q('#fig');if(g){g.style.top=(k.offsetTop+k.offsetHeight+20)+'px';if(!shrink(b,120,()=>b.offsetWidth>1080))bad.push('number');
const lim=+g.dataset.graph||1060,over=()=>g.offsetTop+g.offsetHeight>lim;
if(!shrink(h,36,over)&&!shrink(b,150,over))bad.push('words');
if(!g.dataset.graph)g.style.top=Math.max(g.offsetTop,(1160-g.offsetHeight)/2)+'px'}
const a=q('#art');if(a){const o=()=>a.scrollHeight>a.clientHeight+1||q('#art h1').scrollWidth>1081;if(!shrink(q('#art h1'),60,o))bad.push('headline')}
document.querySelectorAll('svg text').forEach(e=>{const r=e.getBoundingClientRect();
if(r.left<20||r.right>1180||r.top<(t?470:g?(+g.dataset.graph||750)-60:60)||r.bottom>1105)bad.push('label "'+e.textContent+'"')});
document.querySelectorAll('#map div').forEach(e=>{if(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1){const s=e.firstChild;s.style.fontSize='15px';
if(e.scrollWidth>e.clientWidth+1)bad.push('tile '+s.textContent)}});
return bad.join('; ')||'ok'})()"""


def tone(p: dict) -> str:
    """'down' (green) when the poster says lower or falling, otherwise 'up' (red)."""
    words = p.get("small", "") if p["kind"] == "figure" else p["words"]
    m = re.search(r"[▲▼]|\b([Hh]igh|[Ll]ow|Above|Below|Up from|Down from|biggest (?:rise|fall)|Biggest (?:rise|fall))", words)
    if m:
        return "down" if re.match(r"▼|[Ll]ow|Below|Down|[Bb]iggest fall", m.group(0)) else "up"
    if p["kind"] == "figure" and p.get("rising") is not None:
        return "up" if p["rising"] else "down"
    return "down" if (number(p.get("big", "")) or 0) < 0 else "up"


def poster(p: dict) -> str:
    """The body of one poster."""
    hot, alt = (GREEN, RED) if tone(p) == "down" else (RED, GREEN)
    kicker = f'<div id="k">{esc(p["title"])}</div>' if p["kind"] != "article" else ""
    small = f'<p>{esc(p["small"])}</p>' if p.get("small") else ""
    svg = f'<svg width="{SIZE}" height="{SIZE}">{p["svg"]}</svg>' if p.get("svg") else ""
    if p["kind"] == "article":
        top = f'<div id="art"><h1>{esc(p["title"])}</h1><p>{esc(p["words"])}</p></div>'
    elif p["kind"] == "figure":
        top = f'<div id="fig"{f" data-graph={p['graph_top']}" if svg else ""}><div id="b" style="display:inline-block">{esc(p["big"])}</div><h2>{esc(p["words"])}</h2>{small}</div>'
    else:
        top = f'<div id="top"><div id="b">{esc(p["big"])}</div><div id="s">{small}<h2>{esc(p["words"])}</h2></div></div>'
    return (f'<div style="--hot:{hot};--alt:{alt}">{kicker}{top}{svg}{p.get("extra", "")}'
            f'<div id="f"><span>bulgariainnumbers.eu</span><span>{esc(p["source"])}</span></div></div>')


# --- one poster from each kind of visual --------------------------------------------------------

def _rows(items: list[Node], name_cls: str, value_cls: str) -> list[tuple[str, float, str, str, bool]]:
    out = []
    for li in items:
        nm = li.one(name_cls) or li.one(tag="span")
        val = li.one(value_cls)
        text = re.sub(r"^[▲▼■]\s*", "", val.text())
        v = number(text)
        if v is None:
            raise ValueError(f"no number in {text!r}")
        out.append((nm.text(), v, text, width(li), li.has("me") or li.has("dv-me") or li.has("dv-total")))
    return out


def from_rows(base: dict, raw: list) -> dict:
    """A ranking: columns when it compares countries or provinces, bars across otherwise."""
    title = base["title"]
    change = bool(re.search(r"\bchange", title, re.I))
    names = [r[0] for r in raw]
    bg = names.index("Bulgaria") if "Bulgaria" in names else None
    countries = sum(n in EU for n in names)
    if base.get("index"):
        raw = [(r[0], r[1], plain(r[2], base["index"]), *r[3:]) for r in raw]
    cols = [(r[0], r[1], r[2].split(" · ")[0]) for r in raw]
    ranked = [(r[0], r[1], r[3]) for r in raw]
    if bg is not None and countries >= len(raw) * .6:
        whole = {n for n in names} == EU
        group = ("in the EU" if whole else f"of {len(raw)} euro area countries" if "euro area" in title.lower()
                 else f"of {len(raw)} EU countries" if countries == len(raw) else f"of {len(raw)} countries")
        return {**base, "kind": "ranking", "big": cols[bg][2], "small": "Bulgaria",
                "words": place(ranked, bg, change, group), "svg": columns(cols, bg)}
    if len(raw) > 14:
        rest = [i for i in range(len(raw)) if i != bg]
        hot = max(rest, key=lambda i: raw[i][1])
        low = min(rest, key=lambda i: raw[i][1])
        return {**base, "kind": "ranking", "big": cols[hot][2], "small": f"Lowest: {names[low]}, {cols[low][2]}",
                "words": f"{names[hot]} is highest", "svg": columns(cols, hot, {bg} if bg is not None else frozenset())}
    return {**base, "kind": "bars", "big": cols[0][2], "words": names[0][0].upper() + names[0][1:], "svg": rows_chart(cols, 0)}


def read_chart(svg: Node) -> dict | None:
    """Names, points and axis labels of a line_chart() drawing. Flash estimates ('*') are left out."""
    hits = svg.all("hit")
    names = json.loads(svg.attrs.get("data-names") or "{}")
    if not hits or not names:
        return None
    unit = "" if "data-raw" in svg.attrs else "%"
    series = []
    for key, name in names.items():
        pts = []
        for h in hits:
            v = h.attrs.get(f"data-{key}")
            if v and not v.endswith("*"):
                pts.append((float(h.attrs["data-x"]), float(h.attrs[f"data-y-{key}"]), h.attrs["data-label"], minus(v) + unit))
        if pts:
            series.append({"name": name, "pts": pts})
    ticks = [t for t in svg.all("tick") if t.tag == "text"]
    yt = [(float(t.attrs["y"]) - 4, minus(t.text())) for t in ticks if t.attrs.get("text-anchor") == "end"]
    xt = [(float(t.attrs["x"]), t.text()) for t in ticks if t.attrs.get("text-anchor") == "middle"]
    return {"series": series, "yticks": yt, "xticks": xt} if series and yt else None


def values(s: dict) -> list[tuple[str, float, str]]:
    return [(lab, number(t), t) for _x, _y, lab, t in s["pts"]]


def from_line(base: dict, ch: dict) -> dict:
    base = {**base, "title": short_title(base["title"])}
    index = base.get("index", "")
    if index:
        ch = {**ch, "yticks": [(y, plain(t, index)) for y, t in ch["yticks"]],
              "series": [{**s, "pts": [(x, y, lab, plain(t, index)) for x, y, lab, t in s["pts"]]} for s in ch["series"]]}
        low = max(y for s in ch["series"] for _x, y, *_ in s["pts"])       # the scale starts at the first line below the data
        if not index.startswith("EU"):
            floor = min((y for y, _t in ch["yticks"] if y >= low - .5), default=low)
            ch["yticks"] = [(y, t) for y, t in ch["yticks"] if y <= floor]
    first = ch["series"][0]
    pts = values(first)
    lab, _v, text = pts[-1]
    other = None
    if len(ch["series"]) > 1:
        o = values(ch["series"][-1] if ch["series"][-1]["name"].startswith("Euro area") else ch["series"][1])[-1]
        name = ch["series"][-1 if ch["series"][-1]["name"].startswith("Euro area") else 1]["name"]
        if o[0] == lab:
            other = (name, o[1], o[2])
    forecast = "forecast" in base["title"].lower()
    words = trend_words(pts, other, forecast)
    if index.startswith("EU"):
        gap = 100 - _v
        words = f"{abs(gap):g}% {'below' if gap > 0 else 'above'} the EU average"
    elif index and other and not re.match(r"EU|Euro area", other[0]):
        words = f"{other[0]}: {other[2]}"
    small = f"{first['name']}, {within(lab).removeprefix('the ')}" + (" (forecast)" if forecast else "")
    return {**base, "kind": "line", "big": text, "small": small, "words": words,
            "svg": line_graph(ch), "label": lab}


def then_now(base: dict, ch: dict) -> dict | None:
    """Two columns: the first and the last point of a line."""
    base = {**base, "title": short_title(base["title"])}
    pts = values(ch["series"][0])
    a, b = pts[0], pts[-1]
    if base.get("index"):
        return None
    if len(pts) < 3 or min(a[1], b[1]) < 0 or a[1] == b[1] or "forecast" in base["title"].lower():
        return None
    top, base_y, w = TOP + 50, BASE - 46, 330
    hi, out = max(a[1], b[1]), []
    for x, (lab, v, text), c in ((LEFT + 130, a, BAR), (RIGHT - 130 - w, b, HOT)):
        y = base_y - v / hi * (base_y - top)
        out.append(bar(x, base_y, y, w, c))
        out.append(label(x + w / 2, y - 18, text, WHITE if c == BAR else HOT, "middle"))
        out.append(label(x + w / 2, BASE, lab, SOFT, "middle", "t"))
    return {**base, "slug": base["slug"] + "-then-now", "kind": "then-now", "big": b[2],
            "small": f"{ch['series'][0]['name']}, {b[0]}",
            "words": f"{'Up' if b[1] > a[1] else 'Down'} from {a[2]} {when(a[0])}", "svg": "".join(out)}


def from_figure(base: dict, wrap: Node) -> dict:
    fig, rising = wrap.one("figure"), None
    chips = [c.text().replace(" ", "\u00a0") for c in fig.all("chip")]
    note, cap = fig.one("trend-note"), fig.one("spark-cap")
    sp, svg = fig.one("spark"), ""
    if sp:
        path = sp.one("spark-line")
        zero = sp.one("spark-zero")
        g = {"line": [tuple(map(float, p.split(","))) for p in re.findall(r"[\d.]+,[\d.]+", path.attrs["d"])] if path else [],
             "bars": [tuple(float(r.attrs[k]) for k in ("x", "width", "y", "height")) for r in sp.all(tag="rect")],
             "zero": float(zero.attrs["y1"]) if zero else None}
        rising = g["line"][-1][1] <= g["line"][0][1] if g["line"] else not (number(fig.one("num").text()) or 0) < 0
        svg = spark_graph(g, re.sub(r": red .*$", "", cap.text()) if cap else "")
    if base["slug"] in TOTALS:
        svg = TOTALS[base["slug"]]()
    extra = ([note.text()] if note else []) + chips
    return {**base, "kind": "figure", "big": fig.one("num").text(), "words": fig.one("num-label").text(),
            "small": "    ".join(extra), "svg": svg, "rising": rising,
            "graph_top": 520 if base["slug"] in TOTALS else 750}


def from_map(base: dict, wrap: Node) -> dict:
    tiles = []
    for t in wrap.all("pm-tile"):
        col, row = re.search(r"grid-column:(\d+);grid-row:(\d+)", t.attrs["style"]).groups()
        tiles.append((t.one("pm-full").text(), t.one("pm-v").text(), int(col), int(row)))
    vals = [number(t[1]) for t in tiles]
    hot, low = vals.index(max(vals)), vals.index(min(vals))
    ranks = sorted(vals)
    shades = ["#3A4EE0", "#5467EE", BAR, "#A3B0FF", "#D3D9FF"]
    cells = []
    for i, (name, text, col, row) in enumerate(tiles):
        q = min(4, ranks.index(vals[i]) * 5 // len(tiles))
        bg, ink = (RED, INK) if i == hot else (GREEN, INK) if i == low else (shades[q], INK if q >= 3 else WHITE)
        cells.append(f'<div style="grid-column:{col};grid-row:{row};background:{bg};color:{ink}"><span>{esc(name)}</span><b>{esc(text)}</b></div>')
    grid = (f'<div id="map" style="grid-template-columns:repeat({max(t[2] for t in tiles)},1fr);'
            f'grid-template-rows:repeat({max(t[3] for t in tiles)},1fr)">{"".join(cells)}</div>')
    return {**base, "kind": "map", "big": tiles[hot][1], "words": f"{tiles[hot][0]} is highest",
            "small": f"Lowest: {tiles[low][0]}, {tiles[low][1]}", "extra": grid}


def from_heatmap(base: dict, wrap: Node) -> dict:
    steps = dict(zip(("h0", "h1", "h2", "h3", "h4", "h5", "h6"),
                     (GREEN, "#3A4EE0", "#5467EE", "#A3B0FF", "#D3D9FF", "#FFAA9C", RED)))
    cells, last = [], None
    for c in wrap.one("heatmap").kids:
        if not isinstance(c, Node):
            continue
        if c.has("hm-c"):
            cls = next((s for s in steps if c.has(s)), None)
            t = c.text()
            if not cls or t.endswith("*"):
                cells.append("<span></span>")
                continue
            last = c.attrs["title"]
            cells.append(f'<span style="background:{steps[cls]};color:{WHITE if cls in ("h1", "h2") else INK}">{esc(t)}</span>')
        else:
            cells.append(f'<span class="{"y" if c.has("hm-y") else ""}">{esc(c.text())}</span>')
    lab, text = last.split(": ")
    vals = [(c.attrs["title"].split(": ")[0], number(c.text())) for c in wrap.all("hm-c") if c.attrs.get("title") and not c.text().endswith("*")]
    top = max(vals, key=lambda v: v[1])
    return {**base, "title": short_title(base["title"]), "kind": "heatmap", "big": text, "small": f"Bulgaria, {lab}",
            "words": f"The peak was {top[1]:.1f}% in {top[0]}", "extra": f'<div id="heat">{"".join(cells)}</div>'}


def from_table(base: dict, wrap: Node) -> dict:
    rows = []
    for tr in wrap.one(tag="tbody").all(tag="tr"):
        th, td = tr.one(tag="th"), tr.one(tag="td")
        name = next(k for k in th.kids if isinstance(k, str)).strip()
        rows.append((name, number(td.text()), td.text()))
    rows.sort(key=lambda r: -r[1])
    head = [h.text() for h in wrap.one(tag="thead").all(tag="th")][1]
    tie = [r[0] for r in rows if r[1] == rows[0][1]]
    return {**base, "kind": "bars", "big": rows[0][2], "small": f"{head} rate" if head in ("Day", "Night") else head,
            "words": f"{tie[0]} is highest" if len(tie) == 1 else f"{' and '.join(tie)} are highest" if len(tie) == 2
            else f"{len(tie)} share the highest", "svg": rows_chart(rows, 0)}


def from_multiples(base: dict, wrap: Node) -> dict | None:
    """Small charts of Bulgaria against one country each: the latest values side by side."""
    found: dict[str, tuple] = {}
    for svg in wrap.all("chart"):
        ch = read_chart(svg)
        for s in ch["series"] if ch else []:
            found[s["name"]] = values(s)[-1]
    if len({v[0] for v in found.values()}) != 1:
        return None
    rows = sorted(((n, v[1], v[2]) for n, v in found.items()), key=lambda r: -r[1])
    i = [r[0] for r in rows].index("Bulgaria")
    lab = next(iter(found.values()))[0]
    return {**base, "title": short_title(base["title"]), "kind": "bars", "big": rows[i][2], "small": f"Bulgaria, {lab}",
            "words": place([(n, v, t) for n, v, t in rows], i, False, f"of {len(rows)} countries"), "svg": rows_chart(rows, i)}


def from_pairs(base: dict, svg: Node) -> dict | None:
    """Horizontal charts with two bars a row, drawn by hand in an article."""
    rows: dict[str, dict[str, str]] = defaultdict(dict)
    for r in svg.all(tag="rect"):
        m = re.match(r"(.+), ([^,:]+): (\S+)$", r.text())
        if m:
            rows[m.group(1)][m.group(2)] = m.group(3)
    if not rows:
        return None
    a, b = list(next(iter(rows.values())))[:2]
    full = [(n, number(v[a]), v[a]) for n, v in rows.items() if a in v and b in v]
    top = full[0]
    second = [(number(rows[n][b]), rows[n][b]) for n, _v, _t in full]
    return {**base, "kind": "bars", "big": top[2], "small": f"{top[0]}. Blue and {'red' if top[1] >= 0 else 'green'}: {a}. White: {b}.",
            "words": f"{a}, against {second[0][1]} from {b}", "svg": rows_chart(full, 0, second)}


PERIOD = rf"(?:Q\d |{_M} )?\d{{4}}"


def compared_with(title: str, legend: str) -> str:
    """What the 100 of an index stands for ('2015', 'EU average'), or '' if the chart is not an index."""
    m = re.search(rf"({PERIOD}|EU average|EU|[Ll]ong-term average) = 100", f"{title} {legend}")
    return m.group(1) if m else ""


def plain(text: str, base: str) -> str:
    """An index number in words people use: 76 with 2015 = 100 is -24%, 70 with the EU = 100 is 70%."""
    v = number(text)
    if v is None or "%" in text:
        return text
    if base.startswith("EU"):
        return text + "%"
    d = v - 100
    return "0%" if round(d, 1) == 0 else minus(f"{d:+.{0 if '.' not in text or abs(d) >= 10 else 1}f}%")


def plain_title(title: str, base: str) -> str:
    t = short_title(re.sub(rf",? ?\(?(?:index )?(?:{PERIOD}|EU average|EU) = 100\)?", "", title))
    t = re.sub(r" index\b", "", t)
    if base.startswith("EU"):
        year = re.search(r", \d{4}$", title)
        t = t.removesuffix(year.group(0)) if year else t
        t = re.sub(r",? % of EU average|, Bulgaria$", "", t).replace("in purchasing power standards", "adjusted for prices")
        return t.replace("in purchasing power,", "adjusted for prices,") + ", as a share of the EU average" + (year.group(0) if year else "")
    return t + (", compared with the long-term average" if "term" in base else f", change since {base}")


def visuals(slug: str, page: str) -> list[dict]:
    """The posters one embed page gives (none if it holds nothing we can draw)."""
    t = Tree(page).root
    title = t.one("embed-title").text()
    credit = re.split(r"\. Chart: ", t.one("credit").text().removeprefix("Source: "))[0]
    path = re.search(r'rel="canonical" href="' + re.escape(SITE_URL) + r'([^"]*)"', page).group(1)
    base = {"slug": slug, "path": path, "title": title, "source": institutions(credit), "credit": credit}
    wrap = t.one("chart-wrap")
    legend = t.one("legend").text() if t.one("legend") else ""
    index = compared_with(title, legend)
    if index and (wrap.one("ranking") or wrap.one("chart")):
        base["title"], base["index"] = plain_title(title, index), index
    scale = re.search(r"\b0 (?:\(|is ).*\b(10|100) (?:\(|is )", legend)
    if scale:
        base["title"] = re.sub(r"(, \d{4})?$", lambda m: f", score out of {scale.group(1)}{m.group(0)}", short_title(title), count=1)
    if wrap.one("figure"):
        return [from_figure(base, wrap)] if wrap.one("num") else [from_map(base, wrap)]
    if wrap.one("pm-tile"):
        return [from_map(base, wrap)]
    if wrap.one("heatmap"):
        return [from_heatmap(base, wrap)]
    if wrap.one("multiples"):
        p = from_multiples(base, wrap)
        return [p] if p else []
    if wrap.one("ranking"):
        return [from_rows(base, _rows(wrap.one("ranking").all(tag="li"), "c", "v"))]
    if wrap.one("diverging"):
        return [from_rows(base, _rows(wrap.one("diverging").all(tag="li"), "dv-l", "dv-v"))]
    if wrap.one(tag="table"):
        return [from_table(base, wrap)]
    svg = wrap.one("chart")
    ch = read_chart(svg) if svg else None
    if ch:
        spare = then_now(base, ch)
        return [from_line(base, ch)] + ([{**spare, "spare": True}] if spare else [])
    p = from_pairs(base, svg) if svg else None
    return [p] if p else []


def article_poster(path: str, page: str) -> dict:
    t = Tree(page).root
    dek = t.one("dek") or t.one("lead")
    return {"slug": "article-" + path.strip("/").split("/")[-1], "path": path, "kind": "article", "title": t.one(tag="h1").text(),
            "words": dek.text() if dek else "", "source": "", "credit": ""}


def plan() -> tuple[dict[str, list[dict]], list[str]]:
    """page path -> its posters, for every page of the built site."""
    pages: dict[str, list[dict]] = defaultdict(list)
    failed = []
    for f in sorted((SITE_DIR / "articles").glob("*/index.html")):
        path = f"/articles/{f.parent.name}/"
        pages[path].append(article_poster(path, f.read_text()))
    for f in sorted((SITE_DIR / "embed").glob("*/index.html")):
        try:
            found = visuals(f.parent.name, f.read_text())
        except Exception as exc:  # a new kind of visual must not stop the others
            failed.append(f"{f.parent.name}: {exc!r}")
            continue
        for p in found:
            pages[p["path"]].append(p)
    return {path: _best(ps) for path, ps in pages.items()}, failed


def _best(ps: list[dict]) -> list[dict]:
    order = {"article": 0, "figure": 1, "line": 2, "ranking": 3}
    ps = sorted(ps, key=lambda p: (bool(p.get("spare")), order.get(p["kind"], 4)))
    # Then-and-now posters only fill up pages that would have fewer than three pictures.
    return ps[:max(MIN_IMAGES, sum(not p.get("spare") for p in ps))]


WAITING_HTML: dict[str, str] = {}   # path -> page of an article that is not on the site yet


def read_article(mod) -> tuple[str, dict]:
    """An article's page and list entry. Its photo goes to a throwaway folder, not to the public site."""
    import analysis_photo
    import build_site
    real = analysis_photo.SITE_DIR
    with tempfile.TemporaryDirectory() as tmp:
        analysis_photo.SITE_DIR = Path(tmp)
        try:
            return mod.build(build_site.page)
        finally:
            analysis_photo.SITE_DIR = real


def waiting_articles() -> tuple[dict[str, list[dict]], list[str]]:
    """Posters of finished articles that go live on a later day, so their posts can be scheduled now.

    They are only for the private page: nothing of these articles is written to site/."""
    import analysis
    import embed
    pages, failed = {}, []
    for mod in analysis.SCHEDULED:
        if mod in analysis.ARTICLES or not mod.available():
            continue
        try:
            page, entry = read_article(mod)
            path = entry["path"]
            ps = [article_poster(path, page)]
            for c in [c for c in embed.CHARTS.values() if c["page"] == path]:
                ps += visuals(c["slug"], embed.embed_page(c, "", ""))
            pages[path] = _best(ps)
            WAITING_HTML[path] = page
        except Exception as exc:  # the article itself is not touched, only its pictures are missing
            failed.append(f"{mod.__name__}: {exc!r}")
    return pages, failed


# --- output -------------------------------------------------------------------------------------

def on_picture(p: dict) -> str:
    """Every word and figure a reader sees on a poster, without the numbers of its scale."""
    def words(n):
        for k in n.kids:
            if isinstance(k, str):
                yield k
            elif not (k.tag == "text" and k.has("t")):
                yield from words(k)
    return " ".join([p["title"], *words(Tree(poster(p)).root)])


def caption(shown: list[dict], siblings: list[dict]) -> str:
    """Text for a post with these pictures: facts from their page that the pictures do not show."""
    import social_captions
    path = shown[0]["path"]
    f = SITE_DIR / path.strip("/") / "index.html"
    root = Tree(f.read_text() if f.exists() else WAITING_HTML[path]).root
    text = social_captions.write(root, [p["slug"] for p in shown], " ".join(map(on_picture, shown)),
                                 [fact(p) for p in siblings if p not in shown and p["kind"] in ("ranking", "figure", "line")])
    return text or fact(shown[0])


def fact(p: dict) -> str:
    """One poster in one sentence."""
    if p["kind"] == "article":
        return p["words"] or p["title"]
    if p.get("small") == "Bulgaria":
        return f"{p['title']}: {p['big']} in Bulgaria, {p['words'][0].lower() + p['words'][1:]}."
    small = re.sub(r" {2,}", ", ", p.get("small", "")).replace("\u00a0", " ")
    small = re.sub(r"[▲▼■] ", "", small)
    words = f"{p['words']}" + (f" ({small})" if small else "")
    return f"{p['title']}: {p['big']}. {words}."


def gallery(pages: dict[str, list[dict]]) -> str:
    import build_site
    import post_plan
    parts = []

    def address(slug):  # a new address when the picture changes, so the browser never shows an old one
        return f"?f={slug}.png&v={hashlib.sha256((OUT_DIR / (slug + '.png')).read_bytes()).hexdigest()[:10]}"

    def src(p):
        return esc(address(p["slug"]))

    for path in sorted(pages, key=lambda p: (not p.startswith("/articles/"), p)):
        f = SITE_DIR / path.strip("/") / "index.html"
        if not f.exists():
            continue  # an article waiting for its day: only the plan above shows it
        h1 = Tree(f.read_text()).root.one(tag="h1")
        figs = "".join(f"""<figure><a href="{src(p)}&amp;d=1" download="{p['slug']}.png"><img src="{src(p)}" width="360" height="360" loading="lazy" alt="{esc(p['title'])}"></a>
<textarea readonly rows="4" aria-label="Caption">{esc(post_plan.finish(caption([p], pages[path]), p['slug'], path))}</textarea></figure>""" for p in pages[path])
        parts.append(f'<section><h2><a href="{path}">{esc(h1.text() if h1 else path)}</a></h2><div class="si">{figs}</div></section>')
    body = f"""
<article class="indicator">
  <h1>Social posts</h1>
  {post_plan.build(pages, address)}
  <h2>All pictures</h2>
  <p>Square pictures for every page and article, redrawn whenever the figures change. Tap a picture to download it.</p>
  <p><input id="sif" type="search" placeholder="Find a page" aria-label="Find a page"></p>
  <style>.si{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:24px;margin:16px 0 40px}}.si figure{{margin:0}}
  .si img{{width:100%;height:auto;display:block;background:{BLUE}}}.si textarea{{width:100%;margin-top:8px;font:14px/1.4 inherit}}#sif{{font-size:18px;padding:10px;width:100%;max-width:420px}}</style>
  {"".join(parts)}
  <script>document.getElementById('sif').addEventListener('input',function(e){{var q=e.target.value.toLowerCase();
  document.querySelectorAll('.indicator section').forEach(function(s){{s.hidden=s.querySelector('h2').textContent.toLowerCase().indexOf(q)<0}})}})</script>
</article>
"""
    return build_site.page("Social posts | Bulgaria in Numbers", "Square pictures with the latest figures for Bulgaria.",
                           "/my-images/", body).replace(
        '<meta name="description"', '<meta name="robots" content="noindex">\n<meta name="description"', 1)


def main(argv: list[str]) -> int:
    only = set(argv[1:])
    pages, failed = plan()
    if not pages:
        print("FAILED no charts found; run build_site.py first")
        return 1
    early, bad = waiting_articles()
    pages.update(early)
    failed += bad
    if not only:
        shutil.rmtree(OUT_DIR, ignore_errors=True)  # no pictures of charts that are gone
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    made: dict[str, list[dict]] = defaultdict(list)
    shell = f"<!DOCTYPE html><html lang=en><meta charset=utf-8><style>{fonts()}{CSS}</style><body></body></html>"
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "poster.html"
        src.write_text(shell)
        with Chrome(find_chrome(), SIZE, SIZE, SCALE) as chrome:
            chrome.open(src.as_uri())
            for path, ps in pages.items():
                for p in ps:
                    if only and p["slug"] not in only and path not in only:
                        continue
                    try:
                        chrome.run(f"document.body.innerHTML={json.dumps(poster(p))};0")
                        fit = chrome.run(FIT)
                        if fit != "ok":
                            failed.append(f"{p['slug']}: does not fit ({fit})")
                            continue
                        out = OUT_DIR / f"{p['slug']}.png"
                        out.write_bytes(chrome.screenshot())
                        if png_size(out) != (round(SIZE * SCALE),) * 2:
                            raise RuntimeError(f"wrong size {png_size(out)}")
                    except (RuntimeError, KeyError, subprocess.SubprocessError) as exc:
                        failed.append(f"{p['slug']}: {exc}")
                        continue
                    made[path].append(p)
    if not only:
        (OUT_DIR / "gallery.html").write_text(gallery(made))
        for path in pages:
            if len(made[path]) < MIN_IMAGES:
                failed.append(f"{path} has only {len(made[path])} pictures")
    print(f"{sum(map(len, made.values()))} pictures for {len(made)} pages")
    for f in failed:
        print(f"FAILED {f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.modules["social_images"] = sys.modules["__main__"]  # post_plan imports this file: one copy, not two
    sys.exit(main(sys.argv))
