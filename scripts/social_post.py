"""Post to Bluesky, Facebook and Instagram from the daily run, and write ready-made X posts.

X charges for every post sent through its API, so since Dec 22, 2026 the workflow passes no X
keys and nothing goes out on X by itself. Each X post is saved to data/social/x_drafts.json
instead, and the release email (watch_releases.py) lists it with a "Post on X" link that opens
X with the text filled in. The X API code below runs only if the X keys are passed again.

Run after the site is deployed, because Instagram and Facebook fetch the image
from its public address on bulgariainnumbers.eu.

What gets posted or drafted, everything due on each run:
1. An editorial post from social/queue.json whose date has come (articles, news hooks).
   These are written with Pesho and agreed before they go in the queue.
   An article on the site that nobody queued is added by itself, with its headline.
2. Otherwise one data card, automatically, when
   - its page is new (a card that has never been seen before),
   - its figure is new: the card's label names the reference period, so a new label means a
     new release (each card waits MIN_DAYS so weekly fuel or daily shop prices do not fill
     the feed), or
   - the source revised the headline figure of the same period (not for fuel or shop prices).
   At most MAX_DATA_POSTS_PER_DAY data posts go out in a day; the rest wait for the next day.

Every word of a data post comes from private/social/cards.json, written by social_cards.py from
the stored data. Nothing is typed here.

Modes (env SOCIAL_POSTING, set by the workflow): "off" does nothing, "dry" (default) prints
what would go out on each platform, "on" posts. A platform is used only when its keys are set
as secrets. X drafts are separate: X_DRAFTS=on (any run on main) saves them in every mode.
State lives in data/social/posted.json so a post never goes out twice.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SITE_DIR  # noqa: E402

SITE_URL = "https://bulgariainnumbers.eu"
STATE = ROOT / "data" / "social" / "posted.json"
QUEUE = ROOT / "social" / "queue.json"
X_DRAFTS = ROOT / "data" / "social" / "x_drafts.json"
KEEP_DRAFTS = 40
# Written on each build, outside site/ so they are not published.
CARDS = ROOT / "private" / "social" / "cards.json"
ARTICLES = ROOT / "private" / "social" / "articles.json"
GRAPH = "https://graph.facebook.com/v24.0"
UA = "bulgaria-in-numbers-poster/1.0"

# Order to post data cards in when several are new on the same day, and the fewest days
# between two posts of the same card.
PRIORITY = ["inflation", "prices-since-euro", "average-wage", "unemployment", "minimum-wage",
            "gdp-per-person", "population", "fuel-prices", "shopping-basket"]
MIN_DAYS = {"fuel-prices": 14, "shopping-basket": 28}
DEFAULT_MIN_DAYS = 20
MAX_DATA_POSTS_PER_DAY = 3
NO_REVISIONS = {"fuel-prices", "shopping-basket"}

# Every post ends with hashtags: #Bulgaria, then the item's own ("hashtags" in the queue) or
# the topic's. Posts carry no "Source:" line; the linked page names the source in full.
BASE_TAGS = ["#Bulgaria"]
TOPIC_TAGS = {
    "inflation": ["#Inflation", "#Euro"], "prices-since-euro": ["#Euro", "#Prices"],
    "average-wage": ["#Wages", "#Salaries"], "minimum-wage": ["#MinimumWage", "#Wages"],
    "unemployment": ["#Unemployment", "#Jobs"], "gdp-per-person": ["#GDP", "#EU"],
    "population": ["#Population", "#Demographics"], "fuel-prices": ["#FuelPrices", "#Petrol"],
    "fuel-price-change": ["#FuelPrices", "#Inflation"],
    "shopping-basket": ["#FoodPrices", "#Prices"],
    "industrial-production": ["#Industry", "#Economy"], "job-vacancies": ["#Jobs", "#LabourMarket"],
    "rail-safety": ["#Rail", "#Safety"], "farm-productivity": ["#Farming", "#Agriculture"],
    "ai-use": ["#AI", "#Innovation"], "migration": ["#Migration", "#Population"],
    "trade": ["#Trade", "#Investment"], "government-debt": ["#PublicDebt", "#Budget"],
    "state-budget": ["#Budget", "#PublicFinance"],
    "electricity-prices": ["#Electricity", "#Energy"], "household-energy": ["#Electricity", "#Energy"],
    "natural-gas-monthly": ["#NaturalGas", "#Energy"], "natural-gas-prices": ["#NaturalGas", "#Energy"], "housing-conditions": ["#Housing", "#EU"],
    "economic-growth": ["#Economy", "#GDP"], "labor-costs": ["#Jobs", "#LabourMarket"],
    "construction": ["#Construction", "#Economy"],
    "taxes": ["#Taxes", "#Economy"], "eu-money": ["#EUbudget", "#EUfunds"], "waste-and-recycling": ["#Recycling", "#Environment"],
    "climate-and-emissions": ["#Climate", "#Emissions"], "quality-of-life": ["#QualityOfLife", "#Society"],
    "business-climate": ["#Business", "#Economy"], "producer-prices": ["#Inflation", "#Industry"],
    "births-and-families": ["#Births", "#Families"], "life-online": ["#Internet", "#DigitalSkills"],
    "health": ["#Health", "#LifeExpectancy"], "education": ["#Education", "#Schools"],
    "tourism": ["#Tourism", "#Travel"], "elections": ["#Elections", "#Turnout"],
    "provinces": ["#Regions", "#Provinces"],
    "house-prices": ["#HousePrices", "#RealEstate"],
    "poverty": ["#Poverty", "#Inequality"], "economic-forecasts": ["#Economy", "#Forecast"],
    "pensions": ["#Pensions", "#SocialSecurity"], "interest-rates": ["#InterestRates", "#Mortgages"],
    "external-debt": ["#ExternalDebt", "#Economy"],
    "road-safety": ["#RoadSafety"], "crime": ["#Crime", "#Police"],
}
PLATFORMS = ["bluesky", "facebook", "instagram", "x"]


# ---------------------------------------------------------------------------
# Choosing what to post

def label_key(label: str) -> str:
    """A flash or provisional figure turning final is not a new release, so it is not posted again."""
    return label.replace(", flash estimate", "").replace(", provisional", "").strip()


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def pick(cards: list[dict], queue: list[dict], state: dict, today: str) -> list[dict]:
    """Return the posts to send today, each {id, kind, text parts, image, link, alt}."""
    done = set(state.get("queue_done", []))
    due = [q for q in queue if q["id"] not in done and q["date"] <= today]
    if due:
        # An article post leads with its headline, which is what people click.
        return [{"id": q["id"], "kind": "queue", "lead": q.get("title") or q["text"],
                 "more": "" if q.get("title") else q.get("more", ""),
                 "tags": q.get("hashtags", []),
                 "source": q.get("source", ""), "image": q.get("image"),
                 "link": q.get("link", ""), "alt": q.get("alt", ""),
                 "platforms": q.get("platforms", PLATFORMS)} for q in due[:1]]
    if state.get("data_posts", {}).get(today, 0) >= MAX_DATA_POSTS_PER_DAY:
        return []
    posted = state.get("cards", {})
    order = {s: i for i, s in enumerate(PRIORITY)}
    for c in sorted(cards, key=lambda c: order.get(c["slug"], 99)):
        why = reason(c, posted.get(c["slug"]), today)
        if not why:
            continue
        lead, more = c["post"][0], " ".join(c["post"][1:])
        if why == "new page":
            lead = "New page: " + lead
        elif why == "revised":
            src = re.split(r"[,(]", c.get("source", ""))[0].strip() or "The source"
            lead = f"{src} revised this figure from {posted[c['slug']]['figure']} to {c['figure']}. {lead}"
        return [{"id": c["slug"], "kind": "card", "why": why, "label": label_key(c["label"]),
                 "figure": c.get("figure", ""), "lead": lead, "more": more,
                 "tags": TOPIC_TAGS.get(c["slug"], []), "source": c["source"], "image": None,  # main() adds the page's graph
                 "link": SITE_URL + c["path"], "alt": c["alt"], "platforms": PLATFORMS}]
    return []


def reason(c: dict, last: dict | None, today: str) -> str:
    """Why this card should be posted now ('new page', 'new figure', 'revised'), or ''."""
    if last is None:
        return "new page"
    if last["label"] == label_key(c["label"]):
        old, new = last.get("figure"), c.get("figure")
        if old and new and old != new and c["slug"] not in NO_REVISIONS:
            return "revised"
        return ""
    gap = (datetime.fromisoformat(today) - datetime.fromisoformat(last["day"])).days
    return "new figure" if gap >= MIN_DAYS.get(c["slug"], DEFAULT_MIN_DAYS) else ""


def article_items(articles: list[dict], queue: list[dict], state: dict, today: str) -> list[dict]:
    """Queue entries for published articles that are not in the queue and were never announced.
    On the first run every article already on the site counts as announced."""
    if "articles_done" not in state:
        state["articles_done"] = [a["path"] for a in articles]
    known = set(state["articles_done"]) | {q.get("link", "").replace(SITE_URL, "") for q in queue}
    # Articles announced before they moved from /analysis/ to /articles/ are not new.
    known |= {re.sub(r"^/analysis/", "/articles/", p) for p in known}
    return [{"id": "article:" + a["path"], "date": today, "title": a["title"], "link": SITE_URL + a["path"],
             "image": f"/charts/{a['chart']}.png" if a.get("chart") else None}
            for a in articles if a["path"] not in known]


def record(state: dict, post: dict, today: str) -> None:
    state["last_post_day"] = today
    if post["kind"] == "queue":
        if post["id"].startswith("article:"):
            state.setdefault("articles_done", []).append(post["id"].removeprefix("article:"))
        else:
            state.setdefault("queue_done", []).append(post["id"])
    else:
        state.setdefault("cards", {})[post["id"]] = {"label": post["label"], "day": today,
                                                     "figure": post.get("figure", "")}
        days = state.setdefault("data_posts", {})
        for d in [d for d in days if d != today]:
            del days[d]
        days[today] = days.get(today, 0) + 1


def seed(state: dict, cards: list[dict], today: str) -> None:
    """Mark cards as already posted without posting them, so switching posting on is not a
    flood of old news. Run once (state "auto_since"): cards already known only get their
    figure filled in; cards not known yet are marked as posted today."""
    known = state.setdefault("cards", {})
    for c in cards:
        k = known.get(c["slug"])
        if k is None:
            known[c["slug"]] = {"label": label_key(c["label"]), "day": today, "figure": c.get("figure", "")}
        elif not k.get("figure") and k["label"] == label_key(c["label"]):
            k["figure"] = c.get("figure", "")
    state["auto_since"] = today


# ---------------------------------------------------------------------------
# Text for each platform

def graphemes(s: str) -> int:
    """Close enough to Bluesky's grapheme count for our plain Latin text and euro signs."""
    return sum(1 for ch in s if not unicodedata.combining(ch))


def x_len(s: str) -> int:
    """X counts a link as 23 characters and most other characters as one."""
    return len(re.sub(r"https?://\S+", "x" * 23, s))


def hashtags(p: dict) -> str:
    tags = []
    for t in BASE_TAGS + list(p.get("tags") or []):
        t = t if t.startswith("#") else "#" + t
        if t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    return " ".join(tags)


def text_full(p: dict, link: bool = True) -> str:
    parts = [" ".join(x for x in (p["lead"], p["more"]) if x)]
    if link and p["link"]:
        parts.append(f"Figures, chart and method: {p['link']}")
    parts.append(hashtags(p))
    return "\n\n".join(x for x in parts if x)


def text_instagram(p: dict) -> str:
    """Instagram does not make links in captions clickable, so it points to the bio."""
    body = " ".join(x for x in (p["lead"], p["more"]) if x)
    if p["link"]:
        body += "\n\nMore figures and the full method: link in bio."
    return f"{body}\n\n{hashtags(p)} #BulgariaInNumbers"[:2200]


def text_short(p: dict, limit: int, count, link: bool) -> str:
    """Lead (or headline), then hashtags and the link, dropping the second sentence or the
    tags when space is short."""
    tail = f"\n\n{p['link']}" if link and p["link"] else ""
    tags = f"\n\n{hashtags(p)}"
    full = " ".join(x for x in (p["lead"], p["more"]) if x)
    first = p["lead"].split(". ")[0].rstrip(".") + "."
    for s in (full + tags, p["lead"] + tags, first + tags, full, p["lead"]):
        if count(s + tail) <= limit:
            return s + tail
    sentences = p["lead"].split(". ")
    while len(sentences) > 1 and count(". ".join(sentences) + tail) > limit:
        sentences.pop()
    s = ". ".join(sentences)
    if not s.endswith("."):
        s += "."
    if count(s + tail) > limit:
        raise ValueError(f"{p['id']}: the lead sentence alone is too long for this platform")
    return s + tail


def texts(p: dict, x_links: bool) -> dict:
    return {
        "bluesky": text_short(p, 300, graphemes, link=True),
        "facebook": text_full(p),
        "instagram": text_instagram(p),
        # On X a post with a link costs about 13 times as much (Dec 2026), so automatic data
        # posts go without one; their card image shows the page address. Queued article posts
        # keep their link. Repository variable X_LINKS=on puts links back on data posts.
        "x": text_short(p, 280, x_len, link=x_links or p.get("kind") == "queue"),
    }


# ---------------------------------------------------------------------------
# HTTP helpers (standard library only, like the rest of the pipeline)

def http(method: str, url: str, data: bytes | None = None, headers: dict | None = None,
         timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{method} {url.split('?')[0]} -> {exc.code}: "
                           f"{exc.read()[:500].decode('utf-8', 'replace')}") from None
    return json.loads(body) if body else {}


def post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    return http("POST", url, json.dumps(payload).encode(),
                {"Content-Type": "application/json", **(headers or {})})


def post_form(url: str, fields: dict) -> dict:
    return http("POST", url, urllib.parse.urlencode(fields).encode(),
                {"Content-Type": "application/x-www-form-urlencoded"})


def reachable(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def image_url(p: dict) -> str | None:
    if not p.get("image"):
        return None
    return p["image"] if p["image"].startswith("http") else SITE_URL + p["image"]


def image_bytes(p: dict) -> bytes | None:
    """Read the card from the build when it is there, otherwise fetch it from the site."""
    if not p.get("image"):
        return None
    if not p["image"].startswith("http"):
        local = SITE_DIR / p["image"].lstrip("/")
        if local.exists():
            return local.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(image_url(p), headers={"User-Agent": UA}),
                                timeout=60) as r:
        return r.read()


# ---------------------------------------------------------------------------
# Platforms. Each returns the address or id of the new post.

def to_bluesky(p: dict, text: str, env: dict) -> str:
    host = "https://bsky.social/xrpc"
    sess = post_json(f"{host}/com.atproto.server.createSession",
                     {"identifier": env["BSKY_HANDLE"], "password": env["BSKY_APP_PASSWORD"]})
    auth = {"Authorization": f"Bearer {sess['accessJwt']}"}
    record = {"$type": "app.bsky.feed.post", "text": text,
              "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
              "langs": ["en"]}
    if p["link"] and p["link"] in text:  # Bluesky needs the link marked by byte position
        start = text.encode().index(p["link"].encode())
        record["facets"] = [{"index": {"byteStart": start, "byteEnd": start + len(p["link"].encode())},
                             "features": [{"$type": "app.bsky.richtext.facet#link", "uri": p["link"]}]}]
    img = image_bytes(p)
    if img:
        blob = http("POST", f"{host}/com.atproto.repo.uploadBlob", img,
                    {**auth, "Content-Type": "image/png"})["blob"]
        record["embed"] = {"$type": "app.bsky.embed.images", "images": [
            {"alt": p["alt"], "image": blob}]}
    res = post_json(f"{host}/com.atproto.repo.createRecord",
                    {"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record}, auth)
    return res["uri"]


def to_facebook(p: dict, text: str, env: dict) -> str:
    page, token = env["META_PAGE_ID"], env["META_PAGE_TOKEN"]
    if image_url(p):
        res = post_form(f"{GRAPH}/{page}/photos",
                        {"url": image_url(p), "caption": text, "access_token": token})
        return res.get("post_id") or res["id"]
    return post_form(f"{GRAPH}/{page}/feed",
                     {"message": text, "link": p["link"], "access_token": token})["id"]


def to_instagram(p: dict, text: str, env: dict) -> str:
    if not image_url(p):
        raise RuntimeError("Instagram needs an image")
    ig, token = env["IG_USER_ID"], env["META_PAGE_TOKEN"]
    box = post_form(f"{GRAPH}/{ig}/media", {"image_url": image_url(p), "caption": text,
                                            "alt_text": p["alt"], "access_token": token})["id"]
    for wait in (3, 5, 10, 20, 30):  # Instagram fetches the image before it can publish
        status = http("GET", f"{GRAPH}/{box}?fields=status_code&access_token={token}")
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram could not process the image: {status}")
        time.sleep(wait)
    return post_form(f"{GRAPH}/{ig}/media_publish", {"creation_id": box, "access_token": token})["id"]


# X allows only OAuth 2.0 for apps made since December 2026. Its access tokens last two hours
# and every refresh token works once, so the newest refresh token is kept on the web host,
# outside public_html (X_TOKEN_FILE, reached with the deploy's FTP login). It gets there from
# the Connect X page (site_static/x-connect/, the only way to get image permission), or from
# the optional X_REFRESH_TOKEN secret (a console token, text and link posts only); a new value
# in that secret starts over from it, unless the Connect X page was used.
X_TOKEN_FILE = "social-data/x-token.json"


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:16]


class FtpStore:
    """A small JSON file in the FTP home folder, beside public_html, never served."""

    def __init__(self, env: dict, path: str = X_TOKEN_FILE):
        self.env, self.path = env, path

    def _ftp(self):
        import ftplib
        ftp = ftplib.FTP_TLS(timeout=60)
        ftp.connect(self.env["FTP_HOST"], 21)
        ftp.login(self.env["FTP_USER"], self.env["FTP_PASSWORD"])
        ftp.prot_p()
        return ftp

    def load(self) -> dict:
        import ftplib
        import io
        ftp, buf = self._ftp(), io.BytesIO()
        try:
            ftp.retrbinary(f"RETR {self.path}", buf.write)
            return json.loads(buf.getvalue() or b"{}")
        except (ftplib.error_perm, json.JSONDecodeError):
            return {}
        finally:
            ftp.quit()

    def save(self, data: dict) -> None:
        import ftplib
        import io
        ftp = self._ftp()
        try:
            try:
                ftp.mkd(self.path.rsplit("/", 1)[0])
            except ftplib.error_perm:
                pass  # already there
            ftp.storbinary(f"STOR {self.path}.new", io.BytesIO(json.dumps(data).encode()))
            ftp.rename(f"{self.path}.new", self.path)
        finally:
            ftp.quit()


def x_access_token(env: dict, store, now: float | None = None, refresh=None) -> str:
    """Return a working X access token, refreshing (and saving the new refresh token) if needed."""
    now = time.time() if now is None else now
    saved = store.load()
    if saved.get("seed") != "connect" and env.get("X_REFRESH_TOKEN"):
        # Tokens from the Connect X page win. Otherwise a new value in the secret starts over.
        seed = fingerprint(env["X_REFRESH_TOKEN"])
        if saved.get("seed") != seed:
            saved = {"seed": seed, "refresh_token": env["X_REFRESH_TOKEN"]}
    if not saved.get("refresh_token"):
        raise RuntimeError("no X token yet: open https://bulgariainnumbers.eu/x-connect/ once")
    if saved.get("access_token") and saved.get("expires_at", 0) > now + 120:
        return saved["access_token"]
    got = (refresh or x_refresh)(env, saved["refresh_token"])
    if "scope" in got:
        print(f"X token scopes: {got['scope']}")  # posting with an image needs media.write
    saved.update(access_token=got["access_token"], expires_at=now + int(got.get("expires_in", 7200)),
                 refresh_token=got.get("refresh_token", saved["refresh_token"]))
    store.save(saved)  # straight away: the old refresh token no longer works
    return saved["access_token"]


def x_refresh(env: dict, refresh_token: str) -> dict:
    basic = base64.b64encode(f"{env['X_CLIENT_ID']}:{env['X_CLIENT_SECRET']}".encode()).decode()
    return http("POST", "https://api.x.com/2/oauth2/token",
                urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh_token,
                                        "client_id": env["X_CLIENT_ID"]}).encode(),
                {"Content-Type": "application/x-www-form-urlencoded",
                 "Authorization": f"Basic {basic}"})


def to_x(p: dict, text: str, env: dict) -> str:
    auth = {"Authorization": f"Bearer {x_access_token(env, FtpStore(env))}"}
    payload: dict = {"text": text}
    img = image_bytes(p)
    media = None
    if img:  # needs the media.write scope, which X's console tokens do not offer
        try:
            media = post_json("https://api.x.com/2/media/upload",
                              {"media": base64.b64encode(img).decode(), "media_category": "tweet_image"},
                              auth)["data"]["id"]
        except RuntimeError as exc:
            # Without the image, post the link instead: X shows the page's preview card, which
            # carries the chart. A post with a link costs more ($0.20 instead of $0.015).
            print(f"::warning::X refused the image, posting text and link instead: {exc}")
            if p["link"]:
                payload["text"] = text_short(p, 280, x_len, link=True)
    if media:
        if p["alt"]:
            try:  # alt text is a courtesy; the post still goes out without it
                post_json("https://api.x.com/2/media/metadata",
                          {"id": media, "metadata": {"alt_text": {"text": p["alt"][:1000]}}}, auth)
            except RuntimeError as exc:
                print(f"::warning::X alt text not set: {exc}")
        payload["media"] = {"media_ids": [media]}
    return post_json("https://api.x.com/2/tweets", payload, auth)["data"]["id"]


SENDERS = {
    "bluesky": (to_bluesky, ["BSKY_HANDLE", "BSKY_APP_PASSWORD"]),
    "facebook": (to_facebook, ["META_PAGE_ID", "META_PAGE_TOKEN"]),
    "instagram": (to_instagram, ["IG_USER_ID", "META_PAGE_TOKEN"]),
    "x": (to_x, ["X_CLIENT_ID", "X_CLIENT_SECRET", "FTP_HOST", "FTP_USER", "FTP_PASSWORD"]),
}


# ---------------------------------------------------------------------------

def check_x() -> int:
    """Sign in to X without posting: refresh the token (saving the new one) and read the account."""
    env = os.environ
    missing = [k for k in SENDERS["x"][1] if not env.get(k)]
    if missing:
        print(f"Missing secrets: {', '.join(missing)}")
        return 1
    saved = FtpStore(env).load()
    print(f"Stored X token: from {'Connect X page' if saved.get('seed') == 'connect' else 'secret' if saved else 'nowhere'}"
          f", scopes: {saved.get('scope', 'not recorded')}, connected: {saved.get('connected_at', '-')}")
    try:
        token = x_access_token(env, FtpStore(env))
        me = http("GET", "https://api.x.com/2/users/me", headers={"Authorization": f"Bearer {token}"})
    except Exception as exc:
        print(f"X check FAILED: {exc}")
        return 1
    print(f"X check passed: signed in as @{me['data']['username']}")
    tests = [("card", {"image": "/charts/inflation.png"})]
    tests += [(q["id"], q) for q in load_json(QUEUE, []) if q.get("image")][:2]
    for name, item in tests:  # upload only; an image never attached to a post is discarded by X
        try:
            img = image_bytes(item)
            media = post_json("https://api.x.com/2/media/upload",
                              {"media": base64.b64encode(img).decode(), "media_category": "tweet_image"},
                              {"Authorization": f"Bearer {token}"})["data"]["id"]
            print(f"X image upload works for {name} ({len(img)} bytes, media id {media})")
        except Exception as exc:
            print(f"X image upload refused for {name}: {exc}")
    return 0


def graph_url(p: dict) -> str:
    """The chart picture of the post's page (its link preview image), for adding to the post by
    hand: an X link can fill in text only. Falls back to the post's own image."""
    path = p.get("link", "").replace(SITE_URL, "").split("#")[0].strip("/")
    page = SITE_DIR / path / "index.html"
    m = re.search(r'property="og:image" content="([^"]+)"', page.read_text(encoding="utf-8")) \
        if path and page.exists() else None
    return m.group(1) if m else (image_url(p) or "")


def save_x_draft(p: dict, today: str) -> None:
    """Keep a ready X post, with its link (free when posted by hand) and its graph, for the
    next release email."""
    drafts = load_json(X_DRAFTS, [])
    drafts.append({"id": f"{p['id'].strip('/')}-{today}", "day": today,
                   "text": text_short(p, 280, x_len, link=True),
                   "graph": graph_url(p)})
    X_DRAFTS.parent.mkdir(parents=True, exist_ok=True)
    X_DRAFTS.write_text(json.dumps(drafts[-KEEP_DRAFTS:], indent=1, ensure_ascii=False) + "\n")


def due_posts(cards: list[dict], queue: list[dict], state: dict, today: str):
    """Yield everything due now, one by one. The caller records each post that went out; one
    that was held is not offered again on this run."""
    tried: set[str] = set()
    while True:
        posts = pick([c for c in cards if c["slug"] not in tried],
                     [q for q in queue if q["id"] not in tried], state, today)
        if not posts:
            return
        tried.add(posts[0]["id"])
        yield posts[0]


def main() -> int:
    if "--check-x" in sys.argv:
        return check_x()
    mode = os.environ.get("SOCIAL_POSTING", "dry").strip().lower() or "dry"
    drafting = os.environ.get("X_DRAFTS", "").strip().lower() == "on"
    live = mode == "on" or drafting
    if mode == "off" and not drafting:
        print("Social posting is off.")
        return 0
    today = os.environ.get("SOCIAL_TODAY") or datetime.now(timezone.utc).date().isoformat()
    cards = load_json(CARDS, [])
    queue = load_json(QUEUE, [])
    state = load_json(STATE, {})
    queue = queue + article_items(load_json(ARTICLES, []), queue, state, today)
    if not cards:
        print("No private/social/cards.json, so no data cards to post.")
    if "auto_since" not in state and cards:
        seed(state, cards, today)
        print(f"First automatic run: marked {len(cards)} current cards as already posted.")
        if live:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps(state, indent=1) + "\n")
    env = os.environ
    x_links = env.get("X_LINKS", "").lower() in ("1", "true", "yes", "on")
    failed, found = [], False
    for p in due_posts(cards, queue, state, today):
        found = True
        if p["kind"] == "card":
            p["image"] = graph_url(p) or None
        words = texts(p, x_links)
        print(f"\n=== {p['kind']} post: {p['id']} (image {image_url(p) or 'none'}) ===")
        missing = [u for u in (p["link"], image_url(p)) if live and u and not reachable(u)]
        if missing:  # e.g. the article is not published yet: hold the post, try again next run
            print(f"::warning::Not posting {p['id']} yet, these addresses do not load: {', '.join(missing)}")
            failed.append(f"{p['id']}: not live yet")
            continue
        sent = 0
        for name in p["platforms"]:
            send, keys = SENDERS[name]
            ready = all(env.get(k) for k in keys)
            print(f"\n--- {name} ({'ready' if ready else 'no keys'}) ---\n{words[name]}")
            if name == "x" and drafting and not ready:
                save_x_draft(p, today)
                print("saved for the release email")
                sent += 1
                continue
            if mode != "on" or not ready:
                continue
            try:
                print(f"posted: {send(p, words[name], env)}")
                sent += 1
            except Exception as exc:  # one platform failing must not stop the others
                failed.append(f"{name}: {exc}")
                print(f"FAILED {name}: {exc}")
        if live and sent:  # a post that went nowhere is tried again next time
            record(state, p, today)
    if not found:
        print("Nothing new to post today.")
        return 0
    if live:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1) + "\n")
    else:
        print(f"\nMode is '{mode}', so nothing was posted.")
    for f in failed:
        print(f"::warning::Social post failed on {f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
