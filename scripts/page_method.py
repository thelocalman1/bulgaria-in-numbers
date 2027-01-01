"""The /method/ page: which institutions the figures come from, and how they are checked and corrected.

Kept short on purpose (Pesho, Dec 23, 2026): no thresholds, schedules or tooling here. Dataset
codes, release dates and retrieval dates belong in the source box of each indicator page.
A new source needs one row in SOURCES; a new page by a listed institution needs its path there.
"""
from __future__ import annotations

import html

import nav

# (institution, what we take from it, pages to link). No page links for Eurostat, which is
# behind most of the site.
SOURCES = [
    ("Eurostat", "The EU's statistical office, and the source for most pages and for nearly every "
     "comparison with other EU countries.", []),
    ("National Statistical Institute (NSI)", "Bulgaria's own statistical office.",
     ["/inflation/", "/wages/", "/migration/", "/job-vacancies/", "/industrial-production/", "/rail-safety/",
      "/business-climate/", "/producer-prices/", "/tourism/", "/electricity-prices/",
      "/fuel-prices/", "/shopping-basket/", "/road-safety/", "/crime/"]),
    ("Bulgarian National Bank", "Trade, foreign investment, loans, interest rates, external debt and economic forecasts.",
     ["/trade-and-investment/", "/interest-rates-and-loans/", "/external-debt-and-reserves/", "/economic-forecasts/"]),
    ("Ministry of Finance", "Monthly budget and government debt figures.", ["/government-debt-and-budget/"]),
    ("National Social Security Institute", "Pensions and the number of pensioners.", ["/pensions/"]),
    ("Ministry of Interior", "Road accidents and registered crime.", ["/road-safety/", "/crime/"]),
    ("Central Election Commission", "Election results.", ["/elections/"]),
    ("Council of Ministers", "Minimum wage decrees.", ["/wages/"]),
    ("Commission for Consumer Protection", "Shelf prices reported by retail chains.", ["/shopping-basket/"]),
    ("European Commission", "Weekly pump prices, economic forecasts, and money paid to and received from the EU.",
     ["/fuel-prices/", "/economic-forecasts/", "/eu-money/"]),
    ("European Central Bank", "An estimate of how much the euro changeover raised prices.",
     ["/prices-since-euro/"]),
    ("IMF and World Bank", "Economic forecasts.", ["/economic-forecasts/", "/government-debt-and-budget/"]),
    ("Energy and Water Regulatory Commission (KEVR)", "Household electricity, heating and natural gas prices.",
     ["/household-energy-prices/", "/natural-gas-prices/"]),
    ("Electricity market", "Prices from the Bulgarian energy exchange (IBEX). Older months and neighboring "
     "countries come from Ember, an energy think tank, and are not official statistics.",
     ["/electricity-prices/"]),
]


def _source_rows() -> str:
    names = {p["path"]: p["name"] for p in nav.PAGES.values()}
    rows = []
    for inst, what, paths in SOURCES:
        links = ", ".join(f'<a href="{p}">{html.escape(names[p])}</a>' for p in paths)
        rows.append(f"      <dt>{html.escape(inst)}</dt><dd>{html.escape(what)}"
                    + (f"<br>{links}" if links else "") + "</dd>")
    return "\n".join(rows)


def body() -> str:
    return f"""
<article class="indicator">
  <h1>How we get the numbers</h1>
  <p class="lead">The figures on this site come from public sources, nearly all of them official
  institutions. They are taken straight from the published data, and each page names its source,
  links to it and gives the date we retrieved it.</p>

  <section class="block">
    <h2>Where the figures come from</h2>
    <dl>
{_source_rows()}
    </dl>
    <p>Articles in the <a href="/latest/">Latest</a> section list their own sources at the end.</p>
  </section>

  <section class="block">
    <h2>What we check</h2>
    <p>New figures are checked before they appear here. If one looks wrong or a source cannot be
    read, the page keeps the last good figures until we have compared them with the original.</p>
    <p>For inflation we wait for the final figure and leave out the early flash estimates. When we
    compare Bulgaria with other EU countries we use Eurostat's inflation measure (HICP), which is
    calculated the same way everywhere. NSI's national rate can differ, and the
    <a href="/inflation/">inflation page</a> shows both.</p>
  </section>

  <section class="block">
    <h2>Revisions and corrections</h2>
    <p>Statistical offices often revise their figures as better data comes in, and our pages follow
    the latest version. When the mistake is ours, we fix it and record it with the date on the
    <a href="/corrections/">corrections page</a>. If something looks wrong to you, please
    <a href="/contact/">tell us</a>.</p>
  </section>
</article>
"""


def build(page) -> dict[str, str]:
    return {"method/index.html": page(
        "How we get the numbers | Bulgaria in Numbers",
        "Which institutions the figures on Bulgaria in Numbers come from, and how they are checked "
        "and corrected.",
        "/method/", body())}
