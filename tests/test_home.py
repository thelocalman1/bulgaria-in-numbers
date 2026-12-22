import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import home  # noqa: E402

SRC = {"label": "Eurostat, dataset x", "url": "https://example.org/x", "retrieved": "2026-12-12"}
SUMMARIES = {
    "inflation": {"value": 6.0, "period": "2026-11", "flash": True, "lead": "A.",
                  "paras": ["Prices one.", "Prices two.", "Prices three.", "Prices four."], "source": SRC},
    "unemployment": {"value": 3.4, "period": "2026-10", "lead": "U.", "paras": ["Jobs one."], "source": SRC},
    "average-wage": {"value": 1438, "period": "2026Q3", "lead": "W.", "paras": ["Pay one.", "Pay two."],
                     "source": SRC},
    "basket": {"value": 45.67, "date": "2026-12-11", "n": 17, "lead": "B.",
               "paras": ["Buying the 17 everyday foods below, from bread."], "source": SRC},
}


def fake_page(title, description, path, body):
    return body


def fmt_date(iso):
    return iso


class Config(unittest.TestCase):
    def test_repository_file_is_valid(self):
        cfg = home.read_config()
        self.assertIn(cfg["question"], home.QUESTIONS)

    def test_parse(self):
        cfg = home.read_config("# note\nquestion: Prices\nquestion_text:\nnumbers: inflation, gdp ,petrol\n")
        self.assertEqual(cfg, {"question": "prices", "question_text": ""})

    def test_unknown_question(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: rent\nnumbers: inflation, gdp, petrol")

    def test_custom_wording_must_be_a_question(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: prices\nquestion_text: Prices now\nnumbers: inflation, gdp, petrol")

    def test_every_question_is_in_the_file_notes(self):
        text = home.CONFIG.read_text()
        for k, q in home.QUESTIONS.items():
            self.assertIn(f"{k}:", text)
            self.assertIn(q["q"], text)


class Build(unittest.TestCase):
    def build(self, **cfg):
        c = {"question": "prices", "question_text": ""}
        c.update(cfg)
        return home.build(fake_page, fmt_date, SUMMARIES, c, date(2026, 12, 12))

    def test_question_answer_and_source(self):
        h = self.build()
        self.assertIn("Question of the month, December 2026", h)
        self.assertIn("How fast are prices rising in Bulgaria?", h)
        self.assertIn("Prices three.", h)
        self.assertNotIn("Prices four.", h)
        self.assertIn('href="https://example.org/x"', h)
        self.assertNotIn("[NEEDS SOURCE]", h)

    def test_custom_wording(self):
        h = self.build(question_text="Why are prices rising so fast?")
        self.assertIn("Why are prices rising so fast?", h)
        self.assertNotIn("<h1>How fast", h)

    def test_every_available_figure_by_topic(self):
        h = self.build()
        self.assertEqual(h.count('class="tc-name"'), 4)
        self.assertEqual(h.count('class="home-num"'), 3)  # key figures; GDP has no data here
        self.assertIn('id="prices"', h)
        self.assertIn('id="work"', h)
        self.assertNotIn('id="people"', h)
        self.assertLess(h.index('id="prices"'), h.index("Question of the month"))
        self.assertIn("6.0%", h)
        self.assertIn("€1,438", h)

    def test_every_figure_names_its_source(self):
        h = self.build()
        self.assertEqual(h.count('class="tc-src"><a href="https://example.org/x">Eurostat</a>'), 4)

    def test_rows_of_cards_are_always_full(self):
        for counts in ([6, 4, 3, 4, 4, 4, 3, 3], [4, 4, 4], [3, 3], [1], [5, 4, 2, 2, 2, 1], [2, 4]):
            widths = [w for w, _ in home.card_rows([(n, str(i)) for i, n in enumerate(counts)])]
            self.assertEqual(len(widths), len(counts))
            row = 0
            for w in widths:
                row += w
                self.assertLessEqual(row, 6)
                row %= 6
            self.assertEqual(row, 0, counts)

    def test_every_menu_topic_has_figures(self):
        import nav
        self.assertEqual(set(home.TILES), set(nav.HUBS))

    def test_reader_questions_skip_missing_pages(self):
        h = self.build()
        self.assertIn('href="/shopping-basket/"', h)
        self.assertNotIn('href="/fuel-prices/"', h)

    def test_basket_text_drops_pointer_to_table(self):
        h = self.build(question="basket")
        self.assertIn("foods in our basket,", h)
        self.assertNotIn("below", h)

    def test_question_without_data_stops(self):
        with self.assertRaises(home.ConfigError):
            self.build(question="gdp")


if __name__ == "__main__":
    unittest.main()
