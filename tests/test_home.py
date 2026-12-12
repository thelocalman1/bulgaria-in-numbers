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
        self.assertEqual(len(cfg["numbers"]), 3)

    def test_parse(self):
        cfg = home.read_config("# note\nquestion: Prices\nquestion_text:\nnumbers: inflation, gdp ,petrol\n")
        self.assertEqual(cfg, {"question": "prices", "question_text": "", "numbers": ["inflation", "gdp", "petrol"]})

    def test_unknown_question(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: rent\nnumbers: inflation, gdp, petrol")

    def test_unknown_number(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: prices\nnumbers: inflation, gdp, rent")

    def test_needs_three_numbers(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: prices\nnumbers: inflation, gdp")
        with self.assertRaises(home.ConfigError):
            home.read_config("question: prices\nnumbers: inflation, gdp, gdp")

    def test_custom_wording_must_be_a_question(self):
        with self.assertRaises(home.ConfigError):
            home.read_config("question: prices\nquestion_text: Prices now\nnumbers: inflation, gdp, petrol")

    def test_every_question_is_in_the_file_notes(self):
        text = home.CONFIG.read_text()
        for k, q in home.QUESTIONS.items():
            self.assertIn(f"{k}:", text)
            self.assertIn(q["q"], text)
        for k in home.NUMBERS:
            self.assertIn(k, text)


class Build(unittest.TestCase):
    def build(self, **cfg):
        c = {"question": "prices", "question_text": "", "numbers": ["inflation", "average-wage", "unemployment"]}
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

    def test_three_numbers(self):
        h = self.build()
        self.assertEqual(h.count('class="home-num"'), 3)
        self.assertIn("6.0%", h)
        self.assertIn("€1,438", h)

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
