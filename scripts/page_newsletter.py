"""Newsletter signup form, its pages and the privacy page.

The signup is self-hosted: PHP scripts on the web host keep the list in a folder outside
public_html and send the double opt-in email with PHP mail(). See
scripts/templates/newsletter_lib.php for where the files live.
"""
from __future__ import annotations

import re
from pathlib import Path

import support

TEMPLATES = Path(__file__).resolve().parent / "templates"

PROMISE = ("About one email a month when Bulgaria's main figures change, with a short note on "
           "what they mean. No ads, and you can leave with one click.")

ERRORS = {
    "email": "That email address does not look right. Please check it and try again.",
    "consent": "Please tick the box to agree to receive the newsletter, then send the form again.",
    "limit": "Too many signups have come from your connection in the last hour. Please try again later.",
    "send": "We could not send the confirmation email because of a problem on our side. "
            "Please try again in a few minutes.",
    "link": "That link is not valid or has expired. Confirmation links work for seven days. "
            "You can sign up again below.",
    "offline": "The newsletter signup is not switched on yet, so nothing was saved. "
               "Please check back in a few days.",
}


def form(uid: str, compact: bool = False) -> str:
    """The signup form. uid keeps label ids unique when a page has more than one form."""
    return f"""<form class="signup-form{' compact' if compact else ''}" method="post" action="/newsletter/subscribe.php">
    <label for="{uid}-email">Your email</label>
    <div class="signup-row">
      <input id="{uid}-email" name="email" type="email" required maxlength="200" autocomplete="email" placeholder="you@example.com">
      <button type="submit">Subscribe</button>
    </div>
    <label class="consent"><input name="consent" type="checkbox" value="yes" required>
      <span>Send me the Bulgaria in Numbers newsletter. I can unsubscribe at any time.
      See the <a href="/privacy/#newsletter">privacy note</a>.</span></label>
    <div class="hp" aria-hidden="true">
      <label for="{uid}-website">Leave this field empty</label>
      <input id="{uid}-website" name="website" type="text" tabindex="-1" autocomplete="off">
    </div>
    <input type="hidden" name="t" value="">
  </form>"""


def signup_block() -> str:
    """The box shown at the end of the homepage and of every indicator page."""
    return f"""
<aside class="block signup" aria-labelledby="signup-h">
  <div class="signup-text">
    <h2 id="signup-h">Get the new figures by email</h2>
    <p>{PROMISE}</p>
  </div>
  {form("nl", compact=True)}
</aside>"""


def newsletter_page(page) -> str:
    errors = "\n".join(f'  <p class="notice" id="err-{k}" role="alert">{v}</p>' for k, v in ERRORS.items())
    body = f"""
<article class="indicator contact">
  <h1>Newsletter</h1>
  <p class="lead">{PROMISE}</p>
  <p>Each issue covers the figures that changed since the last one, such as inflation, wages or
  unemployment, and links to the pages with the full data and sources. Like the site, the
  newsletter is free.</p>
{errors}
  {form("np")}
  <p class="note">After you subscribe we send you an email with a confirmation link. You are only
  added to the list once you click it, so nobody can sign you up without your knowledge. Every
  newsletter has an unsubscribe link at the bottom. The <a href="/privacy/#newsletter">privacy
  note</a> explains what we keep and for how long.</p>
</article>
"""
    return page("Newsletter | Bulgaria in Numbers",
                "Get Bulgaria's main official figures by email, about once a month.", "/newsletter/", body)


def simple_page(page, path: str, title: str, heading: str, text: str, noindex: bool = False,
                description: str = "") -> str:
    body = f"""
<article class="indicator contact">
  <h1>{heading}</h1>
  {text}
</article>
"""
    out = page(f"{title} | Bulgaria in Numbers", description or title, path, body)
    if noindex:
        out = out.replace("<head>\n", '<head>\n<meta name="robots" content="noindex">\n', 1)
    return out


def check_email_page(page) -> str:
    return simple_page(page, "/newsletter/check-email/", "Check your email", "Check your email", """
  <p class="lead">We have sent you an email with a link. Please click it to confirm your
  subscription. Until you do, you are not on the list.</p>
  <p>The email comes from Bulgaria in Numbers and should arrive within a few minutes.
  If you cannot find it, look in your spam or promotions folder. If you are already subscribed,
  you will not get a second confirmation.</p>
  <p><a href="/">Back to the homepage</a></p>""", noindex=True)


def confirmed_page(page) -> str:
    return simple_page(page, "/newsletter/confirmed/", "Subscription confirmed", "You are subscribed", """
  <p class="lead">Thank you. Your subscription is confirmed, and the next issue will come to your
  inbox when the figures are updated.</p>
  <p>Every newsletter has a link at the bottom that removes you from the list straight away.</p>
  <p><a href="/">Back to the homepage</a></p>""", noindex=True)


def unsubscribe_page(page) -> str:
    # unsubscribe.php fills in __EMAIL__ and __TOKEN__ when a reader opens their personal link.
    return simple_page(page, "/newsletter/unsubscribe/", "Unsubscribe", "Unsubscribe", """
  <p class="lead">Press the button to remove <b>__EMAIL__</b> from the Bulgaria in Numbers
  newsletter.</p>
  <form class="contact-form" method="post" action="/newsletter/unsubscribe.php">
    <input type="hidden" name="e" value="__EMAIL__">
    <input type="hidden" name="t" value="__TOKEN__">
    <button type="submit">Unsubscribe</button>
  </form>
  <p class="note">We ask you to press a button because some email filters open links by
  themselves, and we do not want them to unsubscribe you by accident.</p>""", noindex=True)


def unsubscribed_page(page) -> str:
    return simple_page(page, "/newsletter/unsubscribed/", "Unsubscribed", "You have been unsubscribed", """
  <p class="lead">Your address has been removed from the list and you will not get any more
  newsletters from us.</p>
  <p>If this was a mistake, you can <a href="/newsletter/">subscribe again</a> at any time.</p>""",
                       noindex=True)


ANALYTICS_LEAD = """
  <p class="lead">This site collects as little personal data as it can. It has no advertising.
  It counts visits with Google Analytics only if you agree to it in the cookie banner.</p>
"""
NO_ANALYTICS_LEAD = """
  <p class="lead">This site collects as little personal data as it can. It has no advertising,
  no analytics and no tracking cookies.</p>
"""
ANALYTICS_SECTION = """
  <h2 id="analytics">Visitor statistics (Google Analytics)</h2>
  <p>With your consent we use Google Analytics 4, run by Google Ireland Limited, to count how many
  people read each page, how they found the site and what kind of device they use. Until you press
  Accept in the cookie banner, nothing from Google Analytics loads and no Analytics cookies are
  set. If you decline, the site works exactly the same.</p>
  <p>When you accept, Google Analytics sets first-party cookies named _ga and _ga_ followed by a
  code. They hold a random number that tells visits from the same browser apart and last up to
  two years unless you delete them. We have turned off Google signals and advertising features, so
  the data is not linked to your Google account or used for ads. Google does not log or store IP
  addresses in Google Analytics 4. We see only totals and keep the statistics for at most 14
  months. Google may process the data in the United States under the EU-U.S. Data Privacy
  Framework. The legal basis is your consent under Article 6(1)(a) of the GDPR.</p>
  <p>You can change your mind at any time with the <a href="#" class="cookie-settings">Cookie
  settings</a> link at the bottom of every page. If you decline after accepting, the Analytics
  cookies are deleted from your browser. Your choice itself is saved only in your browser.
  Google explains how it uses data at
  <a href="https://policies.google.com/technologies/partner-sites">policies.google.com</a>.</p>
"""


def privacy_page(page, analytics: bool = False) -> str:
    return simple_page(page, "/privacy/", "Privacy", "Privacy", (ANALYTICS_LEAD if analytics else NO_ANALYTICS_LEAD)
                       + (ANALYTICS_SECTION if analytics else "") + """

  <h2 id="newsletter">Newsletter</h2>
  <p>When you subscribe we keep your email address, the time you signed up and confirmed, and the
  page you signed up on. We keep this so we can send you the newsletter and show, if ever asked,
  that you agreed to receive it. The legal basis is your consent under Article 6(1)(a) of the
  GDPR.</p>
  <p>The list is stored on the server that hosts this website. It is not shared with, sold to
  or seen by anyone else, and no outside mailing service is used. If you never click the
  confirmation link, your address is deleted after seven days. When you unsubscribe, it is
  deleted from the list straight away. We keep a dated log of signups and unsubscribes that holds
  only a scrambled code made from the address, not the address itself.</p>
  <p>Once a month a backup copy of the list is saved in a private folder on the same server, which
  is not reachable from the web, and the editor may keep a copy on a private computer. Backups are deleted after a
  year, so an address you removed can stay in an older backup for up to twelve months. It is
  never used from there.</p>

  <h2 id="contact">Contact form</h2>
  <p>Messages sent through the <a href="/contact/">contact form</a> reach us by email. The
  website does not store them, and we use your address only to reply.</p>

""" + support.privacy_section() + """

  <h2 id="fonts">Fonts and server logs</h2>
  <p>The site loads its fonts from Google Fonts, so your browser connects to Google's servers and
  shares your IP address with them when a page opens. Like most websites, our host keeps
  standard server logs, which include IP addresses, for security and troubleshooting. The light
  or dark setting you choose is saved in your own browser and is never sent to us.</p>

  <h2 id="rights">Your rights</h2>
  <p>You can ask to see, correct or delete any data we hold about you, or withdraw your consent,
  by writing to us through the <a href="/contact/">contact page</a>. You also have the right to
  complain to a data protection authority. In Bulgaria that is the Commission for Personal Data
  Protection (<a href="https://www.cpdp.bg/en/">cpdp.bg</a>).</p>
  <p class="note">Last updated: 20 December 2026.</p>""",
                       description="What personal data Bulgaria in Numbers collects, why, and how to "
                                   "ask for it to be deleted.")


def php_files(sender: str) -> dict[str, str]:
    if sender and not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", sender):
        raise SystemExit(f"NEWSLETTER_FROM is not a valid address: {sender!r}")
    out = {}
    for name in ("lib", "subscribe", "confirm", "unsubscribe"):
        src = (TEMPLATES / f"newsletter_{name}.php").read_text()
        out[f"newsletter/{name}.php"] = src.replace("__NEWSLETTER_FROM__", sender)
    return out


def build(page, sender: str, analytics: bool = False) -> dict[str, str]:
    files = {
        "newsletter/index.html": newsletter_page(page),
        "newsletter/check-email/index.html": check_email_page(page),
        "newsletter/confirmed/index.html": confirmed_page(page),
        "newsletter/unsubscribe/index.html": unsubscribe_page(page),
        "newsletter/unsubscribed/index.html": unsubscribed_page(page),
        "privacy/index.html": privacy_page(page, analytics),
    }
    files.update(php_files(sender))
    return files
