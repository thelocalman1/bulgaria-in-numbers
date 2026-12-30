"""The life online page: internet use, shopping, public services and digital skills. build_site
passes in its shared page() wrapper. No figures are typed here; all come from data/online/."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "online"
PATH = "/life-online/"
USE = "internet_use"
# series -> row name in the comparison table
ACTIVITIES = {"calls": "Phone or video calls", "social": "Social networks", "news": "Reading news",
              "email": "Email", "shopping": "Buying something", "banking": "Internet banking",
              "public_services": "Website or app of a public authority (last 12 months)"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    return tp.read(DATA_DIR)


def pct(v: float) -> str:
    return f"{v:.1f}%"


def eu_part(by: dict, key: str, y: str) -> str:
    eu = tp.at(by.get((key, tp.EU), []), y)
    return f", against {pct(eu['value'])} across the EU" if eu else ""


def low(by: dict, key: str, y: str, what: str) -> str:
    ph = tp.rank_phrase(by, key, y, "lowest")
    return f" {what} {ph}." if ph else ""


def sentences(by: dict) -> tuple[str, list[str]]:
    bg = by[(USE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead = (f"In {y}, {pct(cur['value'])} of people aged 16 to 74 in Bulgaria had used the internet in the past "
            f"three months{eu_part(by, USE, y)}.")
    rest = []
    ph = tp.rank_phrase(by, USE, y, "lowest")
    if ph:
        rest.append(f"Bulgaria's share is {ph}.")
    ten = tp.at(bg, str(int(y) - 10))
    if ten:
        rest.append(f"Ten years earlier, in {ten['period']}, it was {pct(ten['value'])}.")
    n = tp.at(by.get(("internet_never", "BG"), []), y)
    if n:
        rest.append(f"The share who have never used the internet is {pct(n['value'])}.")
    return lead, rest


def age_text(by: dict) -> str:
    o, yo = by.get(("use_65_74", "BG")), by.get(("use_16_24", "BG"))
    if not o or not yo:
        return ""
    y = o[-1]["period"]
    young = tp.at(yo, y)
    if not young:
        return ""
    s = (f"Among people aged 16 to 24, {pct(young['value'])} were online in {y}{eu_part(by, 'use_16_24', y)}. "
         f"Among those aged 65 to 74 the share was {pct(o[-1]['value'])}{eu_part(by, 'use_65_74', y)}.")
    h = by.get(("home_internet", "BG"))
    if h:
        s += (f" A connection is rarely what is missing: {pct(h[-1]['value'])} of households had internet access in "
              f"{h[-1]['period']}{eu_part(by, 'home_internet', h[-1]['period'])}."
              if h[-1]["value"] > 90 else
              f" In {h[-1]['period']}, {pct(h[-1]['value'])} of households had internet access"
              f"{eu_part(by, 'home_internet', h[-1]['period'])}.")
    return s


def shopping_text(by: dict) -> str:
    s = by[("shopping", "BG")]
    cur, y = s[-1], s[-1]["period"]
    out = (f"In {y}, {pct(cur['value'])} of people in Bulgaria had bought something online in the past three "
           f"months{eu_part(by, 'shopping', y)}.")
    out += low(by, "shopping", y, "That is")
    if len(s) > 1:
        out += f" In {s[0]['period']} it was {pct(s[0]['value'])}."
    return out


def skills_text(by: dict) -> str:
    s = by[("skills", "BG")]
    cur, y = s[-1], s[-1]["period"]
    return (f"In {y}, {pct(cur['value'])} of people in Bulgaria had at least basic digital skills"
            f"{eu_part(by, 'skills', y)}." + low(by, "skills", y, "The share is"))


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    bg = by[(USE, "BG")]
    cur, y = bg[-1], bg[-1]["period"]
    lead, rest = sentences(by)
    start = bg[0]["period"]
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])

    def tick(v):
        return f"{v:g}%"
    title = f"People who use the internet, Bulgaria and EU, {start} to {y}"
    sy = by[("shopping", "BG")][-1]["period"]
    stitle = f"People who shop online, Bulgaria and EU, {by[('shopping', 'BG')][0]['period']} to {sy}"
    ky = by[("skills", "BG")][-1]["period"]

    arows = []
    for key, name in ACTIVITIES.items():
        s = by.get((key, "BG"))
        r = tp.at(s or [], y)
        if not r:
            continue
        u = tp.at(by.get((key, tp.EU), []), y)
        order = tp.ranked(by, key, y, high_first=True)
        pos = next(i + 1 for i, (g, _v) in enumerate(order) if g == "BG")
        arows.append((r["value"], f'<tr><th scope="row">{e(name)}</th><td>{pct(r["value"])}</td>'
                      f'<td>{pct(u["value"]) if u else "n/a"}</td><td>{pos} of {len(order)}</td></tr>'))
    arows.sort(key=lambda x: -x[0])

    idx = {k: {r["period"]: r for r in s} for k, s in by.items()}

    def cell(key, p, geo="BG"):
        r = idx.get((key, geo), {}).get(p)
        return pct(r["value"]) if r else "n/a"
    trows = "\n".join(
        f'<tr><th scope="row">{r["period"]}{tp.est(r)}</th><td>{pct(r["value"])}</td>'
        f'<td>{cell(USE, r["period"], tp.EU)}</td>'
        + "".join(f'<td>{cell(k, r["period"])}</td>' for k in ("internet_never", "shopping", "banking", "home_internet"))
        + "</tr>" for r in reversed(bg))
    trend = viz.trend([], [r["value"] for r in bg[-15:]], caption=f"Bulgaria, {bg[-15:][0]['period']} to {y}")
    body = f"""
<article class="indicator">
  {nav.kicker("online")}
  <h1>Life online in Bulgaria</h1>
  <section class="hero">
    {embed.headline("life-online-headline", PATH, "Internet use in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">People aged 16 to 74 who use the internet, {y}{tp.est(cur)}</span>
      {trend}""",
                    like="internet-use")}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Internet use since {start}, Bulgaria and the EU</h2>
    {embed.block("internet-use", PATH, title, tp.legend(hint="Used the internet in the past three months, people aged 16 to 74."),
                 tp.bg_eu_chart(by, USE, title, pct, tick_fmt=tick), src(USE), url(USE))}
    <p>{e(age_text(by))}</p>
  </section>
{tp.ranking_block(by, USE, y, f"Internet use across the EU, {y}", "Countries are listed from the highest share to the lowest.", pct, f"People aged 16 to 74 who used the internet in the past three months, {y}.",
                  slug="internet-use-eu", path=PATH, title=f"Internet use across the EU, {y}", source=src(USE))}

  <section class="block">
    <h2>What people do online</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Share of people aged 16 to 74, {y}</th><th scope="col">Bulgaria</th><th scope="col">EU</th><th scope="col">Bulgaria's place, from the highest</th></tr></thead>
      <tbody>{"".join(h for _v, h in arows)}</tbody>
    </table></div>
    <p class="note">Shares are of everyone aged 16 to 74, including people who are not online. Unless noted, they cover the three months before the survey.</p>
  </section>

  <section class="block">
    <h2>Shopping online</h2>
    <p>{e(shopping_text(by))}</p>
    {embed.block("online-shopping", PATH, stitle, tp.legend(hint="Bought something online in the past three months, people aged 16 to 74."),
                 tp.bg_eu_chart(by, "shopping", stitle, pct, tick_fmt=tick, every=1), src("shopping"), url("shopping"))}
  </section>
{tp.ranking_block(by, "shopping", sy, f"Online shoppers across the EU, {sy}", "Countries are listed from the highest share to the lowest.", pct, f"People aged 16 to 74 who bought something online in the past three months, {sy}.",
                  slug="online-shopping-eu", path=PATH, title=f"Online shoppers across the EU, {sy}", source=src("shopping"))}
{tp.ranking_block(by, "skills", ky, "Digital skills", skills_text(by) + " Countries are listed from the highest share to the lowest.", pct, f"People aged 16 to 74 with at least basic digital skills, {ky}.",
                  slug="digital-skills-eu", path=PATH, title=f"People with at least basic digital skills across the EU, {ky}", source=src("skills"))}

  <section class="block two">
    <div>
      <h2>Where the figures come from</h2>
      <p>Every EU country asks its residents the same questions once a year in the survey on the use of
      information technology in households. The National Statistical Institute runs it in Bulgaria.
      Small changes from one year to the next can come from the sample.</p>
    </div>
    <div>
      <h2>What counts as basic digital skills</h2>
      <p>People are asked what they have done online or on a computer in the past three months. The
      tasks cover five areas: finding information, communicating, creating content, staying safe and
      solving problems. To count as having basic skills, a person must have done at least one task in
      each area. How companies use technology is on the
      <a href="/innovation-and-ai/">innovation and AI</a> page.</p>
    </div>
  </section>

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Year</th><th scope="col">Bulgaria, use the internet</th><th scope="col">EU, use the internet</th><th scope="col">Bulgaria, never used it</th><th scope="col">Shop online</th><th scope="col">Bank online</th><th scope="col">Households with internet</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/life-online.csv" download>Download as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union, from the yearly survey carried out in Bulgaria by the National Statistical Institute</dd>
      {tp.source_rows(meta, fmt_date, {USE: "Internet use", "shopping": "Online shopping", "banking": "Banking, email, calls, news and social networks", "public_services": "Public authorities online", "skills": "Digital skills", "home_internet": "Households with internet"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. Values are those published by Eurostat; the rankings
    and comparisons over time are our calculation.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": y, "status": cur["status"], "lead": lead,
               "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series'][USE]['dataset']}", "url": url(USE),
                          "retrieved": meta["retrieved"]}}
    return page(f"Life online in Bulgaria: {pct(cur['value'])} use the internet in {y}", lead, PATH, body), summary
