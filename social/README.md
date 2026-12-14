# Social posting

`scripts/social_post.py` runs at the end of the daily workflow and posts at most once a day
to Bluesky, Facebook, Instagram, X and LinkedIn (LinkedIn through Buffer).

- Data posts: when a card's figure is new (new reference period), its card and caption go out.
  The words come from `site/social/cards.json`, written by `social_cards.py` from the data.
- Editorial posts: add an entry to `queue.json`. Entries go out first, one a day, on or after
  their date. Text is agreed with Pesho before it goes in.

```json
[
  {"id": "launch-2026-12-15", "date": "2026-12-15",
   "text": "First sentence, used alone where space is short.",
   "more": "Optional further sentences.",
   "source": "Eurostat, HICP index (prc_hicp_minr)",
   "image": "/social/prices-since-euro.png",
   "alt": "Description of the image for screen readers.",
   "link": "https://bulgariainnumbers.eu/prices-since-euro/"}
]
```

Repository variable `SOCIAL_POSTING`: `on` posts only from a manual run of the workflow with
"social_post" ticked; `auto` lets the daily run post by itself; `off` or `dry` (default) never post. Set `X_LINKS` to `on` to put links in X posts (X charges $0.20 per post with a link,
$0.015 without). What has been posted is kept in `data/social/posted.json`.

Secrets: `BSKY_HANDLE`, `BSKY_APP_PASSWORD`, `META_PAGE_ID`, `META_PAGE_TOKEN`, `IG_USER_ID`,
`X_CLIENT_ID`, `X_CLIENT_SECRET` (OAuth 2.0). Connect the account once at
https://bulgariainnumbers.eu/x-connect/ (needs that URL as a callback in the X app); that is the only way
to get image permission. The rotating refresh token is kept in `social-data/x-token.json` in the FTP home
folder, outside public_html. An optional `X_REFRESH_TOKEN` secret (console token, no images) is used only
until the page has been used, `BUFFER_API_KEY`,
`BUFFER_LINKEDIN_CHANNEL`, optional `BUFFER_ORG_ID`.
