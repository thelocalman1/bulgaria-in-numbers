"""Auto-posting: picks one new post a day, fits each platform, signs X requests correctly."""
import sys
import unittest
from pathlib import Path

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

    def test_queue_first_and_one_post_a_day(self):
        cards = [dict(c, label=c["label"] + " new") for c in self.cards]
        queue = [{"id": "launch", "date": "2026-12-15", "text": "Hello.", "image": None}]
        posts = sp.pick(cards, queue, self.state, "2026-12-15")
        self.assertEqual(posts[0]["id"], "launch")
        sp.record(self.state, posts[0], "2026-12-15")
        self.assertEqual(sp.pick(cards, queue, self.state, "2026-12-15"), [])
        self.assertNotEqual(sp.pick(cards, queue, self.state, "2026-12-16")[0]["id"], "launch")

    def test_future_queue_item_waits(self):
        queue = [{"id": "later", "date": "2027-01-01", "text": "Hi."}]
        self.assertEqual(sp.pick(self.cards, queue, self.state, "2026-12-20"), [])


class TextTest(unittest.TestCase):
    def test_every_card_fits_every_platform_and_keeps_its_source(self):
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
                        self.assertIn("Source: ", text, name)
                        self.assertNotIn("—", text)
                    self.assertIn(p["link"], t["facebook"])
                    self.assertIn(p["link"], t["bluesky"])
                    self.assertEqual(p["link"] in t["x"], links)
                    self.assertNotIn("http", t["instagram"])


class OAuthTest(unittest.TestCase):
    def test_signature_matches_the_published_example(self):
        # The worked example from X's "Creating a signature" documentation.
        env = {"X_API_KEY": "xvz1evFS4wEEPTGEFPHBog",
               "X_API_SECRET": "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
               "X_ACCESS_TOKEN": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
               "X_ACCESS_SECRET": "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE"}
        h = sp.oauth1_header("POST", "https://api.twitter.com/1.1/statuses/update.json?include_entities=true",
                             env, {"status": "Hello Ladies + Gentlemen, a signed OAuth request!"},
                             nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", stamp="1318622958")
        self.assertIn('oauth_signature="hCtSmYh%2BiHYCEqBWrE7C7hYmtUk%3D"', h)


if __name__ == "__main__":
    unittest.main()
