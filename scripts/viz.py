"""Small visual pieces shared by topic pages: direction chips, sparklines, the monthly heat
map and split (diverging) bars. Pure functions that return HTML, no dependencies.

Color rule for the whole site (agreed with Pesho, December 2026): red means up or higher than
the comparison, green means down or lower. Neither means good or bad. Every chip and bar also
carries an arrow and a sign, because red and green look alike to many color-blind readers.
Colors come from CSS (.up, .down, var(--up), var(--down)) so they follow light and dark mode."""
from __future__ import annotations

import html

from common import month_name, month_short  # noqa: F401 (month_name is used by pages via viz)

MINUS = "\u2212"


def direction(delta: float, digits: int = 1) -> str:
    """'up', 'down' or 'flat', judged on the value as shown (rounded to digits)."""
    d = round(delta, digits)
    return "up" if d > 0 else "down" if d < 0 else "flat"


def signed(v: float, digits: int = 1) -> str:
    d = round(v, digits)
    s = f"{abs(d):,.{digits}f}"
    return ("+" if d > 0 else MINUS if d < 0 else "") + s


def signed_eur(v: float, digits: int = 2) -> str:
    d = round(v, digits)
    return ("+" if d > 0 else MINUS if d < 0 else "") + f"\u20AC{abs(d):,.{digits}f}"


def pct_change(new: float, old: float) -> float:
    return (new / old - 1) * 100 if old else 0.0


def chip(delta: float, text: str, digits: int = 1) -> str:
    """A pill with an arrow: chip(0.1, '+0.1 pts on October')."""
    k = direction(delta, digits)
    arrow = {"up": "\u25B2", "down": "\u25BC", "flat": "\u25A0"}[k]
    return f'<span class="chip {k}"><span aria-hidden="true">{arrow}</span> {html.escape(text)}</span>'


def plain_chip(text: str) -> str:
    return f'<span class="chip flat">{html.escape(text)}</span>'


def spark(values: list[float], mode: str = "line", label: str = "") -> str:
    """A tiny chart under a headline figure. mode 'line' draws the level in Bulgaria's color;
    mode 'bars' draws values around zero (changes) in red above and green below."""
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return ""
    W, H = 300, 46
    lo, hi = min(vals), max(vals)
    if mode == "bars":
        lo, hi = min(lo, 0), max(hi, 0)
    span = (hi - lo) or 1

    def y(v):
        return H - 4 - (v - lo) / span * (H - 8)

    aria = f' role="img" aria-label="{html.escape(label)}"' if label else ' aria-hidden="true"'
    out = [f'<svg class="spark" viewBox="0 0 {W} {H}" preserveAspectRatio="none"{aria}>']
    n = len(vals)
    if mode == "bars":
        bw = W / n
        out.append(f'<line class="spark-zero" x1="0" x2="{W}" y1="{y(0):.1f}" y2="{y(0):.1f}"/>')
        for i, v in enumerate(vals):
            top, h = min(y(v), y(0)), max(abs(y(v) - y(0)), 1)
            cls = "up" if v > 0 else "down" if v < 0 else "flat"
            out.append(f'<rect class="{cls}" x="{i * bw + bw * .15:.1f}" width="{bw * .7:.1f}" '
                       f'y="{top:.1f}" height="{h:.1f}"/>')
    else:
        def x(i):
            return 4 + i * (W - 8) / (n - 1)
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<path class="spark-line" d="{d}" vector-effect="non-scaling-stroke"/>')
        out.append(f'<circle class="spark-end" cx="{x(n - 1):.1f}" cy="{y(vals[-1]):.1f}" r="3.5"/>')
    out.append("</svg>")
    return "".join(out)


def trend(chips: list[str], values: list[float] | None = None, mode: str = "line",
          caption: str = "", note: str = "") -> str:
    """The block that sits under a headline figure: chips, an optional note line (for example
    'Highest since May 2026') and a sparkline with a short caption."""
    parts = []
    if chips:
        parts.append('<div class="chips">' + "".join(chips) + "</div>")
    if note:
        parts.append(f'<span class="trend-note">{html.escape(note)}</span>')
    if values:
        sp = spark(values, mode, caption)
        if sp:
            parts.append(sp + (f'<span class="spark-cap">{html.escape(caption)}</span>' if caption else ""))
    return '<div class="trend">' + "".join(parts) + "</div>" if parts else ""


def record_note(points: list[dict], fmt_period, key: str = "value") -> str:
    """'Highest since May 2026' or 'Lowest since ...' for the latest point, written by code.
    Empty when the latest value equals the one before, or a value as high (low) is only
    two or three points back. An all-time
    record gives 'Highest in the series, which starts in ...'."""
    if len(points) < 3:
        return ""
    cur, prev = points[-1][key], points[-2][key]
    if cur == prev:
        return ""
    up = cur > prev
    for i in range(len(points) - 2, -1, -1):
        r = points[i]
        if (up and r[key] >= cur) or (not up and r[key] <= cur):
            if i >= len(points) - 3:  # a match two or three points back says nothing
                return ""
            return f"{'Highest' if up else 'Lowest'} since {fmt_period(r['period'])}"
    return f"{'Highest' if up else 'Lowest'} in the series, which starts in {fmt_period(points[0]['period'])}"


# Heat map steps for annual inflation, %. Below zero is green (prices falling); the red steps
# deepen with the rate. Text turns white on the two darkest steps.
HEAT_STEPS = [(0, "h0"), (1, "h1"), (2.5, "h2"), (4, "h3"), (6, "h4"), (10, "h5"), (float("inf"), "h6")]
HEAT_LEGEND = ["Below 0", "0 to 1", "1 to 2.5", "2.5 to 4", "4 to 6", "6 to 10", "10 and up"]


def _heat_class(v: float) -> str:
    for limit, cls in HEAT_STEPS:
        if v < limit:
            return cls
    return HEAT_STEPS[-1][1]


def heatmap(points: list[dict], title: str) -> str:
    """Months across, years down. points: [{period 'YYYY-MM', value, status}]."""
    by = {r["period"]: r for r in points}
    years = sorted({p[:4] for p in by})
    heads = "".join(f'<span class="hm-m" aria-hidden="true">{m}</span>'
                    for m in ("J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"))
    rows = []
    for yv in years:
        cells = [f'<span class="hm-y">{yv}</span>']
        for m in range(1, 13):
            p = f"{yv}-{m:02d}"
            r = by.get(p)
            if not r:
                cells.append('<span class="hm-c empty"></span>')
                continue
            star = "*" if r.get("status") == "e" else ""
            v = f"{r['value']:.1f}".replace("-", MINUS)
            cells.append(f'<span class="hm-c {_heat_class(r["value"])}" title="{month_short(p)}: {v}%{star}">'
                         f'<span class="hm-v">{v}{star}</span></span>')
        rows.append("".join(cells))
    legend = "".join(f'<span><i class="hm-c {cls}"></i>{lab}</span>'
                     for (_l, cls), lab in zip(HEAT_STEPS, HEAT_LEGEND))
    return (f'<div class="heatmap" role="img" aria-label="{html.escape(title)}">'
            f'<span class="hm-y"></span>{heads}{"".join(rows)}</div>'
            f'<div class="hm-legend">{legend}</div>')


def diverging(rows: list[tuple[str, float]], fmt=None, total: tuple[str, float] | None = None,
              bold: str = "") -> str:
    """Horizontal bars from a zero line: rises grow right in red, falls grow left in green.
    rows are (label, value) already in display order; total, if given, goes first in bold.
    bold is the label of one row to set in bold (Bulgaria in a country list)."""
    fmt = fmt or (lambda v: signed(v) + "%")
    allv = [v for _l, v in rows] + ([total[1]] if total else [])
    pos = max([0.0] + [v for v in allv if v > 0])
    neg = max([0.0] + [-v for v in allv if v < 0])
    room = 56.0  # percent of the track for bars; the rest holds the value labels
    sc = room / ((pos + neg) or 1)
    z = neg * sc + (20 if neg else 0)

    def row(label, v, cls=""):
        w = abs(v) * sc
        k = direction(v)
        arrow = {"up": "\u25B2", "down": "\u25BC", "flat": "\u25A0"}[k]
        if v >= 0:
            bar = f'left:{z:.1f}%;width:{w:.1f}%'
            lab = f'left:calc({z + w:.1f}% + 6px)'
        else:
            bar = f'right:{100 - z:.1f}%;width:{w:.1f}%'
            lab = f'right:calc({100 - z + w:.1f}% + 6px)'
        return (f'<li class="{cls}"><span class="dv-l">{html.escape(label)}</span>'
                f'<span class="dv-t" style="--z:{z:.1f}%"><i class="dv-b {k}" style="{bar}"></i>'
                f'<span class="dv-v" style="{lab}"><span aria-hidden="true">{arrow}</span> {html.escape(fmt(v))}</span></span></li>')

    items = ([row(*total, "dv-total")] if total else []) + [row(lab, v, "dv-me" if lab == bold else "") for lab, v in rows]
    return '<ul class="diverging">' + "".join(items) + "</ul>"


# Legend keys for a chart drawn with line_chart(gap=("bg", ...)).
GAP_KEYS = ('<span class="key gap-up"></span>Bulgaria higher '
            '<span class="key gap-down"></span>Bulgaria lower ')
