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


def cup(cls: str = "cup", size: int = 30, steam: bool = True) -> str:
    """A coffee cup with a heart on it, in the spirit of a Ko-fi button (our own drawing)."""
    st = ('<path class="steam s1" d="M11 4c-1.5 1.6 1.5 3.2 0 4.8"/><path class="steam s2" d="M16 3c-1.5 1.6 1.5 3.2 0 4.8"/>'
          '<path class="steam s3" d="M21 4c-1.5 1.6 1.5 3.2 0 4.8"/>') if steam else ""
    return (f'<svg class="{cls}" viewBox="0 0 32 32" width="{size}" height="{size}" aria-hidden="true" focusable="false" '
            'fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            + st + '<path d="M5 12h19v8a7 7 0 0 1-7 7h-5a7 7 0 0 1-7-7z"/><path d="M24 14h1.5a3.5 3.5 0 0 1 0 7H24"/>'
            '<path class="heart" d="M14.5 23.2c-2.6-1.7-4-3.2-4-4.7a2 2 0 0 1 4-.6 2 2 0 0 1 4 .6c0 1.5-1.4 3-4 4.7z" '
            'fill="#FF5E5B" stroke="none"/></svg>')


def footer_link() -> str:
    return (f'<a class="support-link" href="/support/">{cup("cup", 18, False)}Support us</a>' if url() else "")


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


BARS = [(70, 150, "#FFFFFF"), (165, 180, "#3FE0A0"), (260, 135, "#FF6B5A")]  # x, full height, color


def scene() -> str:
    """Three bars in the flag colors on the cobalt band. Coins drop in and each bar steps up,
    like a chart filling up. Pure CSS animation (style.css, .sp-*); still with reduced motion."""
    bars, coins = [], []
    for i, (x, h, color) in enumerate(BARS):
        bars.append(f'<rect class="sp-bar sp-bar{i}" x="{x}" y="{200 - h}" width="70" height="{h}" fill="{color}"/>')
        coins.append(f'<g transform="translate({x + 35} 0)"><g class="sp-coin sp-coin{i}">'
                     f'<circle r="13" fill="#FFD25A" stroke="#E0A800" stroke-width="2"/>'
                     f'<text y="5" text-anchor="middle">€</text></g></g>')
    return ('<svg class="support-scene" viewBox="0 0 400 214" aria-hidden="true" focusable="false">'
            + "".join(coins) + "".join(bars)
            + '<line x1="40" x2="360" y1="201" y2="201" stroke="#fff" stroke-opacity=".5" stroke-width="2"/></svg>')


def page_html(page) -> dict[str, str]:
    link = url()
    if not link:
        return {}
    import nav
    e = html.escape
    body = f"""
<section class="support-hero">
  <div class="support-copy">
    <p class="kicker">Support the site</p>
    <h1>Keep Bulgaria in Numbers free for everyone</h1>
    <p class="lead">The site is free to read and to reuse. If it has saved you time or answered a
    question, a small donation helps keep it running.</p>
    <a class="support-button" href="{e(link)}" rel="noopener" target="_blank">{cup()}<span>Donate on {PLATFORM}</span>{nav.icon("arrow-right", "arrow", 22)}</a>
    <p class="support-small">Once or monthly, by card or PayPal. No account needed.</p>
  </div>
  {scene()}
</section>
<div class="support-cards">
  <section class="support-card">
    {nav.icon("server", "ico", 28)}
    <h2>What the money pays for</h2>
    <p>The site has no ads and no paywall, and it is run by one person in their spare time.
    Donations cover the web hosting and the domain, and the rest buys time to add new topics, such
    as electricity prices, the state budget and regional figures.</p>
  </section>
  <section class="support-card">
    {nav.icon("shield-check", "ico", 28)}
    <h2>What it does not buy</h2>
    <p>Giving does not change what we publish. Every figure still comes from the official source
    named beside it, and the text around it is written the same way whoever gives. We do not
    accept money in return for coverage.</p>
  </section>
  <section class="support-card">
    {nav.icon("credit-card", "ico", 28)}
    <h2>How the payment works</h2>
    <p>The button opens our page on {PLATFORM}, an outside service. {PLATFORM} takes no cut of
    one-off donations, though the payment provider charges its usual fee. See the
    <a href="/privacy/#support">privacy note</a> for what data is involved.</p>
  </section>
</div>
<p class="support-other">{nav.icon("share", "ico", 22)}<span>Not able to give? Sharing a chart, or
<a href="/contact/">telling us</a> about a mistake or a missing topic, helps the site too.</span></p>
"""
    return {"support/index.html": page(
        "Support the site | Bulgaria in Numbers",
        "How to support Bulgaria in Numbers with a donation, and what the money pays for.",
        "/support/", body)}
