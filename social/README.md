# Social posting

`scripts/social_post.py` runs at the end of the daily workflow and posts to
Bluesky, Facebook and Instagram once their keys are set. X charges per post, so X posts are only
written, never sent: they are saved in `data/social/x_drafts.json` and the release email lists them
with a "Post on X" link that opens X with the text filled in.

- Data posts: when a card's figure is new (new reference period), its card and caption go out.
  The words come from `site/social/cards.json`, written by `social_cards.py` from the data.
- Editorial posts: add an entry to `queue.json`. Entries go out first, on or after
  their date. Text is agreed with Pesho before it goes in. An article post sets "title" to the
  article headline, which is then used instead of "text". Posts carry hashtags (#Bulgaria plus
  the entry's "hashtags" or the topic's) and no "Source:" line; the linked page names the source.

```json
[
  {"id": "launch-2026-12-15", "date": "2026-12-15",
   "title": "Article headline (optional; used instead of text)",
   "text": "First sentence, used alone where space is short.",
   "hashtags": ["#Euro", "#Prices"],
   "more": "Optional further sentences.",
   "source": "Eurostat, HICP index (prc_hicp_minr)",
   "image": "/social/prices-since-euro.png",
   "alt": "Description of the image for screen readers.",
   "link": "https://bulgariainnumbers.eu/prices-since-euro/"}
]
```

Repository variable `SOCIAL_POSTING`: `on` or `auto` lets runs on main post by themselves; `off` or
`dry` (default) never post. It does not affect the X texts. What has been posted or drafted is kept in
`data/social/posted.json`.

Secrets: `BSKY_HANDLE`, `BSKY_APP_PASSWORD`, `META_PAGE_ID`, `META_PAGE_TOKEN`, `IG_USER_ID`. The X
secrets are no longer passed to the posting step, so nothing can be charged.
