"""The housing conditions page: crowding, owners and tenants, housing costs, problems with homes and young
adults living with their parents. build_site passes in its shared page() wrapper. No figures are typed here;
every number comes from data/housing/ (Eurostat, EU-SILC)."""
from __future__ import annotations

import html

import embed
import nav
import topic_page as tp
import viz
from common import ROOT

DATA_DIR = ROOT / "data" / "housing"
PATH = "/housing-conditions/"
TENURE = {"own_clear": "Owners without a mortgage", "mortgage": "Owners with a mortgage or housing loan",
          "rent_market": "Tenants who pay market rent", "rent_free": "Tenants with a reduced rent, or living free"}
PROBLEMS = {"cold": "Cannot afford to keep the home warm", "damp": "Leaking roof, damp or rot",
            "noise": "Noise from neighbors or the street", "no_bath": "No bath, shower or indoor toilet"}


def available() -> bool:
    return (DATA_DIR / "meta.json").exists()


def load():
    by, meta = tp.read(DATA_DIR)
    for _k, g in [k for k in by if k[0] == "owner"]:
        rows = [(r, tp.at(by.get(("mortgage", g), []), r["period"])) for r in by[("owner", g)]]
        by[("own_clear", g)] = [{**r, "value": r["value"] - m["value"]} for r, m in rows if m]
    return by, meta


def pct(v: float) -> str:
    return f"{v:.1f}%"


def pair(by: dict, key: str) -> tuple[dict, dict | None]:
    c = by[(key, "BG")][-1]
    return c, tp.at(by.get((key, tp.EU), []), c["period"])


def sentences(by: dict) -> tuple[str, list[str]]:
    c, u = pair(by, "crowded")
    first = by[("crowded", "BG")][0]
    lead = f"In {c['period']}, {pct(c['value'])} of people in Bulgaria lived in an overcrowded home"
    lead += f", against {pct(u['value'])} in the EU." if u else "."
    rest = []
    ph = tp.rank_phrase(by, "crowded", c["period"], "highest")
    if ph:
        rest.append(f"That was {ph}.")
    d = round(c["value"] - first["value"], 1)
    if d:
        rest.append(f"The share has {'risen' if d > 0 else 'fallen'} from {pct(first['value'])} in {first['period']}.")
    o, ou = pair(by, "owner")
    rest.append(f"At the same time, {pct(o['value'])} of people live in a home their household owns"
                + (f", compared with {pct(ou['value'])} in the EU." if ou else "."))
    return lead, rest


def who_text(by: dict) -> str:
    k, ku = pair(by, "crowded_child")
    o, ou = pair(by, "crowded_old")
    r, ru = pair(by, "rooms")
    out = f"Children are affected most. In {k['period']}, {pct(k['value'])} of people under 18 lived in an overcrowded home"
    if k["value"] <= pair(by, "crowded")[0]["value"]:
        out = f"In {k['period']}, {pct(k['value'])} of people under 18 lived in an overcrowded home"
    out += f", against {pct(ku['value'])} in the EU." if ku else "."
    out += f" Among people aged 65 and over it was {pct(o['value'])}" + (f", against {pct(ou['value'])} in the EU." if ou else ".")
    out += f" Homes in Bulgaria have {r['value']:.1f} rooms per person on average" + (f", and {ru['value']:.1f} across the EU." if ru else ".")
    return out


def tenure_rows(by: dict) -> tuple[list[tuple], str]:
    y = by[("owner", "BG")][-1]["period"]
    rows = []
    for k, n in TENURE.items():
        b, u = (tp.at(by.get((k, g), []), y) for g in ("BG", tp.EU))
        if b:
            rows.append((n, b["value"], u["value"] if u else None))
    return rows, y


def tenure_text(by: dict) -> str:
    m, mu = pair(by, "mortgage")
    r, ru = pair(by, "rent_market")
    out = f"Mortgages are rare in Bulgaria. In {m['period']}, {pct(m['value'])} of people lived in a home with a mortgage or housing loan"
    if not mu or m["value"] >= mu["value"] / 2:
        out = f"In {m['period']}, {pct(m['value'])} of people lived in a home with a mortgage or housing loan"
    out += f", compared with {pct(mu['value'])} in the EU." if mu else "."
    return out + f" Tenants paying market rent made up {pct(r['value'])}" + (f", against {pct(ru['value'])} in the EU." if ru else ".")


def cost_text(by: dict) -> str:
    m, mu = pair(by, "cost_median")
    c, u = pair(by, "cost_heavy")
    q, qu = pair(by, "cost_heavy_poor")
    out = f"Half of people in Bulgaria lived in households that spent less than {pct(m['value'])} of their income on housing in {m['period']}"
    if mu:
        out += ", the same as in the EU." if mu["value"] == m["value"] else f". In the EU the figure was {pct(mu['value'])}."
    else:
        out += "."
    out += f" For {pct(c['value'])} of people, housing took more than 40% of income" + (f", against {pct(u['value'])} in the EU." if u else ".")
    top = max(by[("cost_heavy", "BG")], key=lambda r: r["value"])
    if top["period"] != c["period"]:
        out += f" The highest share in Bulgaria was {pct(top['value'])}, in {top['period']}."
    return out + (f" Among people below the poverty line, it was {pct(q['value'])} in {q['period']}"
                  + (f", against {pct(qu['value'])} in the EU." if qu else "."))


def problem_rows(by: dict) -> list[tuple]:
    """(name, survey year, Bulgaria, EU, first year, Bulgaria then)"""
    out = []
    for k, n in PROBLEMS.items():
        c, u = pair(by, k)
        f = by[(k, "BG")][0]
        out.append((n, c["period"], c["value"], u["value"] if u else None, f["period"], f["value"]))
    return out


def problem_text(by: dict) -> str:
    c, u = pair(by, "cold")
    out = f"In {c['period']}, {pct(c['value'])} of people in Bulgaria said they could not afford to keep their home warm enough"
    out += f", against {pct(u['value'])} in the EU." if u else "."
    d, du = pair(by, "damp")
    n, nu = pair(by, "noise")
    if du and nu and d["value"] < du["value"] and n["value"] < nu["value"]:
        out += " Damp and noise are reported less often in Bulgaria than in the EU."
    return out


def parents_text(by: dict) -> str:
    c, u = pair(by, "parents")
    m, w = pair(by, "parents_men")[0], pair(by, "parents_women")[0]
    return (f"In {c['period']}, {pct(c['value'])} of people aged 25 to 34 in Bulgaria lived with their parents"
            + (f", compared with {pct(u['value'])} in the EU." if u else ".")
            + f" The share was {pct(m['value'])} among men and {pct(w['value'])} among women.")


def break_note(by: dict, key: str) -> str:
    b = [r["period"] for r in by[(key, "BG")] if "b" in r["status"]]
    if not b:
        return ""
    return (f"Eurostat marks a change in how Bulgaria's figures were collected in {' and '.join(b)}, so compare the years "
            "before and after it with care.")


def build(page, fmt_date) -> tuple[str, dict]:
    by, meta = load()
    e = html.escape
    s = by[("crowded", "BG")]
    cur, u = pair(by, "crowded")
    p, p0 = cur["period"], s[0]["period"]
    lead, rest = sentences(by)
    got = fmt_date(meta["retrieved"])

    def src(key):
        return f"Eurostat, dataset {meta['series'][key]['dataset']}, retrieved {got}"

    def url(key):
        return tp.BROWSER.format(meta["series"][key]["dataset"])

    def cell(v):
        return f"<td>{pct(v)}</td>" if v is not None else "<td>n/a</td>"
    chips = [viz.chip(cur["value"] - u["value"], f"{viz.signed(cur['value'] - u['value'])} points vs the EU")] if u else []
    prev = tp.at(s, str(int(p) - 1))
    if prev:
        chips.append(viz.chip(cur["value"] - prev["value"], f"{viz.signed(cur['value'] - prev['value'])} points in a year"))
    trows, ty = tenure_rows(by)
    ttable = "\n".join(f'<tr><th scope="row">{e(n)}</th>{cell(b)}{cell(v)}</tr>' for n, b, v in trows)
    ptable = "\n".join(f'<tr><th scope="row">{e(n)}, {y}</th>{cell(b)}{cell(v)}<td>{pct(fv)} in {fy}</td></tr>'
                       for n, y, b, v, fy, fv in problem_rows(by))
    cols = [{r["period"]: r["value"] for r in by.get(k, [])} for k in
            (("crowded", "BG"), ("crowded", tp.EU), ("owner", "BG"), ("cost_heavy", "BG"), ("cold", "BG"), ("parents", "BG"))]
    rows = "\n".join(f'<tr><th scope="row">{r["period"]}</th>{"".join(cell(d.get(r["period"])) for d in cols)}</tr>' for r in reversed(s))
    title = f"People living in overcrowded homes, Bulgaria and EU, {p0} to {p}"
    cb = by[("cost_heavy", "BG")]
    ctitle = f"People in households that spend over 40% of income on housing, Bulgaria and EU, {cb[0]['period']} to {cb[-1]['period']}"
    yp = by[("parents", "BG")][-1]["period"]
    body = f"""
<article class="indicator">
  {nav.kicker("housing")}
  <h1>Housing conditions in Bulgaria</h1>
  <section class="hero">
    {embed.headline("housing-headline", PATH, "Housing conditions in Bulgaria", f"""
      <span class="num">{pct(cur['value'])}</span>
      <span class="num-label">People living in an overcrowded home, {p}{tp.est(cur)}</span>
      {viz.trend(chips, [r["value"] for r in s], caption=f"Share of people, {p0} to {p}")}""", source=src("crowded"), source_url=url("crowded"))}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>

  <section class="block">
    <h2>Overcrowded homes since {p0}</h2>
    <p>{e(who_text(by))}</p>
    {embed.block("overcrowding", PATH, title, tp.legend(hint="Share of people."),
                 tp.bg_eu_chart(by, "crowded", title, pct, tick_fmt=lambda v: f"{v:g}%", every=2, floor_zero=True), src("crowded"), url("crowded"))}
    <p class="note">A home counts as overcrowded when it has too few rooms for the people in it. Each household needs one shared
    room, one for each couple, one for every other adult, one for every two children under 12, and one for every two teenagers
    of the same sex. {break_note(by, "crowded")}</p>
  </section>
{tp.ranking_block(by, "crowded", p, f"Overcrowding across the EU, {p}", "Countries are listed from the highest share to the lowest.", pct, f"Share of people living in an overcrowded home, {p}.",
                  slug="overcrowding-eu", path=PATH, title=f"People living in overcrowded homes across the EU, {p}", source=src("crowded"))}

  <section class="block">
    <h2>Owners and tenants</h2>
    <p>{e(tenure_text(by))} Interest rates on home loans are on the <a href="/interest-rates-and-loans/">interest rates and loans</a> page.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Share of people, {ty}</th><th scope="col">Bulgaria</th><th scope="col">EU</th></tr></thead>
      <tbody>
{ttable}
      </tbody>
    </table></div>
  </section>

  <section class="block">
    <h2>What housing costs take from income</h2>
    <p>{e(cost_text(by))}</p>
    {embed.block("housing-costs", PATH, ctitle, tp.legend(hint="Share of people."),
                 tp.bg_eu_chart(by, "cost_heavy", ctitle, pct, tick_fmt=lambda v: f"{v:g}%", every=2, floor_zero=True), src("cost_heavy"), url("cost_heavy"))}
    <p class="note">Housing costs include rent, mortgage interest, electricity, heating, water, repairs and taxes on the home, after
    any housing benefits. What homes sell for is on the <a href="/house-prices/">house prices</a> page.</p>
  </section>

  <section class="block">
    <h2>Problems with homes</h2>
    <p>{e(problem_text(by))}</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Share of people, newest survey</th><th scope="col">Bulgaria</th><th scope="col">EU</th><th scope="col">Bulgaria, earlier</th></tr></thead>
      <tbody>
{ptable}
      </tbody>
    </table></div>
    <p class="note">Some of these questions are no longer asked every year. Where the EU column says n/a, Eurostat has no EU average for that year.</p>
  </section>

  <section class="block">
    <h2>Living with parents</h2>
    <p>{e(parents_text(by))}</p>
  </section>
{tp.ranking_block(by, "parents", yp, f"Adults aged 25 to 34 living with their parents, {yp}", "Countries are listed from the highest share to the lowest.", pct, f"Share of people aged 25 to 34 who live with their parents, {yp}.",
                  slug="living-with-parents-eu", path=PATH, title=f"People aged 25 to 34 living with their parents across the EU, {yp}", source=src("parents"))}

  <section class="block">
    <h2>Year by year</h2>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">Year</th><th scope="col">Overcrowded home</th><th scope="col">Overcrowded, EU</th><th scope="col">Home owned by the household</th><th scope="col">Housing over 40% of income</th><th scope="col">Cannot keep home warm</th><th scope="col">Aged 25 to 34, with parents</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table></div>
    <p class="note">All columns are for Bulgaria, except the one marked EU.</p>
    <p class="download"><a href="/data/housing-conditions.csv" download>Download all figures as CSV</a> (all EU countries)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union. The figures come from the yearly EU survey on income and living conditions, run in Bulgaria by the National Statistical Institute.</dd>
      {tp.source_rows(meta, fmt_date, {"crowded": "Overcrowding", "rooms": "Rooms per person", "owner": "Owners and tenants", "cost_heavy": "Housing over 40% of income", "cost_median": "Typical housing costs", "parents": "Living with parents", "cold": "Warm homes", "damp": "Damp and leaks", "noise": "Noise", "no_bath": "Bath and toilet"})}
      <dt>Retrieved</dt><dd>{got}</dd>
    </dl>
    <p>Text is generated from the data by code. The share of owners without a mortgage is all owners minus those with a mortgage.</p>
  </section>
{tp.reuse()}
</article>
"""
    summary = {"value": cur["value"], "period": p, "status": cur["status"], "lead": lead, "paras": [lead, " ".join(rest)],
               "source": {"label": f"Eurostat, dataset {meta['series']['crowded']['dataset']}", "url": url("crowded"),
                          "retrieved": meta["retrieved"]}}
    return page(f"Housing conditions in Bulgaria: {pct(cur['value'])} live in overcrowded homes in {p}", lead, PATH, body), summary
