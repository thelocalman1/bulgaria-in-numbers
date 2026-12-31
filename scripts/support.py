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
HEADLINE = "Help keep the numbers coming"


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


def popup_on(path: str) -> bool:
    """The pop-up appears on indicator pages and articles only, never on the homepage or on
    pages such as newsletter, contact, privacy or this support page."""
    import nav
    if not url():
        return False
    if path in {p["path"] for p in nav.PAGES.values()}:
        return True
    return path.startswith("/articles/") and path != "/articles/"


def popup_html() -> str:
    e = html.escape
    mini = "".join(f'<rect x="0" y="{y}" width="{w}" height="7" fill="{c}"/>'
                   for c, w, y in (("#FFFFFF", 15.7, 3), ("#00966E", 22.9, 13), ("#D62612", 30, 23)))
    return f"""<aside class="support-pop" role="dialog" aria-labelledby="support-pop-title" hidden>
  <button class="support-pop-close" type="button" aria-label="Close">&times;</button>
  <div class="support-pop-band"><svg viewBox="0 0 30 33" width="30" height="33" aria-hidden="true">{mini}</svg></div>
  <div class="support-pop-body">
    <p class="support-pop-title" id="support-pop-title">Finding this useful?</p>
    <p>Bulgaria in Numbers is free and has no ads. A small donation helps keep it running.</p>
    <div class="support-pop-actions">
      <a class="support-pop-go" href="/support/">{cup("cup", 22, False)}Support us</a>
      <button class="support-pop-later" type="button">Maybe later</button>
    </div>
  </div>
</aside>"""


# Pages about the site itself that end with a short note on donations.
NOTE_PATHS = ("/contact/", "/newsletter/", "/method/", "/corrections/", "/about/")


def note(path: str) -> str:
    if not url() or path not in NOTE_PATHS:
        return ""
    return f"""
<aside class="support-note" aria-labelledby="support-note-h">
  {cup("cup", 44)}
  <div>
    <h2 id="support-note-h">Bulgaria in Numbers is free and has no ads</h2>
    <p>One person runs it in their spare time. If it is useful to you, a small donation helps cover
    the hosting and the time that goes into new topics.</p>
  </div>
  <a class="support-pop-go" href="/support/">Support us</a>
</aside>"""


def about_section() -> str:
    if not url():
        return ""
    return """
  <h2>Who pays for it</h2>
  <p>The site has no ads, no paywall and no sponsor. It is run by one person, and the running
  costs are paid out of pocket and from readers' <a href="/support/">donations</a>.</p>"""


def privacy_section() -> str:
    if not url():
        return ""
    return f"""

  <h2 id="support">Donations</h2>
  <p>Donations go through {PLATFORM}, which handles the payment with PayPal or Stripe. We never
  see card or bank details. {PLATFORM} shows us the name and message you give, or none if you
  give to it anonymously, and its own privacy policy applies to the data it collects. Our pages
  only link to {PLATFORM} and load nothing from it, so it learns nothing about you unless you
  click through. When you close the support reminder on a page, that choice is saved only in your
  own browser, so the reminder stays away for a while.</p>"""


# Same colors and proportions as the logo (22 : 32 : 42): white shortest, then green, red longest.
BARS = [("#FFFFFF", 146.7, 30), ("#00966E", 213.3, 88), ("#D62612", 280.0, 146)]  # color, full length, y


def scene() -> str:
    """The logo's three bars on the cobalt band. Euro coins roll in from the right and each bar
    grows a step as a coin reaches it. Pure CSS animation (style.css, .sp-*); still with reduced motion."""
    bars, coins = [], []
    for i, (color, length, y) in enumerate(BARS):
        bars.append(f'<rect class="sp-bar sp-bar{i}" x="50" y="{y}" width="{length}" height="40" fill="{color}"/>')
        coins.append(f'<g transform="translate(0 {y + 20})"><g class="sp-coin sp-coin{i}">'
                     f'<circle r="13" fill="#FFD25A" stroke="#E0A800" stroke-width="2"/>'
                     f'<text y="5" text-anchor="middle">€</text></g></g>')
    return ('<svg class="support-scene" viewBox="0 0 400 214" aria-hidden="true" focusable="false">'
            + "".join(bars) + "".join(coins) + '</svg>')


def page_html(page) -> dict[str, str]:
    link = url()
    if not link:
        return {}
    import nav
    e = html.escape
    body = f"""
<section class="support-hero">
  <div class="support-copy">
    <h1>{e(HEADLINE)}</h1>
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
