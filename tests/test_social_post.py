"""Auto-posting: picks one new post a day, fits each platform, signs X requests correctly."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import social_cards as sc  # noqa: E402
import social_post as sp  # noqa: E402


def manifest():
    return [sc.manifest_entry(c) for c in (fn() for fn in sc.CARDS) if c]


class PickTest(unittest.TestCase):
    def setUp(self):
        self.cards = manifest()
        self.state = {}
        sp.seed(self.state, self.cards, "2026-12-01")

    def test_nothing_after_seeding(self):
        self.assertEqual(sp.pick(self.cards, [], self.state, "2026-12-02"), [])

    def test_new_release_is_posted_once(self):
        cards = [dict(c) for c in self.cards]
        cards[0]["label"] = "Annual inflation, December 2026"
        posts = sp.pick(cards, [], self.state, "2026-12-30")
        self.assertEqual([p["id"] for p in posts], [cards[0]["slug"]])
        sp.record(self.state, posts[0], "2026-12-30")
        self.assertEqual(sp.pick(cards, [], self.state, "2026-12-31"), [])

    def test_flash_turning_final_is_not_new(self):
        cards = [dict(c) for c in self.cards]
        cards[0]["label"] = sp.label_key(cards[0]["label"]) + ", provisional"
        self.assertEqual(sp.pick(cards, [], self.state, "2026-12-30"), [])
        cards[0]["label"] = sp.label_key(cards[0]["label"])
        self.assertEqual(sp.pick(cards, [], self.state, "2026-12-30"), [])

    def test_minimum_gap_between_posts_of_one_card(self):
        cards = [c for c in self.cards if c["slug"] == "fuel-prices"]
        if not cards:
            self.skipTest("no fuel card in the fixture")
        cards = [dict(cards[0], label="Average price, week of December 14, 2026")]
        self.assertEqual(sp.pick(cards, [], self.state, "2026-12-08"), [])
        self.assertEqual(len(sp.pick(cards, [], self.state, "2026-12-15")), 1)

    def test_queue_first_then_data_cards_up_to_the_daily_cap(self):
        cards = [dict(c, label=c["label"] + " new") for c in self.cards]
        queue = [{"id": "launch", "date": "2026-12-15", "text": "Hello.", "image": None}]
        posts = sp.pick(cards, queue, self.state, "2026-12-30")
        self.assertEqual(posts[0]["id"], "launch")
        sp.record(self.state, posts[0], "2026-12-30")
        sent = []
        for _ in range(sp.MAX_DATA_POSTS_PER_DAY + 2):
            posts = sp.pick(cards, queue, self.state, "2026-12-30")
            if not posts:
                break
            self.assertNotEqual(posts[0]["id"], "launch")
            sp.record(self.state, posts[0], "2026-12-30")
            sent.append(posts[0]["id"])
        self.assertEqual(len(sent), sp.MAX_DATA_POSTS_PER_DAY)
        self.assertEqual(len(set(sent)), len(sent))
        self.assertEqual(len(sp.pick(cards, queue, self.state, "2026-12-31")), 1)

    def test_new_page_is_posted(self):
        new = dict(self.cards[0], slug="new-topic", label="Something, 2026")
        posts = sp.pick(self.cards + [new], [], self.state, "2026-12-02")
        self.assertEqual(posts[0]["id"], "new-topic")
        self.assertTrue(posts[0]["lead"].startswith("New page: "))

    def test_revision_is_posted_once(self):
        c = next(c for c in self.cards if c["slug"] not in sp.NO_REVISIONS)
        cards = [dict(x) for x in self.cards]
        i = cards.index(c)
        cards[i]["figure"] = "999"
        posts = sp.pick(cards, [], self.state, "2026-12-02")
        self.assertEqual(posts[0]["why"], "revised")
        self.assertIn(f"from {c['figure']} to 999", posts[0]["lead"])
        sp.record(self.state, posts[0], "2026-12-02")
        self.assertEqual(sp.pick(cards, [], self.state, "2026-12-03"), [])

    def test_seed_fills_figures_of_known_cards_without_posting(self):
        state = {"cards": {c["slug"]: {"label": sp.label_key(c["label"]), "day": "2026-12-01"}
                           for c in self.cards}}
        sp.seed(state, self.cards, "2026-12-17")
        self.assertEqual(sp.pick(self.cards, [], state, "2026-12-17"), [])

    def test_future_queue_item_waits(self):
        queue = [{"id": "later", "date": "2027-01-01", "text": "Hi."}]
        self.assertEqual(sp.pick(self.cards, queue, self.state, "2026-12-20"), [])


class XDraftTest(unittest.TestCase):
    def test_drafts_are_saved_for_the_email_and_nothing_is_sent(self):
        cards = manifest()
        state = {}
        sp.seed(state, cards, "2026-12-01")
        cards = [dict(c, label=c["label"] + " new") for c in cards]
        queue = [{"id": "art", "date": "2026-12-22", "title": "A headline", "link": sp.SITE_URL + "/a/"},
                 {"id": "art2", "date": "2026-12-22", "title": "Not live", "link": sp.SITE_URL + "/b/"}]

        def no_send(*a):
            raise AssertionError("nothing may be sent")

        with tempfile.TemporaryDirectory() as d:
            files = {n: Path(d) / f"{n}.json" for n in ("CARDS", "QUEUE", "STATE", "X_DRAFTS", "ARTICLES")}
            for n, v in (("CARDS", cards), ("QUEUE", queue), ("STATE", state), ("ARTICLES", [])):
                files[n].write_text(json.dumps(v))
            env = {"SOCIAL_POSTING": "on", "X_DRAFTS": "on", "SOCIAL_TODAY": "2026-12-30"}
            with mock.patch.multiple(sp, http=no_send, reachable=lambda u: not u.endswith("/b/"), **files), \
                    mock.patch.dict("os.environ", env, clear=True):
                sp.main()
                drafts = json.loads(files["X_DRAFTS"].read_text())
                # The article that is live, then data posts up to the daily cap, all with links.
                self.assertEqual(drafts[0]["id"], "art-2026-12-30")
                self.assertEqual(len(drafts), 1 + sp.MAX_DATA_POSTS_PER_DAY)
                for x in drafts:
                    self.assertIn(sp.SITE_URL, x["text"])
                    self.assertLessEqual(sp.x_len(x["text"]), 280)
                # A new article nobody queued is drafted once by itself.
                state = json.loads(files["STATE"].read_text())
                self.assertEqual(state["articles_done"], [])
                files["ARTICLES"].write_text(json.dumps([{"path": "/articles/z/", "title": "New one", "chart": ""}]))
                sp.main()
                drafts = json.loads(files["X_DRAFTS"].read_text())
                self.assertTrue(drafts[-1]["text"].startswith("New one\n\n#Bulgaria"))
                sp.main()  # a second run the same day adds nothing
                self.assertEqual(json.loads(files["X_DRAFTS"].read_text()), drafts)
                self.assertNotIn("art2", json.loads(files["STATE"].read_text())["queue_done"])


class MovedArticlesTest(unittest.TestCase):
    def test_articles_announced_at_their_old_address_are_not_announced_again(self):
        state = {"articles_done": ["/analysis/a/"]}
        queue = [{"id": "b", "link": sp.SITE_URL + "/analysis/b/"}]
        arts = [{"path": f"/articles/{x}/", "title": x} for x in "abc"]
        self.assertEqual([i["id"] for i in sp.article_items(arts, queue, state, "2026-12-29")],
                         ["article:/articles/c/"])


class TextTest(unittest.TestCase):
    def test_every_card_fits_every_platform_with_hashtags_and_no_source_line(self):
        for c in manifest():
            p = {"id": c["slug"], "lead": c["post"][0], "more": " ".join(c["post"][1:]),
                 "source": c["source"], "link": sp.SITE_URL + c["path"]}
            for links in (False, True):
                t = sp.texts(p, links)
                with self.subTest(card=c["slug"], x_links=links):
                    self.assertLessEqual(sp.graphemes(t["bluesky"]), 300)
                    self.assertLessEqual(sp.x_len(t["x"]), 280)
                    self.assertLessEqual(len(t["instagram"]), 2200)
                    for name, text in t.items():
                        self.assertNotIn("Source:", text, name)
                        self.assertIn("#Bulgaria", text, name)
                        self.assertNotIn("—", text)
                    self.assertIn(p["link"], t["facebook"])
                    self.assertIn(p["link"], t["bluesky"])
                    self.assertEqual(p["link"] in t["x"], links)
                    self.assertIn(p["link"], sp.texts(dict(p, kind="queue"), links)["x"])
                    self.assertNotIn("http", t["instagram"])


class QueueTextTest(unittest.TestCase):
    def test_article_post_leads_with_its_title_and_tags(self):
        queue = [{"id": "a", "date": "2026-12-14", "title": "Explosions at Bulgarian plants",
                  "text": "127 people died.", "source": "Eurostat", "hashtags": ["#Explosions"],
                  "link": sp.SITE_URL + "/articles/x/"}]
        # A queued post still goes out on a day a post already went out.
        p = sp.pick([], queue, {"last_post_day": "2026-12-14"}, "2026-12-14")[0]
        x = sp.texts(p, False)["x"]
        self.assertTrue(x.startswith("Explosions at Bulgarian plants\n\n#Bulgaria #Explosions"))
        self.assertNotIn("127", x)
        self.assertNotIn("Source", x)
        self.assertTrue(x.endswith(p["link"]))


class XTokenTest(unittest.TestCase):
    class Store:
        def __init__(self, data=None):
            self.data, self.saves = data or {}, 0

        def load(self):
            return dict(self.data)

        def save(self, data):
            self.data, self.saves = dict(data), self.saves + 1

    def refresher(self, calls):
        def refresh(env, token):
            calls.append(token)
            return {"access_token": f"A{len(calls)}", "refresh_token": f"R{len(calls)}", "expires_in": 7200}
        return refresh

    def test_rotation_is_saved_and_reused(self):
        env, store, calls = {"X_REFRESH_TOKEN": "R0"}, self.Store(), []
        self.assertEqual(sp.x_access_token(env, store, 1000, self.refresher(calls)), "A1")
        self.assertEqual(store.data["refresh_token"], "R1")
        # Still valid an hour later: no refresh.
        self.assertEqual(sp.x_access_token(env, store, 4600, self.refresher(calls)), "A1")
        # Next day: refreshes with the saved token, not the original secret.
        self.assertEqual(sp.x_access_token(env, store, 90000, self.refresher(calls)), "A2")
        self.assertEqual(calls, ["R0", "R1"])

    def test_new_secret_starts_over(self):
        store, calls = self.Store(), []
        sp.x_access_token({"X_REFRESH_TOKEN": "R0"}, store, 1000, self.refresher(calls))
        sp.x_access_token({"X_REFRESH_TOKEN": "NEW"}, store, 1100, self.refresher(calls))
        self.assertEqual(calls, ["R0", "NEW"])

    def test_connect_page_token_wins_over_the_secret(self):
        store, calls = self.Store({"seed": "connect", "refresh_token": "C0", "expires_at": 0}), []
        sp.x_access_token({"X_REFRESH_TOKEN": "R0"}, store, 1000, self.refresher(calls))
        self.assertEqual(calls, ["C0"])
        self.assertEqual(store.data["seed"], "connect")

    def test_no_token_at_all_says_what_to_do(self):
        with self.assertRaisesRegex(RuntimeError, "x-connect"):
            sp.x_access_token({}, self.Store(), 1000, self.refresher([]))

    def test_refused_image_falls_back_to_link(self):
        sent = []

        def fake_post(url, payload, headers=None):
            if url.endswith("/media/upload"):
                raise RuntimeError("403 missing media.write")
            sent.append(payload)
            return {"data": {"id": "1"}}

        p = {"id": "inflation", "lead": "Prices rose 6.0%.", "more": "", "source": "Eurostat",
             "link": sp.SITE_URL + "/inflation/", "image": "https://x/y.png", "alt": ""}
        saved = (sp.post_json, sp.image_bytes, sp.x_access_token)
        sp.post_json, sp.image_bytes, sp.x_access_token = fake_post, lambda p: b"png", lambda e, s: "T"
        try:
            sp.to_x(p, "Prices rose 6.0%.", {"FTP_HOST": "h", "FTP_USER": "u", "FTP_PASSWORD": "p"})
        finally:
            sp.post_json, sp.image_bytes, sp.x_access_token = saved
        self.assertNotIn("media", sent[0])
        self.assertIn(p["link"], sent[0]["text"])


if __name__ == "__main__":
    unittest.main()
