"""The homepage: the newest article beside four key figures, then the latest figure from every page
in one card per topic, then the question of the month beside the questions readers ask.

Which question appears is set in homepage.txt at the top of the repository, so the choice can
be changed on GitHub without touching code. Every answer and figure comes
from the summaries the indicator pages return; nothing here contains a number.
"""
from __future__ import annotations

import html
from datetime import date

from common import ROOT, month_name
import nav

CONFIG = ROOT / "homepage.txt"

# id -> question, the summary it is answered from, how many of that page's paragraphs to use,
# the page it links to and the link text.
QUESTIONS = {
    "prices": {"q": "How fast are prices rising in Bulgaria?", "from": "inflation", "paras": 3,
               "href": "/inflation/", "more": "See the inflation figures and how they compare with the euro area"},
    "wages": {"q": "Are wages in Bulgaria keeping up with prices?", "from": "average-wage", "paras": 2,
              "href": "/wages/", "more": "See how the average wage has changed over time"},
    "minimum-wage": {"q": "What is the minimum wage in Bulgaria?", "from": "minimum-wage", "paras": 2,
                     "href": "/wages/#minimum", "more": "See the minimum wage history and how it compares across the EU"},
    "jobs": {"q": "How many people in Bulgaria are out of work?", "from": "unemployment", "paras": 2,
             "href": "/unemployment/", "more": "See the unemployment figures, including for young people"},
    "population": {"q": "Is Bulgaria's population shrinking?", "from": "population", "paras": 2,
                   "href": "/population/", "more": "See how the population has changed since 1960"},
    "gdp": {"q": "How rich is Bulgaria compared with the rest of the EU?", "from": "gdp", "paras": 2,
            "href": "/gdp-per-person/", "more": "See GDP per person across the EU"},
    "fuel": {"q": "How much does fuel cost in Bulgaria?", "from": "petrol", "paras": 2,
             "href": "/fuel-prices/", "more": "See weekly fuel prices and how they compare with the EU"},
    "basket": {"q": "What does a basket of staple foods cost in Bulgaria?", "from": "basket", "paras": 2,
               "href": "/shopping-basket/", "more": "See the price of each item in the basket",
               # The page's text points at its own table; there is no table on the homepage.
               "replace": (" everyday foods below,", " everyday foods in our basket,")},
    "euro": {"q": "How have prices changed since Bulgaria adopted the euro?", "from": "euro", "paras": 3,
             "href": "/prices-since-euro/", "more": "See which prices rose most and how Croatia compares"},
}

# The list at the bottom of the homepage, in this order. Uses the question wording above.
READER_QUESTIONS = ["prices", "euro", "wages", "minimum-wage", "jobs", "population", "gdp", "fuel", "basket"]

NUMBERS = ["inflation", "average-wage", "minimum-wage", "unemployment", "population", "gdp", "petrol", "basket", "euro"]

# The four key figures beside the newest article: number ids from TILES.
KEY_FIGURES = ["inflation", "average-wage", "unemployment", "gdp"]

# Homepage figures under each topic (topic ids from nav.TOPICS): number id, name, icon.
TILES = {
    "prices": [("inflation", "Inflation", "trending-up"), ("euro", "Prices since the euro", "euro"),
               ("producer", "Producer prices", "package"), ("petrol", "Fuel prices", "fuel"), ("basket", "Shopping basket", "basket"),
               ("houseprices", "House prices", "home"), ("electricity", "Electricity prices", "plug"),
               ("householdenergy", "Household energy prices", "flame"),
               ("gas", "Natural gas prices", "heater")],
    "work": [("average-wage", "Average wage", "wallet"), ("minimum-wage", "Minimum wage", "hand-coins"),
             ("laborcosts", "Labor costs", "clock"), ("unemployment", "Unemployment", "job-search"),
             ("vacancies", "Job vacancies", "clipboard-list")],
    "economy": [("gdp", "GDP per person", "factory"), ("growth", "Economic growth", "chart-line"),
                ("forecasts", "Economic forecasts", "telescope"),
                ("trade", "Trade and investment", "ship")],
    "business": [("industry", "Industrial production", "cog"), ("climate", "Business climate", "thermometer"), ("construction", "Construction", "hammer"),
                 ("farm", "Farm productivity", "wheat"),
                 ("tourism", "Tourism", "luggage"), ("ai", "Innovation and AI", "lightbulb")],
    "money": [("publicfinance", "Government debt", "scale"), ("taxes", "Taxes", "receipt"), ("eumoney", "EU money", "arrows"),
              ("pensions", "Average pension", "piggy-bank"),
              ("loans", "Home loan rate", "percent"), ("extdebt", "External debt", "globe")],
    "people": [("population", "Population", "population"), ("births", "Births and families", "baby"), ("migration", "Migration", "plane"),
               ("poverty", "Poverty and inequality", "hand-heart"), ("housing", "Housing conditions", "building"),
               ("provinces", "Provinces compared", "map-pin")],
    "society": [("health", "Health", "heart-pulse"), ("education", "Education", "graduation-cap"),
                ("online", "Life online", "wifi"),
                ("elections", "Elections", "vote"), ("quality", "Quality of life", "smile"),
                ("emissions", "Climate and emissions", "cloud-sun"), ("waste", "Waste and recycling", "recycle")],
    "safety": [("road", "Road safety", "car"), ("crime", "Crime", "siren"),
               ("rail", "Rail safety", "train-front")],
}


class ConfigError(ValueError):
    pass


def read_config(text: str | None = None) -> dict:
    """Parse homepage.txt. Raises ConfigError with a plain message on any unknown value."""
    if text is None:
        text = CONFIG.read_text(encoding="utf-8")
    cfg = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if not sep or key not in ("question", "question_text", "numbers"):
            raise ConfigError(f"homepage.txt line {n}: expected 'question:' or 'question_text:', "
                              f"found {line!r}")
        cfg[key] = value.strip()
    q = cfg.get("question", "").lower()
    if q not in QUESTIONS:
        raise ConfigError(f"homepage.txt: question {q!r} is not one of: {', '.join(QUESTIONS)}")
    text_q = cfg.get("question_text", "")
    if text_q and not text_q.endswith("?"):
        raise ConfigError(f"homepage.txt: question_text should end with a question mark: {text_q!r}")
    # A "numbers:" line from the old layout (three numbers to know) is accepted and ignored:
    # the homepage now shows every figure.
    return {"question": q, "question_text": text_q}


def source_line(src: dict | list | None, fmt_date) -> str:
    """'Source: <link>, retrieved <date>.' One dict or a list of them (then 'Sources:')."""
    srcs = [src] if isinstance(src, dict) else list(src or [])
    if not srcs:
        return ""
    e = html.escape
    items = []
    for x in srcs:
        s = f'<a href="{e(x["url"])}">{e(x["label"])}</a>'
        if x.get("retrieved"):
            s += f", retrieved {fmt_date(x['retrieved'])}"
        items.append(s)
    return ("Sources: " if len(items) > 1 else "Source: ") + "; ".join(items) + "."


def short_sources(src: dict | list | None) -> str:
    """Linked institution names for one figure ('Eurostat'), each once. The full dataset name and
    retrieval date are on the figure's page and in All numbers."""
    seen = {}
    for x in ([src] if isinstance(src, dict) else list(src or [])):
        name = x["label"].split(",")[0].split(" Decree No.")[0]
        seen.setdefault(name, x["url"])
    return ", ".join(f'<a href="{html.escape(u)}">{html.escape(n)}</a>' for n, u in seen.items())


def card_rows(cards: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Give every topic card a width so that each row of the six-column grid is full, whatever the
    number of topics and figures. cards: (number of figures, id) in menu order; returns (width, id)
    in display order. Topics with five or more figures take a whole row, those with four go two to
    a row and shorter ones three to a row; what is left over shares its row evenly."""
    out = [(6, i) for n, i in cards if n >= 5]
    for group, per_row in (([i for n, i in cards if n == 4], 2), ([i for n, i in cards if n < 4], 3)):
        for k in range(0, len(group), per_row):
            row = group[k:k + per_row]
            out += [(6 // len(row), i) for i in row]
    return out


def tile_parts(key: str, s: dict) -> tuple[str, str, str] | None:
    """(figure, label, link) for one homepage tile, from that page's summary."""
    import text_templates as tt
    if key == "inflation":
        return (tt.fmt_pct(s["value"]),
                f"Annual inflation, {month_name(s['period'])}{' (flash estimate)' if s.get('flash') else ''}",
                "/inflation/")
    if key == "average-wage":
        from text_wages import eur, quarter_months
        return eur(s["value"]), f"Average monthly wage before tax, {quarter_months(s['period'])}", "/wages/"
    if key == "minimum-wage":
        from text_minwage import eur, long_date
        return (eur(s["value"]), f"Minimum monthly wage before tax, since {long_date(s['effective_from'])}",
                "/wages/#minimum")
    if key == "unemployment":
        return tt.fmt_pct(s["value"]), f"Unemployment rate, {month_name(s['period'])}", "/unemployment/"
    if key == "population":
        from text_population import millions
        return millions(s["value"]).replace(" million", "M"), f"People living in Bulgaria on January 1, {s['period']}", "/population/"
    if key == "gdp":
        from text_gdp import idx
        return (idx(s["value"]),
                f"GDP per person as a share of the EU average, adjusted for prices, {s['period']}",
                "/gdp-per-person/")
    if key == "industry":
        from text_euro import signed
        return (signed(s["value"]),
                f"Change in industrial output on the previous month, {month_name(s['period'])}",
                "/industrial-production/")
    if key == "ai":
        return (f"{s['value']:.1f}%", f"Companies with 10 or more employees using AI, {s['period']}",
                "/innovation-and-ai/")
    if key == "publicfinance":
        from page_public_finances import pct, q_short
        return (pct(s["value"]), f"Government debt as a share of GDP, {q_short(s['period'])}",
                "/government-debt-and-budget/")
    if key == "pensions":
        return (f"€{s['value']:,.0f}", f"Average monthly pension, {month_name(s['period'])}", "/pensions/")
    if key == "loans":
        return (f"{s['value']:.2f}%", f"Interest rate on new home loans, {month_name(s['period'])}",
                "/interest-rates-and-loans/")
    if key == "extdebt":
        return (f"€{s['value'] / 1000:,.1f}bn", f"Gross external debt, end of {month_name(s['period'])}",
                "/external-debt-and-reserves/")
    if key == "householdenergy":
        return (f"{s['value']:.1f}c", "Household electricity per kWh by day, VAT included, western Bulgaria",
                "/household-energy-prices/")
    if key == "gas":
        from page_gas import months, short
        return short(s["value"]), f"Natural gas for homes per kWh, taxes included, {months(s['period'])}", "/natural-gas-prices/"
    if key == "housing":
        return f"{s['value']:.1f}%", f"People living in an overcrowded home, {s['period']}", "/housing-conditions/"
    if key == "electricity":
        return (f"€{s['value']:,.0f}", f"Wholesale electricity price per megawatt-hour, {month_name(s['period'])}",
                "/electricity-prices/")
    if key == "provinces":
        return (f"{s['value']:.1f}×", f"GDP per person in {s['rich']} compared with {s['poor']}, {s['period']}",
                "/provinces/")
    if key == "vacancies":
        from page_vacancies import q_long
        return f"{s['value']:.1f}%", f"Job vacancy rate, {q_long(s['period'])}", "/job-vacancies/"
    if key == "migration":
        from page_migration import signed
        return (signed(s["value"]), f"Net migration: people who moved to Bulgaria minus people who left, {s['period']}",
                "/migration/")
    if key == "road":
        return (f"{s['value']:,.0f}", f"People killed in road accidents, {s['period']}", "/road-safety/")
    if key == "crime":
        return (f"{s['value']:,.0f}", f"Crimes against people and property registered by the police, {s['period']}",
                "/crime/")
    if key == "rail":
        return (f"{s['value']:.2f}", f"Significant rail accidents per million train-kilometers, {s['period']}",
                "/rail-safety/")
    if key == "trade":
        from page_trade import bn_signed
        return (bn_signed(s["value"]), f"Current account balance, 12 months to {month_name(s['period'])}",
                "/trade-and-investment/")
    if key == "houseprices":
        from page_house_prices import q_short, signed
        return (signed(s["value"]), f"Change in house prices from a year earlier, {q_short(s['period'])}"
                + (" (provisional)" if "p" in s.get("status", "") else ""), "/house-prices/")
    if key in ("growth", "laborcosts", "construction"):
        from page_house_prices import q_short, signed
        what, path = {"growth": ("Change in GDP", "/economic-growth/"),
                      "laborcosts": ("Change in hourly labor costs", "/labor-costs/"),
                      "construction": ("Change in construction output", "/construction/")}[key]
        when = month_name(s["period"]) if key == "construction" else q_short(s["period"])
        return (signed(s["value"]), f"{what} from a year earlier, {when}"
                + (" (provisional)" if "p" in s.get("status", "") else ""), path)
    if key == "poverty":
        return (f"{s['value']:.1f}%", f"Share of people at risk of poverty, {s['period']} survey",
                "/poverty-and-inequality/")
    if key == "forecasts":
        from page_forecasts import signed
        return (signed(s["value"]), f"European Commission forecast for economic growth in {s['period']}",
                "/economic-forecasts/")
    if key == "farm":
        from text_euro import signed
        return (signed(s["value"]), f"Change in real farm income per full-time worker, {s['period']}"
                + (" (first estimate)" if "e" in s.get("status", "") else ""), "/farm-productivity/")
    if key == "health":
        return (f"{s['value']:.1f}", f"Life expectancy at birth in years, {s['period']}"
                + (" (estimate)" if "e" in s.get("status", "") else ""), "/health/")
    if key == "education":
        return (f"{s['value']:.1f}%", f"Young people aged 18 to 24 who left school early, {s['period']}", "/education/")
    if key == "taxes":
        return f"{s['value']:.1f}%", f"Taxes and social contributions as a share of GDP, {s['period']}", "/taxes/"
    if key == "eumoney":
        return f"€{s['value'] / 1000:.1f}bn", f"Received from the EU, {s['since']} to {s['period']}", "/eu-money/"
    if key == "climate":
        from page_climate import num
        return f"{num(s['value'])}%", f"Business climate indicator, {month_name(s['period'])}", "/business-climate/"
    if key == "producer":
        from page_producer_prices import signed
        return signed(s["value"]), f"Change in producer prices in a year, {month_name(s['period'])}", "/producer-prices/"
    if key == "births":
        return f"{s['value']:.2f}", f"Children per woman, {s['period']}", "/births-and-families/"
    if key == "online":
        return f"{s['value']:.1f}%", f"People aged 16 to 74 who use the internet, {s['period']}", "/life-online/"
    if key == "quality":
        return f"{s['value']:.1f}", f"Satisfaction with life, from 0 to 10, {s['period']}", "/quality-of-life/"
    if key == "emissions":
        return f"{s['value']:.1f}", f"Million metric tons of greenhouse gases, {s['period']}", "/climate-and-emissions/"
    if key == "waste":
        return f"{s['value']:.1f}%", f"Municipal waste recycled or composted, {s['period']}", "/waste-and-recycling/"
    if key == "elections":
        return f"{s['value']:.1f}%", f"Turnout, {s['label']}", "/elections/"
    if key == "tourism":
        return (f"{s['value'] / 1e6:.1f}", f"Million nights spent at tourist accommodation, {month_name(s['period'])}",
                "/tourism/")
    if key == "petrol":
        from text_fuel import day, eur
        return eur(s["value"]), f"Average price of a liter of petrol, week of {day(s['period'])}", "/fuel-prices/"
    if key == "basket":
        from text_basket import day, eur
        return (eur(s["value"]), f"Typical cost of {s['n']} staple foods in Bulgarian shops, {day(s['date'])}",
                "/shopping-basket/")
    if key == "euro":
        from text_euro import signed
        return (signed(s["value"]),
                f"Change in consumer prices from {month_name(s['base'])} to {month_name(s['period'])}"
                f"{' (flash estimate)' if s.get('flash') else ''}", "/prices-since-euro/")
    return None


def figures_for(keys: list[str], summaries: dict) -> list[tuple[str, str, str, str]]:
    """(name, figure, label, link) for the given homepage figures, skipping any without data."""
    names = {key: name for tiles in TILES.values() for key, name, _ic in tiles}
    out = []
    for key in keys:
        parts = tile_parts(key, summaries[key]) if summaries.get(key) else None
        if parts:
            out.append((names[key], *parts))
    return out


def build(page, fmt_date, summaries: dict, cfg: dict | None = None, today: date | None = None,
          lead_html: str = "") -> str:
    """summaries: number id -> the summary dict that page's builder returned (or None)."""
    cfg = cfg or read_config()
    today = today or date.today()
    e = html.escape
    q = QUESTIONS[cfg["question"]]
    s = summaries.get(q["from"])
    if not s:
        raise ConfigError(f"homepage.txt: the {cfg['question']!r} question needs {q['from']} data, "
                          f"which is not available yet. Pick another question.")
    question = cfg["question_text"] or q["q"]
    paras = s["paras"][:q["paras"]]
    if q.get("replace"):
        paras = [p.replace(*q["replace"]) for p in paras]
    answer = (f'<p class="answer">{e(paras[0])}</p>'
              + "".join(f"<p>{e(p)}</p>" for p in paras[1:]))

    figs = {}
    for t in nav.TOPICS:
        for key, name, ic in TILES.get(t["id"], []):
            ts = summaries.get(key)
            parts = tile_parts(key, ts) if ts else None
            if parts:
                figs[key] = (name, ic, *parts, short_sources(ts.get("source")))

    tiles = "".join(f"""
      <li class="home-num">
        <a href="{href}"><span class="tile-name">{nav.icon(ic, "ico", 20)}{e(name)}</span>
        <span class="num">{e(fig)}</span><span class="num-label">{e(label)}</span></a>
        <p class="home-src">Source: {src}</p>
      </li>""" for name, ic, fig, label, href, src in (figs[k] for k in KEY_FIGURES if k in figs))
    front = f"""
<section class="home-front{'' if lead_html else ' no-lead'}">{lead_html}
    <ul class="key-figures">{tiles}
    </ul>
</section>"""

    cards = {}
    for t in nav.TOPICS:
        keys = [k for k, _, _ in TILES.get(t["id"], []) if k in figs]
        if not keys:
            continue
        items = "".join(f"""
        <li><a class="tc-name" href="{href}">{e(name)}</a>
          <span class="tc-label">{e(label)}. <span class="tc-src">{src}</span></span>
          <a class="tc-num" href="{href}" tabindex="-1" aria-label="{e(name)}: {e(fig)}">{e(fig)}</a></li>"""
                        for name, ic, fig, label, href, src in (figs[k] for k in keys))
        cards[t["id"]] = (len(keys), f"""
    <section class="topic-card w{{w}}" id="{t['id']}">
      <h3 class="topic-head"><a href="{t['path']}">{e(t['name'])}</a></h3>
      <ul>{items}
      </ul>
    </section>""")
    by_topic = "".join(cards[i][1].replace("{w}", str(w), 1)
                       for w, i in card_rows([(n, i) for i, (n, _) in cards.items()]))
    numbers = f"""
<section class="home-topic home-all">
  <h2 class="topic-head">{nav.icon("layout-grid", "ico", 22)}Every topic in numbers</h2>
  <div class="topic-cards">{by_topic}
  </div>
</section>"""

    asked = "".join(
        f'\n    <li><a href="{QUESTIONS[k]["href"]}">{e(QUESTIONS[k]["q"])}</a></li>'
        for k in READER_QUESTIONS if summaries.get(QUESTIONS[k]["from"]))

    body = f"""
<section class="home-intro">
  <div class="intro-text">
    <h1 class="visually-hidden">Bulgaria in Numbers: official figures on Bulgaria</h1>
    <p class="lead">The latest numbers on prices, pay, jobs and people, explained in plain English.
    Each one comes from a public source, linked beside it.</p>
  </div>
  <div class="figure-field" aria-hidden="true"></div>
</section>
{front}
{numbers}

<section class="block home-feature">
  <div class="qotm">
    <p class="kicker">Question of the month, {today:%B %Y}</p>
    <h2 class="qotm-q">{e(question)}</h2>
    <div class="qotm-answer">
      {answer}
    </div>
    <p class="home-src">{source_line(s.get('source'), fmt_date)}</p>
    <p><a class="more" href="{q['href']}">{e(q['more'])}</a></p>
  </div>
  <div class="home-asked">
    <h2>Questions readers ask</h2>
    <ul>{asked}
    </ul>
  </div>
</section>
"""
    return page("Bulgaria in Numbers: official statistics on Bulgaria in plain English",
                "Bulgaria's inflation, wages, jobs, population and prices explained in plain English, "
                "with official data from Eurostat and the National Statistical Institute.", "/", body)
