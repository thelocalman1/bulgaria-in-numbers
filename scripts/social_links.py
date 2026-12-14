"""The site's social media accounts, shown in the footer and on the contact page.

Give an account its address in `url` once the profile exists. Until then it is listed as
"soon" without a link. Accounts with an address are also named in the Organization data
for search engines (scripts/seo.py).
"""
from __future__ import annotations

import html

ACCOUNTS = [
    {"name": "X", "handle": "@BGinNumbers", "url": "https://x.com/BGinNumbers"},
    {"name": "Facebook", "handle": "", "url": ""},
    {"name": "Instagram", "handle": "", "url": ""},
    {"name": "Bluesky", "handle": "", "url": ""},
    {"name": "LinkedIn", "handle": "", "url": ""},
]


def live() -> list[dict]:
    return [a for a in ACCOUNTS if a["url"]]


def follow_html(cls: str = "follow") -> str:
    """One line: linked accounts first, then the ones still to come, without links."""
    e = html.escape
    items = [f'<a href="{e(a["url"])}" rel="me noopener" target="_blank">{e(a["name"])}'
             f'{" " + e(a["handle"]) if a["handle"] else ""}</a>' for a in live()]
    soon = [e(a["name"]) for a in ACCOUNTS if not a["url"]]
    if soon:
        items.append(f'<span class="soon">{", ".join(soon)} soon</span>')
    return f'<p class="{cls}">Follow us: {" &middot; ".join(items)}</p>'
