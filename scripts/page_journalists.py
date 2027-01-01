"""The /journalists/ page: how to embed a chart, download the data and credit the site.

Outreach emails link here, so the page must make sense to someone who has not seen the site before.
"""
from __future__ import annotations

import html

import embed

PATH = "/journalists/"
EXAMPLE = "average-wage"  # slug of the chart shown as the example
CREDIT = ('Source: National Statistical Institute, via <a href="https://bulgariainnumbers.eu/wages/">Bulgaria in Numbers</a>')


def _copy_box(text: str, label: str, rows: int) -> str:
    """Text to copy; chart.js shows the button, as in the embed box under a chart."""
    return (f'<div class="embed-box copy-box"><textarea readonly rows="{rows}" aria-label="{html.escape(label)}" '
            f'spellcheck="false">{html.escape(text)}</textarea>'
            '<button type="button" class="copy" hidden>Copy code</button></div>')


def body() -> str:
    """Call after the wages page is built, which registers the example chart."""
    title = embed.CHARTS[EXAMPLE]["title"]
    code = embed.embed_code(EXAMPLE, title)
    return f"""
<article class="indicator journalists">
  <h1>For journalists</h1>
  <p class="lead">Bulgaria in Numbers explains the country through official statistics, in English.
  You can use our charts and data in your own reporting for free, as long as you credit the site.</p>

  <section class="block">
    <h2>Put a chart in your article</h2>
    <p>Open "Embed this chart" under any chart, copy the code and paste it into your article as HTML.
    The chart below was added that way. It fits phones, and its source and our credit are already on it.</p>
    <iframe class="embed-example" src="/embed/{EXAMPLE}/" title="{html.escape(title)}" width="100%" height="{embed.EMBED_HEIGHT}" loading="lazy"></iframe>
    {_copy_box(code, "Embed code for the example chart", 4)}
    <p>Embedded charts from our topic pages change when new figures come out. If your article is about
    one particular month, use "Download chart as PNG" instead. The image keeps the figures it had on
    the day you saved it, and it also works in print and on social media.</p>
  </section>

  <section class="block">
    <h2>Download the data</h2>
    <p>Every topic page has links to its data as CSV files, which open in Excel or Google Sheets.
    The latest value of each figure on the site is also in one table on
    <a href="/all-numbers/">All numbers</a>, which you can filter by topic or
    <a href="/data/all-numbers.csv">download as CSV</a>.</p>
  </section>

  <section class="block">
    <h2>How to credit us</h2>
    <p>Name the institution the figure comes from and link to the page where you found it. You can
    copy this line and change the source and the link:</p>
    {_copy_box(CREDIT, "Example credit line", 2)}
    <p>Our text and charts are licensed under <a href="{embed.LICENSE_URL}">CC BY 4.0</a>, which also
    allows commercial use and changes. If you change a chart, please say so. The data itself belongs to
    the institutions that publish it, and some have their own terms, described at the end of
    each topic page. Photos in our articles have their own credits and licenses.</p>
  </section>

  <section class="block">
    <h2>Before you quote a figure</h2>
    <p>Each topic page says which period its figures cover, where they come from and when we retrieved
    them. Official statistics are often revised, so check the page again if some time has passed. More
    about our sources is on <a href="/method/">How we get the numbers</a>, and our own mistakes are
    listed under <a href="/corrections/">Corrections</a>.</p>
  </section>

  <section class="block">
    <h2>Ask us</h2>
    <p>If you cannot find a figure, or are not sure what one means, <a href="/contact/">write to us</a>
    and choose "Media inquiry". Please mention your deadline if you have one.</p>
  </section>
</article>
"""


def build(page) -> dict[str, str]:
    return {PATH.strip("/") + "/index.html": page(
        "For journalists: using our charts and data | Bulgaria in Numbers",
        "How to embed charts from Bulgaria in Numbers, download the data as CSV and credit the site. "
        "Free to use in your reporting.", PATH, body())}
