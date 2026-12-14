"""The donation link (Ko-fi) and the /support/ page.

Set SUPPORT_URL to the Ko-fi page, e.g. "https://ko-fi.com/bulgariainnumbers", once the account
exists. While it is empty nothing is shown anywhere: no footer link, no /support/ page and no
privacy section. The SUPPORT_URL environment variable, if set, wins (useful for a local preview).

The button is a plain link. We do not load Ko-fi's widget script, so no third-party code or
cookies reach readers until they choose to click through.
"""
from __future__ import annotations

import html
import os

SUPPORT_URL = "https://ko-fi.com/bginnumbers"
PLATFORM = "Ko-fi"


def url() -> str:
    return os.environ.get("SUPPORT_URL", SUPPORT_URL).strip()


def footer_link() -> str:
    return '<a href="/support/">Support the site</a>' if url() else ""


def about_section() -> str:
    if not url():
        return ""
    return """
  <h2>Who pays for it</h2>
  <p>The site has no ads, no paywall and no sponsor. It is run by one person, and the running
  costs are paid out of pocket. Readers who find it useful can <a href="/support/">chip in</a>.</p>"""


def privacy_section() -> str:
    if not url():
        return ""
    return f"""

  <h2 id="support">Donations</h2>
  <p>Donations go through {PLATFORM}, which handles the payment with PayPal or Stripe. We never
  see card or bank details. {PLATFORM} shows us the name and message you give, or none if you
  give to it anonymously, and its own privacy policy applies to the data it collects. Our pages
  only link to {PLATFORM} and load nothing from it, so it learns nothing about you unless you
  click through.</p>"""


def page_html(page) -> dict[str, str]:
    link = url()
    if not link:
        return {}
    e = html.escape
    body = f"""
<article class="indicator support">
  <h1>Support Bulgaria in Numbers</h1>
  <p class="lead">This site is free to read and to reuse. If it has saved you time or answered a
  question, you can help keep it running with a small donation.</p>
  <p><a class="support-button" href="{e(link)}" rel="noopener" target="_blank">Donate on {PLATFORM}</a></p>
  <h2>What the money pays for</h2>
  <p>The site has no ads and no paywall, and it is run by one person in their spare time. Donations
  cover the web hosting and the domain, and the rest buys time to add new topics, such as
  electricity prices, the state budget and regional figures.</p>
  <h2>What it does not buy</h2>
  <p>Giving does not change what we publish. Every figure still comes from the official source
  named beside it, and the text around it is written the same way whoever gives. We do not
  accept money in return for coverage.</p>
  <h2>How it works</h2>
  <p>The button opens our page on {PLATFORM}, an outside service. You can give once or monthly,
  with a card or PayPal, and you do not need an account. {PLATFORM} takes no cut of one-off
  donations, though the payment provider charges its usual fee. See the
  <a href="/privacy/#support">privacy note</a> for what data is involved.</p>
  <p>If you would rather help in another way, sharing a chart or <a href="/contact/">telling us</a>
  about a mistake or a missing topic helps as much.</p>
</article>
"""
    return {"support/index.html": page(
        "Support the site | Bulgaria in Numbers",
        "How to support Bulgaria in Numbers with a donation, and what the money pays for.",
        "/support/", body)}
