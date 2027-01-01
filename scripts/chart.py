"""Render a line chart as inline SVG. Pure functions, no dependencies."""
from __future__ import annotations

import csv
import html
import json
import math

from common import ROOT, month_short, month_name

PAD_L, PAD_R, PAD_T, PAD_B = 40, 84, 16, 36


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    span = hi - lo or 1
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=mag * 10)
    start = math.floor(lo / step) * step
    # The last tick is always at or above hi, so no line is drawn above the plot.
    ticks, t = [round(start, 6)], start
    while ticks[-1] < round(hi, 6):
        t += step
        ticks.append(round(t, 6))
    return ticks


def _pct(v: float) -> str:
    return f"{v:g}%"


def _year_start(period: str) -> str | None:
    return period[:4] if period.endswith("-01") else None


def wrap_label(name: str, width: int) -> list[str]:
    """Break a line's name into two rows of about equal length when it is longer than width characters."""
    words = name.split()
    if len(name) <= width or len(words) < 2:
        return [name]
    cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(cuts, key=lambda c: max(len(c[0]), len(c[1]))))


def line_chart(series: list[dict], title: str, W: int = 720, H: int = 360, cls: str = "",
               tick_fmt=_pct, value_fmt=None, x_label=_year_start, hover_label=month_short,
               floor_zero: bool = True, pad_r: int = PAD_R, gap: tuple[str, str] | None = None,
               notes: bool = False, peak: bool = False, y_domain: tuple[float, float] | None = None,
               axis: list[str] | None = None) -> str:
    """series: [{name, key, points:[{period,value,status}]}]; first is primary. Color via CSS .s-<key>.

    The defaults draw monthly percentages. Other charts pass their own formatters; when
    value_fmt is given, the tooltip data carries the formatted text (svg data-raw).

    gap=(a, b) shades the space between series a and b: red where a is higher, green where it
    is lower (site color rule, see viz.py). notes=True writes the dated notes from
    data/charts/notes.csv on the primary line; peak=True also marks the primary's highest point.
    Notes are drawn on wide charts only, where there is room. y_domain=(lo, hi) widens the
    scale to include that range, so small multiples can share one scale. axis lists every period
    the horizontal scale should have, so years without a value still take up their space."""
    raw = value_fmt is not None
    value_fmt = value_fmt or (lambda v: f"{v:.1f}%")
    periods = sorted({p["period"] for s in series for p in s["points"]} | set(axis or []))
    xi = {p: i for i, p in enumerate(periods)}
    vals = [p["value"] for s in series for p in s["points"]]
    if y_domain:  # shared scale for small multiples
        vals = vals + list(y_domain)
    ticks = nice_ticks(min(0, min(vals)) if floor_zero else min(vals), max(vals), 5 if H >= 340 else 4)
    lo, hi = ticks[0], ticks[-1]
    # Labels at the line ends and beside the scale get the room they need, so nothing is cut off.
    end_lines = {s["key"]: s["end_label"].split("\n") if "end_label" in s
                 else wrap_label(s["name"], 20 if W >= 600 else 10) for s in series}
    end_texts = [t for ls in end_lines.values() for t in ls] + [value_fmt(s["points"][-1]["value"]) for s in series]
    pad_r = max(pad_r, round(12 + 7.8 * max(map(len, end_texts))))
    pad_l = max(PAD_L, round(13 + 7.2 * max(len(tick_fmt(t)) for t in ticks)))
    pw, ph = W - pad_l - pad_r, H - PAD_T - PAD_B

    def x(p):
        return pad_l + pw * xi[p] / max(1, len(periods) - 1)

    def y(v):
        return PAD_T + ph * (hi - v) / (hi - lo)

    out = [f'<svg class="chart {cls}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{html.escape(title)}" preserveAspectRatio="xMidYMid meet"{" data-raw" if raw else ""} '
           f'data-names="{html.escape(json.dumps({s["key"]: s["name"] for s in series}))}">']
    for t in ticks:
        cls = "grid zero" if t == 0 else "grid"
        out.append(f'<line class="{cls}" x1="{pad_l}" x2="{W - pad_r}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>')
        out.append(f'<text class="tick" x="{pad_l - 8}" y="{y(t) + 4:.1f}" text-anchor="end">'
                   f'{tick_fmt(t)}</text>')
    for p in periods:
        lab = x_label(p)
        if lab:
            out.append(f'<text class="tick" x="{x(p):.1f}" y="{H - 12}" text-anchor="middle">{lab}</text>')
    if gap:
        out.extend(_gap_paths(series, gap, x, y))
    # Draw secondary series first so the primary sits on top.
    end_labels = []
    for s in reversed(series):
        pts = s["points"]
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(p['period']):.1f},{y(p['value']):.1f}"
                     for i, p in enumerate(pts))
        # Colors come from CSS (.s-<key>) so the chart follows light and dark mode.
        # pathLength="1" lets CSS draw the line in without measuring it (see motion.js).
        out.append(f'<path class="line s-{s["key"]}" d="{d}" pathLength="1"/>')
        last = pts[-1]
        hollow = " hollow" if last["status"] == "e" else ""
        out.append(f'<circle class="end s-{s["key"]}{hollow}" cx="{x(last["period"]):.1f}" '
                   f'cy="{y(last["value"]):.1f}" r="4.5"/>')
        # An optional end_label (lines split by "\n") replaces the name at the line's end.
        lines = end_lines[s["key"]]
        end_labels.append([y(last["value"]), x(last["period"]), lines, last["value"], s["key"],
                           "end_label" in s])
    # Keep end labels from overlapping (simple vertical spread).
    end_labels.sort()
    for i in range(1, len(end_labels)):
        gap = 15 * len(end_labels[i - 1][2]) + 15
        if end_labels[i][0] - end_labels[i - 1][0] < gap:
            end_labels[i][0] = end_labels[i - 1][0] + gap
    for ly, lx, lines, v, key, colored in end_labels:
        cls = f"endlabel c-{key}" if colored else "endlabel"
        for k, line in enumerate(lines):
            out.append(f'<text class="{cls}" x="{lx + 10:.1f}" y="{ly - 2 + 15 * k:.1f}">{html.escape(line)}</text>')
        out.append(f'<text class="endvalue" x="{lx + 10:.1f}" y="{ly - 2 + 15 * len(lines):.1f}">{html.escape(value_fmt(v))}</text>')
    if (notes or peak) and W >= 600:
        out.extend(_notes(series[0]["points"], periods, x, y, W - pad_r, value_fmt, notes, peak))
    # Invisible hover columns carrying data for the tooltip script (assets/chart.js). Each one
    # also holds a <title>, so without JavaScript a mouse pointer still shows the month and
    # values; the script removes the titles when it takes over.
    by_key = {s["key"]: {p["period"]: p for p in s["points"]} for s in series}
    names = {s["key"]: s["name"] for s in series}
    step = pw / max(1, len(periods) - 1)

    def tip_value(pt):
        if raw:
            return value_fmt(pt["value"])
        return f'{pt["value"]:.1f}%' + (" (flash)" if pt["status"] == "e" else "")

    for p in periods:
        here = [k for k in by_key if p in by_key[k]]
        if not here:   # a year listed in axis that has no value
            continue
        if raw:
            data = " ".join(f'data-{k}="{html.escape(value_fmt(by_key[k][p]["value"]))}"' for k in here)
        else:
            data = " ".join(f'data-{k}="{by_key[k][p]["value"]:.1f}{"*" if by_key[k][p]["status"] == "e" else ""}"'
                            for k in here)
        ys = " ".join(f'data-y-{k}="{y(by_key[k][p]["value"]):.1f}"' for k in here)
        label = hover_label(p)
        title = label + ": " + ", ".join(f"{names[k]} {tip_value(by_key[k][p])}" for k in here)
        out.append(f'<rect class="hit" x="{x(p) - step / 2:.1f}" y="{PAD_T}" width="{step:.1f}" '
                   f'height="{ph}" data-label="{html.escape(label)}" data-x="{x(p):.1f}" {data} {ys}>'
                   f'<title>{html.escape(title)}</title></rect>')
    out.append(f'<line class="crosshair" x1="0" x2="0" y1="{PAD_T}" y2="{PAD_T + ph}"/>')
    out.append("</svg>")
    return "\n".join(out)


def _gap_paths(series, gap, x, y) -> list[str]:
    """Filled shapes between two series, split where the lines cross."""
    by = {s["key"]: {p["period"]: p["value"] for p in s["points"]} for s in series}
    a, b = by.get(gap[0], {}), by.get(gap[1], {})
    common = sorted(set(a) & set(b))
    out = []

    def poly(x1, a1, b1, x2, a2, b2, up):
        out.append(f'<path class="gap {"up" if up else "down"}" d="M{x1:.1f},{y(a1):.1f}L{x2:.1f},{y(a2):.1f}'
                   f'L{x2:.1f},{y(b2):.1f}L{x1:.1f},{y(b1):.1f}Z"/>')
    for p, q in zip(common, common[1:]):
        da, dq = a[p] - b[p], a[q] - b[q]
        if da * dq >= 0:
            if da or dq:
                poly(x(p), a[p], b[p], x(q), a[q], b[q], da + dq > 0)
        else:
            f = da / (da - dq)
            xm = x(p) + f * (x(q) - x(p))
            vm = a[p] + f * (a[q] - a[p])
            poly(x(p), a[p], b[p], xm, vm, vm, da > 0)
            poly(xm, vm, vm, x(q), a[q], b[q], dq > 0)
    return out


def load_notes() -> dict[str, str]:
    path = ROOT / "data" / "charts" / "notes.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["period"]: r["label"] for r in csv.DictReader(f)}


def _notes(points, periods, x, y, right, value_fmt, notes, peak) -> list[str]:
    by = {p["period"]: p for p in points}
    marks = []
    if peak and points:
        top = max(points, key=lambda p: p["value"])
        if top is not points[-1]:
            marks.append((top["period"], f"Peak {value_fmt(top['value'])}, {month_name(top['period'])}", 6))
    if notes:
        for p, label in load_notes().items():
            if p in by and p != periods[0]:
                marks.append((p, label, 90))
    out = []
    for p, label, rise in marks:
        px, py = x(p), y(by[p]["value"])
        end = px > right - 150
        out.append(f'<line class="note-line" x1="{px:.1f}" x2="{px:.1f}" y1="{py - 6:.1f}" y2="{py - 6 - rise:.1f}"/>')
        out.append(f'<text class="note" x="{px + (-6 if end else 6):.1f}" y="{py - rise - 2:.1f}" '
                   f'text-anchor="{"end" if end else "start"}">{html.escape(label)}</text>')
    return out
