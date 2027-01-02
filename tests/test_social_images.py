"""Square social images: every page and article gets three, and the words match the figures."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import analysis  # noqa: E402
import build_site  # noqa: E402
import embed  # noqa: E402
import social_captions as captions  # noqa: E402
import social_images as si  # noqa: E402


def rows(*pairs):
    return [(n, v, f"{abs(v) * 10:.1f}") for n, v in pairs]


class WordsTest(unittest.TestCase):
    def test_place_counts_from_the_nearer_end(self):
        r = rows(("A", 9), ("B", 7), ("Bulgaria", 6), ("C", 2), ("D", 1), ("E", 0.5))
        self.assertEqual(si.place(r, 2, False, "in the EU"), "Third highest in the EU")
        self.assertEqual(si.place(r, 4, False, "in the EU"), "Second lowest in the EU")
        self.assertEqual(si.place(r[::-1], 3, False, "in the EU"), "Third highest in the EU")

    def test_place_names_ties(self):
        r = rows(("A", 9), ("Bulgaria", 6), ("B", 6), ("C", 2), ("D", 1), ("E", 0.5))
        self.assertEqual(si.place(r, 1, False, "in the EU"), "Joint second highest in the EU")

    def test_same_printed_value_with_a_longer_bar_is_higher(self):
        r = [("A", 34, "100.0"), ("Bulgaria", 34, "99.1"), ("B", 20, "60.0"), ("C", 9, "20.0")]
        self.assertEqual(si.place(r, 1, False, "in the EU"), "Second highest in the EU")

    def test_changes_are_rises_and_falls(self):
        r = rows(("A", 5), ("B", 2), ("C", -1), ("Bulgaria", -7))
        self.assertEqual(si.place(r, 3, True, "in the EU"), "Biggest fall in the EU")
        self.assertEqual(si.place(r, 0, True, "in the EU"), "Biggest rise in the EU")

    def test_records(self):
        pts = [(str(2000 + i), v, f"{v}%") for i, v in enumerate([9, 3, 4, 5, 4, 3, 4, 5, 4, 8])]
        self.assertEqual(si.trend_words(pts, None, False), "Highest since 2000")
        pts[0] = ("2000", 1, "1%")
        self.assertEqual(si.trend_words(pts, None, False), "Highest since at least 2000")
        self.assertEqual(si.trend_words(pts, ("EU", 3, "3%"), False), "Above the EU’s 3%")
        self.assertEqual(si.trend_words(pts[:3], None, False), "Up from 1% in 2000")

    def test_running_totals_get_no_record(self):
        pts = [(f"End of {m}", i, str(i)) for i, m in enumerate(si.MONTHS, 1)]
        self.assertEqual(si.trend_words(pts, ("2025", 9, "9"), False), "2025: 9")

    def test_numbers(self):
        for text, v in (("−€9.2 bn", -9.2), ("€16,201", 16201), ("11.4c", 11.4), ("+34.7%", 34.7), ("-0.5%", -.5)):
            self.assertEqual(si.number(text), v)

    def test_titles_lose_only_the_range(self):
        self.assertEqual(si.short_title("Births, aged 20 to 34, 2015 to 2025, 2015 = 100"), "Births, aged 20 to 34, 2015 = 100")
        self.assertEqual(si.short_title("Average wage, euros, Jan to Mar 2020 to Jul to Sep 2026"), "Average wage, euros")
        self.assertEqual(si.short_title("Population of Bulgaria on January 1, 1960 to 2026"), "Population of Bulgaria")


# New data must never stop the daily update because of a picture: on scheduled runs the image step
# itself leaves out what it cannot draw and flags the run.
@unittest.skipIf(os.environ.get("GITHUB_EVENT_NAME") == "schedule", "checked when code changes")
class EveryPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        embed.CHARTS.clear()  # other tests register made-up charts
        build_site.main()
        cls.pages, cls.failed = si.plan()

    def test_every_visual_can_be_drawn(self):
        self.assertEqual(self.failed, [])
        drawn = {p["slug"] for ps in self.pages.values() for p in ps}
        self.assertEqual(set(embed.CHARTS) - drawn, set())

    def test_three_images_for_every_page_and_article(self):
        for path in {c["page"] for c in embed.CHARTS.values()}:
            self.assertGreaterEqual(len(self.pages[path]), si.MIN_IMAGES, path)
        self.assertEqual(sum(p.startswith("/articles/") for p in self.pages), len(analysis.ARTICLES))

    def test_waiting_articles_get_pictures_but_stay_off_the_site(self):
        early, failed = si.waiting_articles()
        self.assertEqual(failed, [])
        self.assertEqual(len(early), sum(m not in analysis.ARTICLES for m in analysis.SCHEDULED))
        for path, ps in early.items():
            self.assertGreaterEqual(len(ps), 2, path)
            self.assertFalse((si.SITE_DIR / path.strip("/")).exists(), path)

    def test_posters_carry_the_site_and_the_source_without_a_logo(self):
        for ps in self.pages.values():
            for p in ps:
                html = si.poster(p)
                self.assertIn("bulgariainnumbers.eu", html)
                self.assertNotIn("<img", html)
                self.assertNotIn("—", html + si.caption([p], ps))
                if p["kind"] != "article":
                    self.assertTrue(p["source"], p["slug"])

    def test_no_poster_leads_with_an_index_number(self):
        for ps in self.pages.values():
            for p in ps:
                self.assertNotRegex(p["title"], r"= 100\b", p["slug"])


class SimpleTest(unittest.TestCase):
    def test_index_numbers_become_plain_ones(self):
        self.assertEqual(si.compared_with("Births, 2015 = 100", ""), "2015")
        self.assertEqual(si.compared_with("Births in Bulgaria", ""), "")
        self.assertEqual([si.plain("76", "2015"), si.plain("212", "Q2 2020"), si.plain("100", "2015")], ["−24%", "+112%", "0%"])
        self.assertEqual(si.plain("70", "EU"), "70%")

    def test_years_come_in_even_steps(self):
        years = [(x * 20.0, str(2000 + x)) for x in range(26)]
        shown = [int(t) for _x, t in si.even_ticks(years, 0, 500)]
        self.assertEqual(shown[-1], 2025)
        self.assertEqual(len({b - a for a, b in zip(shown, shown[1:])}), 1)

    def test_captions_add_facts_and_do_not_repeat(self):
        page = """<article><h1>Smoking</h1><p>Text on top.</p><h2>Smoking</h2>
        <p>In 2023, 37% of people in Bulgaria smoked, against 24% across the EU. That was the highest of the 27 EU countries.
        Among men the share was 49% and among women 27%.</p><a href="/charts/smoking-eu.png">Save</a>
        <details><p>Paste this code 640 into your page.</p></details></article>"""
        got = captions.write(si.Tree(page).root, ["smoking-eu"], "Smoking, 2023 37% Highest in the EU EU 24%")
        self.assertEqual(got, "Among men the share was 49% and among women 27%.")

    def test_a_sentence_never_loses_what_it_leans_on(self):
        got = captions.trim(["Air caused 104 deaths per 100,000.", "That comes to 6,729 deaths."], {"104"})
        self.assertEqual(got, "Air caused 104 deaths per 100,000. That comes to 6,729 deaths.")


class TotalTest(unittest.TestCase):
    def test_eu_money_columns_add_up_to_the_headline(self):
        import page_eu_money as m
        v, years, _ = m.load()
        svg = si.TOTALS["eu-money-headline"]()
        self.assertEqual(svg.count("<rect"), len(years))
        self.assertIn(f">€{m.totals(v, years)['received'] / 1000:.1f}bn<", svg)


if __name__ == "__main__":
    unittest.main()
