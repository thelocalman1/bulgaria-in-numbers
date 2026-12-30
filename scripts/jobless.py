"""The part of the unemployment page on long-term unemployment and on young people who neither work nor
study (data/jobless/, Eurostat). No figures are typed here."""
from __future__ import annotations

import html

import embed
import topic_page as tp
from common import ROOT

DATA_DIR = ROOT / "data" / "jobless"


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def _eu(by: dict, key: str, p: str) -> str:
    u = tp.at(by.get((key, tp.EU), []), p)
    return f", against {pct(u['value'])} in the EU" if u else ""


def long_text(by: dict) -> str:
    s = by[("long_term", "BG")]
    c, top = s[-1], max(s, key=lambda r: r["value"])
    out = f"In {c['period']}, {pct(c['value'])} of Bulgaria's labor force had been out of work for a year or longer{_eu(by, 'long_term', c['period'])}."
    if top is not c:
        out += f" At the peak in {top['period']} it was {pct(top['value'])}."
    if c["value"] <= min(r["value"] for r in s):
        out += f" The latest figure is the lowest since at least {s[0]['period']}."
    return out


def neet_text(by: dict) -> str:
    s = by[("neet", "BG")]
    c, prev = s[-1], s[-2]
    out = (f"In {c['period']}, {pct(c['value'])} of people aged 15 to 29 in Bulgaria had no job and were not in school, university or "
           f"training{_eu(by, 'neet', c['period'])}.")
    ph = tp.rank_phrase(by, "neet", c["period"], "highest")
    if ph:
        out += f" The share was {ph}."
    d = round(c["value"] - prev["value"], 1)
    if d:
        out += f" It {'rose' if d > 0 else 'fell'} from {pct(prev['value'])} in {prev['period']}."
    return out


def section(path: str, fmt_date) -> str:
    by, meta = load()
    e = html.escape

    def chart(key, slug, what, hint):
        s = by[(key, "BG")]
        title = f"{what}, Bulgaria and EU, {s[0]['period']} to {s[-1]['period']}"
        ds = meta["series"][key]["dataset"]
        return embed.block(slug, path, title, tp.legend(hint=hint),
                           tp.bg_eu_chart(by, key, title, pct, tick_fmt=lambda v: f"{v:g}%", every=2, floor_zero=True),
                           f"Eurostat, dataset {ds}, retrieved {fmt_date(meta['retrieved'])}", tp.BROWSER.format(ds))
    return f"""
  <section class="block" id="long-term">
    <h2>Out of work for a year or longer</h2>
    <p>{e(long_text(by))}</p>
    {chart("long_term", "long-term-unemployment", "Long-term unemployment", "Unemployed for a year or longer, % of the labor force.")}
  </section>

  <section class="block" id="young">
    <h2>Young people not in work or education</h2>
    <p>{e(neet_text(by))}</p>
    {chart("neet", "young-not-working", "Young people not in work, education or training", "Share of people aged 15 to 29, %.")}
    <p class="note">This group is wider than the young unemployed. It also includes young people who are not looking for a job, for
    example because they care for children or relatives.</p>
    <p class="download"><a href="/data/long-term-unemployment.csv" download>Download both series as CSV</a> (all EU countries)</p>
  </section>"""


def source_row(fmt_date) -> str:
    return tp.source_rows(load()[1], fmt_date, {"long_term": "Long-term unemployment", "neet": "Young people not in work or education"})
