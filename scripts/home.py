"""The homepage: one question of the month, three numbers to know, and the questions readers ask.

Which question and which numbers appear is set in homepage.txt at the top of the repository,
so the choice can be changed on GitHub without touching code. Every answer and figure comes
from the summaries the indicator pages return; nothing here contains a number.
"""
from __future__ import annotations

import html
from datetime import date

from common import ROOT, month_name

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
            raise ConfigError(f"homepage.txt line {n}: expected 'question:', 'question_text:' "
                              f"or 'numbers:', found {line!r}")
        cfg[key] = value.strip()
    q = cfg.get("question", "").lower()
    if q not in QUESTIONS:
        raise ConfigError(f"homepage.txt: question {q!r} is not one of: {', '.join(QUESTIONS)}")
    nums = [x.strip().lower() for x in cfg.get("numbers", "").split(",") if x.strip()]
    bad = [x for x in nums if x not in NUMBERS]
    if bad:
        raise ConfigError(f"homepage.txt: numbers {', '.join(map(repr, bad))} not recognized. "
                          f"Use: {', '.join(NUMBERS)}")
    if len(nums) != 3 or len(set(nums)) != 3:
        raise ConfigError(f"homepage.txt: numbers needs three different ids, found {len(nums)}: "
                          f"{', '.join(nums)}")
    text_q = cfg.get("question_text", "")
    if text_q and not text_q.endswith("?"):
        raise ConfigError(f"homepage.txt: question_text should end with a question mark: {text_q!r}")
    return {"question": q, "question_text": text_q, "numbers": nums}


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


def tile_parts(key: str, s: dict) -> tuple[str, str, str] | None:
    """(figure, label, link) for one of the three numbers, from that page's summary."""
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


def build(page, fmt_date, summaries: dict, cfg: dict | None = None, today: date | None = None) -> str:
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

    tiles = []
    for key in cfg["numbers"]:
        ts = summaries.get(key)
        parts = tile_parts(key, ts) if ts else None
        if not parts:
            continue
        fig, label, href = parts
        tiles.append(f"""
    <li class="home-num">
      <a href="{href}"><span class="num">{e(fig)}</span><span class="num-label">{e(label)}</span></a>
      <p class="home-src">{source_line(ts.get('source'), fmt_date)}</p>
    </li>""")

    asked = "".join(
        f'\n    <li><a href="{QUESTIONS[k]["href"]}">{e(QUESTIONS[k]["q"])}</a></li>'
        for k in READER_QUESTIONS if summaries.get(QUESTIONS[k]["from"]))

    body = f"""
<section class="qotm">
  <p class="kicker">Question of the month, {today:%B %Y}</p>
  <h1>{e(question)}</h1>
  <div class="qotm-answer">
    {answer}
  </div>
  <p class="home-src">{source_line(s.get('source'), fmt_date)}</p>
  <p><a class="more" href="{q['href']}">{e(q['more'])}</a></p>
</section>

<section class="block home-numbers">
  <h2>Three numbers to know</h2>
  <ul>{''.join(tiles)}
  </ul>
</section>

<section class="block home-asked">
  <h2>Questions readers ask</h2>
  <ul>{asked}
  </ul>
</section>
"""
    return page("Bulgaria in Numbers: official statistics on Bulgaria in plain English",
                "Bulgaria's inflation, wages, jobs, population and prices explained in plain English, "
                "with official data from Eurostat and the National Statistical Institute.", "/", body)
