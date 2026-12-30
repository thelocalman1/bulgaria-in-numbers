"""The elections page. build_site passes in its shared page() wrapper.

Every figure comes from data/elections/ (CIK results pages). Party and candidate names are
written in Latin letters with Bulgaria's official transliteration system (Transliteration Act,
2009); the best-known parties also get their usual English name from ENGLISH below."""
from __future__ import annotations

import csv
import html
import json
import re

import embed
import nav
import topic_page as tp
from chart import line_chart
from common import ROOT

DATA_DIR = ROOT / "data" / "elections"
PATH = "/elections/"
KIND = {"parliament": "National Assembly", "president": "President", "europe": "European Parliament"}
THRESHOLD = 4.0     # % of valid votes needed for seats in the National Assembly (Electoral Code; also on CIK's page)

# Usual English names of parties that won seats since 2021 (names only, no figures).
ENGLISH = {
    "ГЕРБ-СДС": "GERB-SDS",
    "ПРОГРЕСИВНА БЪЛГАРИЯ": "Progressive Bulgaria",
    "КОАЛИЦИЯ ПРОДЪЛЖАВАМЕ ПРОМЯНАТА – ДЕМОКРАТИЧНА БЪЛГАРИЯ": "We Continue the Change - Democratic Bulgaria (PP-DB)",
    "ПРОДЪЛЖАВАМЕ ПРОМЯНАТА – ДЕМОКРАТИЧНА БЪЛГАРИЯ": "We Continue the Change - Democratic Bulgaria (PP-DB)",
    "ПРОДЪЛЖАВАМЕ ПРОМЯНАТА": "We Continue the Change (PP)",
    "ДЕМОКРАТИЧНА БЪЛГАРИЯ – ОБЕДИНЕНИЕ": "Democratic Bulgaria (DB)",
    "ВЪЗРАЖДАНЕ": "Vazrazhdane (Revival)",
    "Движение за права и свободи - ДПС": "Movement for Rights and Freedoms (DPS)",
    "Движение за права и свободи – ДПС": "Movement for Rights and Freedoms (DPS)",
    "ДПС-Ново начало": "DPS - New Beginning",
    "ДПС – НОВО НАЧАЛО": "DPS - New Beginning",
    "БСП – ОБЕДИНЕНА ЛЕВИЦА": "BSP - United Left",
    "БСП ЗА БЪЛГАРИЯ": "BSP for Bulgaria",
    "ПП ИМА ТАКЪВ НАРОД": "There Is Such a People (ITN)",
    "ИМА ТАКЪВ НАРОД": "There Is Such a People (ITN)",
    "ПП ВЕЛИЧИЕ": "Velichie (Greatness)",
    "ПП МЕЧ": "MECh",
    "АЛИАНС ЗА ПРАВА И СВОБОДИ – АПС": "Alliance for Rights and Freedoms (APS)",
    "БЪЛГАРСКИ ВЪЗХОД": "Bulgarian Rise",
    "СИНЯ БЪЛГАРИЯ": "Blue Bulgaria",
    "ИЗПРАВИ СЕ! МУТРИ ВЪН!": "Stand Up! Thugs Out!",
}

_TR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
       "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
       "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu", "я": "ya"}


SMALL = {"за", "на", "и", "в", "с", "от", "до", "по"}


def _tr_word(w: str) -> str:
    low = w.lower()
    t = re.sub(r"ия$", "ia", low)
    t = "".join(_TR.get(c, c) for c in t)
    if w.isupper() and len(w) > 1:
        return t.upper()
    if w[:1].isupper():
        return t[:1].upper() + t[1:]
    return t


def translit(s: str) -> str:
    """Bulgarian official transliteration (Transliteration Act; 'ия' at the end of a word is 'ia')."""
    return re.sub(r"[А-Яа-я]+", lambda m: _tr_word(m.group()), s)


def name(n: str, kind: str) -> str:
    if n in ENGLISH:
        return ENGLISH[n]
    if kind == "president":
        # "Iliana Malinova Yotova and Kiril ..." -> the presidential candidate's first and last name
        person = re.split(r"\s+и\s+", n)[0].split()
        return translit(f"{person[0]} {person[-1]}" if len(person) > 1 else n)
    words = []
    for w in n.split():
        if w.lower() in SMALL:
            words.append(translit(w.lower()))
        elif w.isupper() and len(re.sub(r"[^А-Я]", "", w)) > 4:   # CIK writes most party names in capitals
            words.append(translit(re.sub(r"[А-Я]+", lambda m: m.group().capitalize(), w)))
        else:
            words.append(translit(w))
    return " ".join(words)


def available() -> bool:
    return (DATA_DIR / "turnout.csv").exists()


def load():
    with (DATA_DIR / "turnout.csv").open(newline="") as f:
        turnout = list(csv.DictReader(f))
    for t in turnout:
        for k in ("registered", "added", "voted", "valid_for_parties", "round"):
            t[k] = int(t[k])
        t["turnout"] = float(t["turnout"])
    with (DATA_DIR / "results.csv").open(newline="") as f:
        results = list(csv.DictReader(f))
    for r in results:
        r["votes"] = int(r["votes"])
        r["share"] = float(r["share"]) if r["share"] else None
        r["seats"] = int(r["seats"]) if r["seats"] else 0
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    return turnout, results, meta


def day(d: str) -> str:
    y, m, dd = d.split("-")
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December"]
    return f"{int(dd)} {months[int(m) - 1]} {y}"


def label(t: dict) -> str:
    s = f"{KIND[t['kind']]}, {day(t['date'])}"
    if t["kind"] == "president":
        s += f", round {t['round']}"
    return s


def rows_for(results: list[dict], t: dict) -> list[dict]:
    rows = [r for r in results if r["election"] == t["election"] and r["kind"] == t["kind"]]
    return sorted(rows, key=lambda r: -r["votes"])


def sentences(turnout: list[dict], results: list[dict]) -> tuple[str, list[str]]:
    last = turnout[-1]
    what = {"parliament": "the election for the National Assembly", "europe": "the European Parliament election",
            "president": ("the second round of the presidential election" if last["round"] == 2
                          else "the presidential election")}[last["kind"]]
    lead = (f"In Bulgaria's most recent national vote, {what} on {day(last['date'])}, "
            f"{last['turnout']:.1f}% of voters on the electoral lists cast a ballot, according to the "
            f"Central Election Commission.")
    rest = []
    parl = [t for t in turnout if t["kind"] == "parliament"]
    if len(parl) >= 2:
        hi = max(parl, key=lambda t: t["turnout"])
        lo = min(parl, key=lambda t: t["turnout"])
        rest.append(f"Bulgarians have elected a new National Assembly {len(parl)} times since {parl[0]['date'][:4]}. "
                    f"Turnout in those votes ranged from {lo['turnout']:.1f}% on {day(lo['date'])} to "
                    f"{hi['turnout']:.1f}% on {day(hi['date'])}.")
    lp = parl[-1] if parl else None
    if lp:
        top = rows_for(results, lp)[0]
        seats = f" and {top['seats']} of the 240 seats" if top["seats"] else ""
        rest.append(f"In the latest of them, on {day(lp['date'])}, {name(top['name'], 'parliament')} came first with "
                    f"{top['share']:.1f}% of the valid votes{seats}.")
    return lead, rest


def parl_block(results: list[dict], t: dict) -> str:
    e = html.escape
    rows = rows_for(results, t)
    big = [r for r in rows if r["share"] is not None and (r["seats"] or r["share"] >= 1.0)]
    small = [r for r in rows if r not in big]
    top = max(r["share"] or 0 for r in big) or 1
    items = "\n".join(
        f'<li class="{"me" if r["seats"] else ""}"><span class="c">{e(name(r["name"], t["kind"]))}</span>'
        f'<span class="bar"><i style="width:{100 * r["share"] / top:.1f}%"></i></span>'
        f'<span class="v">{r["share"]:.1f}%{" &middot; " + str(r["seats"]) + " seats" if r["seats"] else ""}</span></li>'
        for r in big)
    rest = sum(r["votes"] for r in small)
    total = t["valid_for_parties"]
    tail = (f" The other {len(small)} parties, coalitions and independent candidates together won "
            f"{rest:,} votes, {rest / total * 100:.1f}% of the valid votes." if small and total else "")
    seats_total = {"parliament": 240, "europe": 17}.get(t["kind"])
    head = f"Result of the {KIND[t['kind']]} election on {day(t['date'])}"
    note = (f"Share of valid votes cast for parties, coalitions and independent candidates. Parties need "
            f"at least {THRESHOLD:g}% of the valid votes to win seats in the National Assembly. "
            if t["kind"] == "parliament" else "Share of valid votes. ")
    if seats_total:
        note += f"Highlighted parties won seats, out of {seats_total}."
    return f"""
  <section class="block">
    <h2>{e(head)}</h2>
    <p>Parties with seats or at least 1% of the vote. Names in Latin letters; see the CIK page for the original Bulgarian names.{e(tail)}</p>
    {embed.visual(f"election-{t['kind']}", PATH, f"Election to the {KIND[t['kind']]}, {day(t['date'])}", f"""<ol class="ranking">
{items}
    </ol>""",
                  legend="Share of valid votes for parties, coalitions and independent candidates.",
                  source="Central Election Commission (CIK), results.cik.bg", source_url=t["url"])}
    <p class="note">{e(note)} <a href="{e(t['url'])}">Results on the CIK website</a>.</p>
  </section>"""


def pres_block(results: list[dict], tours: list[dict]) -> str:
    e = html.escape
    parts = []
    for t in tours:
        rows = [r for r in rows_for(results, t) if r["share"] is not None][:6 if t["round"] == 1 else 2]
        top = max(r["share"] for r in rows) or 1
        items = "\n".join(
            f'<li class="{"me" if i == 0 else ""}"><span class="c">{e(name(r["name"], "president"))}</span>'
            f'<span class="bar"><i style="width:{100 * r["share"] / top:.1f}%"></i></span>'
            f'<span class="v">{r["share"]:.1f}%</span></li>' for i, r in enumerate(rows))
        parts.append(f'<h3>Round {t["round"]}, {day(t["date"])}, turnout {t["turnout"]:.1f}%</h3>\n'
                     + "    " + embed.visual(
                         f"election-president-round-{t['round']}", PATH,
                         f"Presidential election, round {t['round']}, {day(t['date'])}",
                         f'<ol class="ranking">\n{items}\n    </ol>',
                         legend=f"Share of valid votes, %. Turnout {t['turnout']:.1f}%.",
                         source="Central Election Commission (CIK), results.cik.bg", source_url=t["url"]))
    return f"""
  <section class="block">
    <h2>The latest presidential election</h2>
    <p>Candidates run in pairs, for president and vice president; the names below are the presidential
    candidates. The first round shows the six pairs with the most votes.</p>
    {"".join(parts)}
    <p class="note"><a href="{e(tours[-1]['url'])}">Results on the CIK website</a>.</p>
  </section>"""


def build(page, fmt_date) -> tuple[str, dict]:
    turnout, results, meta = load()
    e = html.escape
    last = turnout[-1]
    lead, rest = sentences(turnout, results)

    parl = [t for t in turnout if t["kind"] == "parliament"]
    others = [t for t in turnout if t["kind"] != "parliament"]
    series = [{"name": "National Assembly", "key": "bg", "end_label": "National\nAssembly",
               "points": [{"period": t["date"], "value": t["turnout"], "status": ""} for t in parl]}]
    title = f"Turnout in National Assembly elections, {parl[0]['date'][:4]} to {parl[-1]['date'][:4]}" if parl else ""
    chart_block = ""
    if len(parl) >= 2:
        opts = dict(tick_fmt=lambda v: f"{v:g}%", value_fmt=lambda v: f"{v:.1f}%", hover_label=day,
                    x_label=lambda p: p[:4] if p == next(t["date"] for t in parl if t["date"][:4] == p[:4]) else "")
        chart = (line_chart(series, title, 720, 320, "wide", **opts)
                 + line_chart(series, title, 360, 260, "narrow", **opts))
        chart_block = f"""
  <section class="block">
    <h2>Turnout in each National Assembly election</h2>
    {embed.block("election-turnout", PATH, title,
                 '<span class="key s-bg"></span>Voters who cast a ballot, % of voters on the lists',
                 chart, f"Central Election Commission (CIK), results.cik.bg, retrieved {fmt_date(meta['retrieved'])}",
                 "https://results.cik.bg/")}
    <p class="note">Points are elections, not equally spaced in time. Bulgaria held {len(parl)} National Assembly elections between {day(parl[0]['date'])} and {day(parl[-1]['date'])}, most of them early elections called after parliaments failed to form a lasting government.</p>
  </section>"""

    blocks = [chart_block]
    if parl:
        blocks.append(parl_block(results, parl[-1]))
    pres = [t for t in turnout if t["kind"] == "president"]
    if pres:
        latest_slug = pres[-1]["election"].split("/")[0]
        blocks.append(pres_block(results, [t for t in pres if t["election"].split("/")[0] == latest_slug]))
    eu = [t for t in turnout if t["kind"] == "europe"]
    if eu:
        blocks.append(parl_block(results, eu[-1]))

    trows = "\n".join(
        f'<tr><th scope="row">{day(t["date"])}</th><td>{e(KIND[t["kind"]])}{" round " + str(t["round"]) if t["kind"] == "president" else ""}</td>'
        f'<td>{t["turnout"]:.1f}%</td><td>{t["registered"] + t["added"]:,}</td><td>{t["voted"]:,}</td>'
        f'<td>{e(name(rows_for(results, t)[0]["name"], t["kind"]))}</td></tr>'
        for t in reversed(turnout))
    body = f"""
<article class="indicator">
  {nav.kicker("elections")}
  <h1>Elections in Bulgaria</h1>
  <section class="hero">
    {embed.headline("elections-headline", PATH, "Voter turnout in Bulgaria", f"""
      <span class="num">{last['turnout']:.1f}%</span>
      <span class="num-label">Turnout, {e(label(last))}</span>""",
                    source=f"Central Election Commission (CIK), results.cik.bg, retrieved {fmt_date(meta['retrieved'])}", source_url=last["url"])}
    <div class="explain">
      <p>{e(lead)}</p>
      <p>{e(" ".join(rest))}</p>
    </div>
  </section>
{"".join(blocks)}

  <section class="block two">
    <div>
      <h2>How turnout is counted here</h2>
      <p>We divide the number of voters who signed the electoral lists by the number of people on
      the lists, including those added on election day. Bulgarians abroad who vote at polling
      stations outside the country are included in both. Because the lists also contain many
      people who live abroad permanently, turnout among those actually living in Bulgaria is higher.</p>
    </div>
    <div>
      <h2>What is included</h2>
      <p>The page covers votes for the National Assembly, the President and the European
      Parliament since 2021, read from the national results the Central Election Commission
      publishes after the count is complete. Local elections and referendums are not included.
      A new election appears here once its final results are online.</p>
    </div>
  </section>

  <section class="block">
    <h2>Every national vote since 2021</h2>
    <div class="table-wrap">
    <table class="text-2 text-6">
      <thead><tr><th scope="col">Date</th><th scope="col">Election</th><th scope="col">Turnout</th><th scope="col">Voters on the lists</th><th scope="col">Voted</th><th scope="col">First place</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    <p class="download"><a href="/data/election-turnout.csv" download>Download turnout as CSV</a> &middot; <a href="/data/election-results.csv" download>Download results by party and candidate as CSV</a> (original Bulgarian names)</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Central Election Commission of Bulgaria (Централна избирателна комисия, CIK)</dd>
      <dt>Data</dt><dd>National results pages at <a href="https://results.cik.bg/">results.cik.bg</a>: votes, shares and seats for each party or candidate pair, and the national protocol (voters on the lists, voters added on election day, voters who signed). Where the Constitutional Court changed a result, the corrected CIK page is used.</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}</dd>
    </dl>
    <p>Text is generated from the data by code. Votes, shares and seats are as published by CIK;
    turnout is our calculation from CIK's protocol figures.</p>
  </section>
{tp.reuse("cik")}
</article>
"""
    summary = {"value": last["turnout"], "period": last["date"], "status": "", "lead": lead,
               "label": label(last), "paras": [lead, " ".join(rest)],
               "source": {"label": "Central Election Commission (CIK), results.cik.bg", "url": last["url"],
                          "retrieved": meta["retrieved"]}}
    return page(f"Elections in Bulgaria: turnout {last['turnout']:.1f}% on {day(last['date'])}", lead, PATH, body), summary
