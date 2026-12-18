"""Analysis article: Bulgaria's current account deficit in the 12 months to October 2026.

Every figure comes from data/analysis/current-account-2026/ (BNB balance of payments, FDI and
trade-partner tables as published on December 18, 2026, and Eurostat bop_gdp6_q), frozen by
fetch_current_account_article.py. The article is dated, so its text does not change when BNB
revises the months or adds new ones. The news report cited is linked in the constants below.
"""
from __future__ import annotations

import csv
import html
import json
import re
from collections import defaultdict
from datetime import date

from common import ROOT, month_name, month_short
from chart import line_chart
import embed
import seo
import viz
from analysis_photo import photo_html, photo_entry
from eurostat import COUNTRY, EU_MEMBERS
from page_trade import bn, mn_cell, name, rolling, total, twelve, window, year_earlier, ytd

SLUG = "current-account-deficit-2026"
TREND_SLUG = "analysis-current-account-12m-2026"
LONG_SLUG = "analysis-current-account-share-gdp"
EU_SLUG = "analysis-current-account-eu-2025"
PATH = f"/analysis/{SLUG}/"
PUBLISHED = "2026-12-18"
DIR = ROOT / "data" / "analysis" / "current-account-2026"
EUROSTAT_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/bop_gdp6_q/default/table?lang=en"

# News report cited in the text (Novinite once).
NOVINITE_Q1 = "https://www.novinite.com/view_news.php?id=239423"

# Pesho picks one of three; the code checks the chosen one against the data.
TITLES = [
    "Bulgaria's current account deficit: €9.2 billion in a year, up from €5.3 billion",
    "Imports outpace exports: Bulgaria's gap with the rest of the world reaches €9.2 billion",
    "Bulgaria pays the world €9.2 billion more than it earns, and foreign profits are a big part of it",
]
TITLE = TITLES[0]
DEK = "Central bank figures out on December 18 show a gap wider than at any point before this year in data going back to 2010."
TOPIC = "Economy"


def available() -> bool:
    return (DIR / "meta.json").exists()


def _date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _read(file: str) -> list[dict]:
    with (DIR / file).open(newline="") as f:
        rows = list(csv.DictReader(f))
    return [{k: (v if k in ("period", "code", "geo", "status") else float(v) if v else 0.0)
             for k, v in r.items()} for r in rows]


def _pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", "−")


def _growth(new: float, old: float) -> str:
    return f"{100 * (new - old) / old:.0f}%"


def _bn1(v: float) -> str:
    return f"€{v / 1000:,.1f} billion"


def _and(items) -> str:
    items = list(items)
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else items[0]


def _us(day_month_year: str) -> str:  # '19 January 2027' -> 'January 19, 2027'
    d, m, y = day_month_year.split()
    return f"{m} {int(d)}, {y}"


def build(page) -> tuple[str, dict]:
    meta = json.loads((DIR / "meta.json").read_text())
    P = meta["period"]
    e = html.escape
    bop = [r for r in _read("balance_of_payments.csv") if r["period"] <= P]
    fdi = [r for r in _read("fdi_monthly.csv") if r["period"] <= P]
    trade = _read("trade_partners.csv")
    shares = _read("ca_share_of_gdp.csv")
    prev = year_earlier(P)
    month = month_name(P)

    ca, ca0 = twelve(bop, P, "current_account"), twelve(bop, prev, "current_account")
    if ca >= 0 or ca0 >= 0:
        raise ValueError("analysis_current_account: the text assumes deficits in both periods.")
    want = {0: [bn(ca), bn(ca0)], 1: [bn(ca)], 2: [bn(ca)]}[TITLES.index(TITLE)]
    if any(w not in TITLE for w in want):
        raise ValueError(f"analysis_current_account: headline does not match the data ({want})")

    # Every 12-month total in the monthly series (from 2010), and the run of record-wide months.
    roll = rolling(bop, "current_account")  # EUR billion
    first_roll = roll[0]["period"]
    worst = min(roll, key=lambda p: p["value"])
    before = [p for p in roll if p["period"] < "2026-01"]
    worst_before = min(before, key=lambda p: p["value"])
    beyond = [p["period"] for p in roll if p["value"] < worst_before["value"]]
    if not beyond or P not in beyond:
        raise ValueError("analysis_current_account: the 'wider than any year before 2026' claim no longer holds.")
    since = beyond[0]
    if any(p["period"] >= since and p["period"] not in beyond for p in roll):
        raise ValueError("analysis_current_account: the run of record months is broken.")

    y_now, y_old = ytd(bop, P, "current_account"), ytd(bop, prev, "current_account")
    p2 = year_earlier(prev)
    y_old2 = ytd(bop, p2, "current_account")
    first_month = month_name(f"{P[:4]}-01").split()[0]
    last_month = month.split()[0]

    hook = (f"The Bulgarian National Bank (BNB) published its balance of payments for {month} on "
            f"{_date(PUBLISHED)}. Over the 12 months to {month}, Bulgaria paid {bn(ca)} more to the "
            f"rest of the world than it received from it. A year earlier the gap was {bn(ca0)}.")
    what = ("This balance is called the current account. It adds up what the country sells abroad "
            "(goods and services such as tourism or IT work), the income its people and companies earn "
            "from other countries, and the money sent home by Bulgarians working abroad. From that it "
            "takes away what Bulgaria buys from abroad, the profits and interest that go to foreign "
            "owners and lenders, and other payments out. A deficit means the country spends more "
            "abroad than it earns there, and the difference has to be covered by foreign investment, "
            "borrowing or savings.")
    ytd_p = (f"From {first_month} to {last_month} {P[:4]} alone, the deficit was {bn(y_now)}, against "
             f"{bn(y_old)} in the same months of {prev[:4]}"
             + (f" and a surplus of {bn(y_old2)} in the same months of {p2[:4]}." if y_old2 > 0 else
                f" and {bn(y_old2)} in the same months of {p2[:4]}."))
    record_p = (f"Every 12-month total since {month_name(since)} has been wider than any earlier one in "
                f"the BNB's monthly figures, which give 12-month totals back to {month_name(first_roll)}. "
                f"The widest so far was {bn(worst['value'] * 1000)}, in the 12 months to "
                f"{month_name(worst['period'])}. Before {P[:4]}, the widest was {bn(worst_before['value'] * 1000)}, "
                f"in the 12 months to {month_name(worst_before['period'])}.")

    # Long view: annual balance as a share of GDP (Eurostat).
    Y = meta["year"]
    bg_sh = {r["period"]: r["value"] for r in shares if r["geo"] == "BG"}
    sh_now, sh_prev = bg_sh[Y], bg_sh[str(int(Y) - 1)]
    last_worse = max((y for y, v in bg_sh.items() if y < Y and v <= sh_now), default=None)
    peak_y = min(bg_sh, key=bg_sh.get)
    long_p = (f"Eurostat measures the balance against the size of the economy. In {Y}, Bulgaria's "
              f"current account deficit equaled {_pct(-sh_now)} of its gross domestic product (GDP), "
              f"up from {_pct(-sh_prev)} in {int(Y) - 1}."
              + (f" That was the widest since {last_worse}, when it was {_pct(-bg_sh[last_worse])}." if last_worse else "")
              + f" It is still far below the deficits of the years before the 2008 financial crisis, "
              f"when foreign capital poured into the country. The record was {_pct(-bg_sh[peak_y])} of GDP in {peak_y}.")
    eu_y = {r["geo"]: r["value"] for r in shares if r["period"] == Y and r["geo"] in EU_MEMBERS}
    eu_sorted = sorted(eu_y.items(), key=lambda gv: gv[1])
    bg_pos = [g for g, _v in eu_sorted].index("BG") + 1
    wider = [g for g, v in eu_sorted if v < eu_y["BG"]]
    n_def = sum(1 for v in eu_y.values() if v < 0)
    ordinal = {1: "largest", 2: "second largest", 3: "third largest", 4: "fourth largest", 5: "fifth largest"}
    eu_p = (f"Among the {len(eu_y)} EU countries, {n_def} ran a current account deficit in {Y}. Bulgaria's "
            f"was the {ordinal.get(bg_pos, f'number {bg_pos}')} as a share of GDP"
            + (f", after {' and '.join(COUNTRY[g] for g in wider)}." if wider else ".")
            + f' In the first quarter of {P[:4]}, measured in euros, it was the fourth largest in the EU, '
            f'<a href="{NOVINITE_Q1}">Novinite reported</a>.')

    # Goods: imports rising faster than exports.
    gx, gx0 = twelve(bop, P, "goods_exports"), twelve(bop, prev, "goods_exports")
    gm, gm0 = twelve(bop, P, "goods_imports"), twelve(bop, prev, "goods_imports")
    goods_p = (f"Most of the change comes from trade in goods. In the 12 months to {month}, Bulgaria "
               f"exported {bn(gx)} worth of goods, {_growth(gx, gx0)} more than a year earlier, and "
               f"imported {bn(gm)}, {_growth(gm, gm0)} more. The gap between the two grew from "
               f"{bn(gx0 - gm0)} to {bn(gx - gm)}.")

    # Trade partners: same months of the year, up to the last month BNB has by country.
    t_end = max(r["period"] for r in trade if r["code"] == "W1")
    t_old = year_earlier(t_end)

    def ytd_partner(code, end, key):
        return sum(r[key] for r in trade if r["code"] == code and r["period"][:4] == end[:4] and r["period"] <= end)

    def chg(code, key):
        return ytd_partner(code, t_end, key), ytd_partner(code, t_old, key)

    m_w, m_w0 = chg("W1", "imports")
    countries = sorted({r["code"] for r in trade if len(r["code"]) == 2 and r["code"] not in ("A1", "S1", "OC", "BC", "B6", "W1")})
    deltas = sorted(((c, *chg(c, "imports")) for c in countries), key=lambda t: -(t[1] - t[2]))
    top_up = deltas[:3]
    cn_now, cn_old = chg("CN", "imports")
    eu_now, eu_old = chg("B6", "imports")
    ex_up = sorted(((c, *chg(c, "exports")) for c in countries), key=lambda t: -(t[1] - t[2]))[:2]
    t_first = month_name(f"{t_end[:4]}-01").split()[0]
    t_last = month_name(t_end).split()[0]
    partners_p = (f"BNB's tables by country run to {month_name(t_end)}. From {t_first} to {t_last}, "
                  f"imports of goods rose {_growth(m_w, m_w0)} on the same months of {t_old[:4]}. The "
                  f"biggest increases came from "
                  + _and(f"{name(c)} ({_bn1(n - o).replace('billion', 'billion more')})" if n - o >= 1000
                              else f"{name(c)} (€{n - o:,.0f} million more)" for c, n, o in top_up)
                  + f". Imports from China grew {_growth(cn_now, cn_old)}, to {_bn1(cn_now)}, while "
                  f"imports from the rest of the EU grew {_growth(eu_now, eu_old)}.")
    x_w, x_w0 = chg("W1", "exports")
    (c1_, n1, o1), (c2_, n2, o2) = ex_up
    exports_p = (f"Exports of goods grew {_growth(x_w, x_w0)} over the same months. Sales to "
                 f"{name(c1_)} rose by €{n1 - o1:,.0f} million and sales to {name(c2_)} by "
                 f"€{n2 - o2:,.0f} million, the largest increases among Bulgaria's trading partners.")

    # Income: profits going out, and coming back as investment.
    pi, pi0 = twelve(bop, P, "primary_income"), twelve(bop, prev, "primary_income")
    f12 = {k: total(window(fdi, P), k) for k in ("total", "equity", "reinvested", "debt")}
    f12_0 = {k: total(window(fdi, prev), k) for k in ("total", "reinvested")}
    income_p = (f"The second big change is in what the BNB calls primary income: wages, profits and "
                f"interest that flow between Bulgaria and other countries. More of it left than came in, "
                f"and the net outflow grew from {bn(pi0)} to {bn(pi)} over the year. A large part of it is the "
                f"profit of foreign-owned companies operating in Bulgaria.")
    fdi_p = (f"Much of that profit stays in the country. Foreign direct investment in Bulgaria came to "
             f"{bn(f12['total'])} in the 12 months to {month}, against {bn(f12_0['total'])} a year earlier. "
             f"Of this, {bn(f12['reinvested'])} was profit that foreign-owned companies kept and put back "
             f"into their Bulgarian business, while new equity from foreign owners added "
             f"€{f12['equity']:,.0f} million.")
    fdi2_p = ("Under the international rules for these statistics, reinvested profit counts twice: "
              "once as income paid to the foreign owner, which widens the current account deficit, and "
              "once as new investment coming in, which helps cover it. The money itself never leaves "
              "Bulgaria.")

    # Services, tourism, transfers and EU money.
    sv = twelve(bop, P, "services_exports") - twelve(bop, P, "services_imports")
    sv0 = twelve(bop, prev, "services_exports") - twelve(bop, prev, "services_imports")
    tr, tr0 = twelve(bop, P, "travel_exports"), twelve(bop, prev, "travel_exports")
    si, si0 = twelve(bop, P, "secondary_income"), twelve(bop, prev, "secondary_income")
    ka, ka0 = twelve(bop, P, "capital_account"), twelve(bop, prev, "capital_account")
    serv_p = (f"Services kept earning more than they cost, by {bn(sv)} over the 12 months, a little less "
              f"than the {bn(sv0)} of a year earlier. Foreign visitors spent {bn(tr)} in Bulgaria, against "
              f"{bn(tr0)} the year before. Transfers such as money sent home by Bulgarians abroad brought "
              f"in a net {bn(si)}, up from {bn(si0)}.")
    ka_p = (f"Outside the current account, the capital account, which records transfers for investment "
            f"such as EU funds for infrastructure, brought in {bn(ka)}, up from {bn(ka0)}. Taken together, "
            f"the two accounts were {bn(ca + ka)} in deficit, against {bn(ca0 + ka0)} a year earlier.")

    b = meta["bnb"]["bop"]
    rev_p = (f"The BNB's balance of payments figures are preliminary and are revised every month. "
             f"With this release it revised the figures for {b['revised']}. The next release is due on "
             f"{_us(b['next_release'])}.")

    # Chart 1: 12-month current account since 2010.
    opts = dict(tick_fmt=lambda t: f"€{t:g}bn".replace("€-", "−€"), value_fmt=lambda v: f"€{v:,.1f} bn".replace("€-", "−€"),
                floor_zero=False)
    t1 = f"Bulgaria's current account balance, 12-month totals, {month_short(first_roll)} to {month_short(P)}"
    s1 = [{"name": "Current account", "key": "bg", "points": roll}]
    c1 = (line_chart(s1, t1, 720, 340, "wide", x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 2 == 0 else None, **opts)
          + line_chart(s1, t1, 360, 280, "narrow", x_label=lambda p: p[:4] if p.endswith("-01") and int(p[:4]) % 4 == 0 else None, **opts))
    l1 = '<span class="hint">EUR billion, sum of the last 12 months. Below zero = deficit.</span>'

    # Chart 2: annual balance as a share of GDP since 2000.
    t2 = f"Bulgaria's current account balance as a share of GDP, {min(bg_sh)} to {Y}"
    pts2 = [{"period": y, "value": v, "status": ""} for y, v in sorted(bg_sh.items())]
    o2 = dict(tick_fmt=lambda t: f"{t:g}%".replace("-", "−"), value_fmt=_pct, floor_zero=False, hover_label=lambda p: p)
    c2 = (line_chart([{"name": "Bulgaria", "key": "bg", "points": pts2}], t2, 720, 320, "wide",
                     x_label=lambda p: p if int(p) % 5 == 0 else None, **o2)
          + line_chart([{"name": "Bulgaria", "key": "bg", "points": pts2}], t2, 360, 260, "narrow",
                       x_label=lambda p: p if int(p) % 10 == 0 else None, **o2))
    l2 = '<span class="hint">% of GDP, yearly. Below zero = deficit.</span>'

    # Chart 3: EU countries, the year's balance as a share of GDP.
    t3 = f"Current account balance as a share of GDP, EU countries, {Y}"
    c3 = viz.diverging([(COUNTRY[g], v) for g, v in eu_sorted], fmt=lambda v: _pct(v))
    l3 = '<span class="hint">% of GDP. Left of the line = deficit, right = surplus.</span>'

    # Table: the parts of the current account, 12 months now and a year earlier.
    parts = [("Goods", lambda w: total(w, "goods_exports") - total(w, "goods_imports")),
             ("Services", lambda w: total(w, "services_exports") - total(w, "services_imports")),
             ("of which travel (tourism)", lambda w: total(w, "travel_exports") - total(w, "travel_imports")),
             ("Primary income (wages, profits, interest)", lambda w: total(w, "primary_income")),
             ("Secondary income (transfers, remittances)", lambda w: total(w, "secondary_income")),
             ("Current account", lambda w: total(w, "current_account")),
             ("Capital account", lambda w: total(w, "capital_account"))]
    w_now, w_old = window(bop, P), window(bop, prev)
    rows = "\n".join(
        f'<tr{" class=\"total\"" if lab == "Current account" else ""}><th scope="row">{e(lab)}</th>'
        f'<td>{mn_cell(fn(w_old))}</td><td>{mn_cell(fn(w_now))}</td><td>{mn_cell(fn(w_now) - fn(w_old))}</td></tr>'
        for lab, fn in parts)

    bnb_src = f"Bulgarian National Bank, balance of payments, preliminary data as of {_us(b['as_of'])}"
    es_meta = meta["eurostat"]
    es_src = f"Eurostat, dataset bop_gdp6_q, retrieved {_date(meta['retrieved'])}"

    body = f"""
<article class="indicator analysis-article">
  <p class="kicker crumb">{_icon()}<a href="/analysis/">Articles</a><span class="sep" aria-hidden="true">/</span><span>{e(TOPIC)}</span></p>
  <h1>{e(TITLE)}</h1>
  <p class="dek">{e(DEK)}</p>
  <p class="byline"><span>Published {_date(PUBLISHED)}</span><span>About READ_MINUTES minutes to read</span></p>
  {photo_html(DIR, PATH)}

  <section class="hero">
    <div class="figure">
      <span class="num">{bn(ca).replace('€', '−€')}</span>
      <span class="num-label">Current account balance, 12 months to {e(month)}. A year earlier: {bn(ca0).replace('€', '−€')}</span>
    </div>
    <div class="explain">
      <p>{e(hook)}</p>
      <p>{e(what)}</p>
    </div>
  </section>

  <section class="block">
    <h2>Wider than at any point before this year</h2>
    <div class="prose">
      <p>{e(ytd_p)}</p>
      <p>{e(record_p)}</p>
    </div>
    {embed.block(TREND_SLUG, PATH, t1, l1, c1, bnb_src, b['page'])}
  </section>

  <section class="block">
    <h2>Measured against the economy</h2>
    <div class="prose">
      <p>{e(long_p)}</p>
    </div>
    {embed.block(LONG_SLUG, PATH, t2, l2, c2, es_src, EUROSTAT_BROWSER)}
    <div class="prose"><p>{eu_p}</p></div>
    {embed.block(EU_SLUG, PATH, t3, l3, c3, es_src, EUROSTAT_BROWSER)}
  </section>

  <section class="block">
    <div class="prose">
      <h2>Imports are growing faster than exports</h2>
      <p>{e(goods_p)}</p>
      <p>{e(partners_p)}</p>
      <p>{e(exports_p)}</p>
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Profits of foreign-owned companies</h2>
      <p>{e(income_p)}</p>
      <p>{e(fdi_p)}</p>
      <p>{e(fdi2_p)}</p>
    </div>
  </section>

  <section class="block">
    <div class="prose">
      <h2>Tourism, transfers and EU funds</h2>
      <p>{e(serv_p)}</p>
      <p>{e(ka_p)}</p>
    </div>
  </section>

  <section class="block">
    <h2>The parts of the balance, 12 months to {e(month)}</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Part</th><th scope="col">12 months to {e(month_short(prev))}</th><th scope="col">12 months to {e(month_short(P))}</th><th scope="col">Change</th></tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>
    </div>
    <p class="note">EUR million. A minus sign means more money went out than came in.</p>
    <p class="note">{e(rev_p)}</p>
    <p class="note">For the latest figures, see our <a href="/trade-and-investment/">trade and investment page</a>, which updates when the BNB publishes.</p>
  </section>

  <section class="block source">
    <h2>Sources</h2>
    <dl>
      <dt>Official data</dt><dd>Bulgarian National Bank (BNB), <a href="{e(b['page'])}">{e(b['title'])}</a>,
      <a href="{e(meta['bnb']['fdi']['page'])}">{e(meta['bnb']['fdi']['title'])}</a> and
      <a href="{e(meta['bnb']['trade']['page'])}">{e(meta['bnb']['trade']['title'])}</a>, preliminary data as of {_us(b['as_of'])}.
      Eurostat, <a href="{EUROSTAT_BROWSER}">{e(es_meta['dataset_label'])}</a> (bop_gdp6_q), current account balance as a share of GDP.</dd>
      <dt>Retrieved</dt><dd>BNB: {_date(meta['bnb_retrieved'])}. Eurostat: {_date(meta['retrieved'])}, <a href="{e(es_meta['query_url'])}">API query</a></dd>
      <dt>News report</dt><dd>EU current account balances in the first quarter of 2026: Novinite, July 6, 2026.</dd>
    </dl>
    <p>Twelve-month totals, changes and growth rates are our calculations from the BNB's monthly figures.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and charts in this article are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. Eurostat data is &copy; European Union.</p>
  </section>
</article>
"""
    words = len(re.sub(r"<svg.*?</svg>|<table.*?</table>|<ul class=\"diverging\">.*?</ul>|<[^>]+>", " ", body, flags=re.S).split())
    body = body.replace("READ_MINUTES", str(max(1, round(words / 220))))
    entry = {"path": PATH, "title": TITLE, "dek": DEK, "topic": TOPIC, "published": PUBLISHED,
             "sources": "BNB, Eurostat and Novinite", "photo": photo_entry(DIR, PATH)}
    seo.ARTICLES[PATH] = {"title": TITLE, "published": PUBLISHED, "chart": TREND_SLUG, "chart_title": t1}
    return page(f"{TITLE} | Bulgaria in Numbers", DEK, PATH, body), entry


def _icon() -> str:
    import nav
    return nav.icon("newspaper", "ico", 18)
