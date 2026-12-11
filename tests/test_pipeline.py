import json
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import fetch_inflation as fi  # noqa: E402
import text_templates as tt  # noqa: E402

FIXTURE = json.loads((HERE / "fixtures" / "synthetic_jsonstat.json").read_text())


class Parse(unittest.TestCase):
    def test_parse(self):
        rows = fi.parse_jsonstat(FIXTURE)
        bg = [r for r in rows if r["geo"] == "BG"]
        self.assertEqual(bg[-1]["period"], "2026-11")
        self.assertEqual(bg[-1]["status"], "e")
        eu = [r for r in rows if r["geo"] == "EU27_2020"]
        self.assertEqual(eu[-1]["period"], "2026-10")


class Validate(unittest.TestCase):
    def setUp(self):
        self.rows = fi.parse_jsonstat(FIXTURE)

    def test_ok(self):
        fi.validate(self.rows, [], date(2026, 12, 11))

    def test_stale(self):
        with self.assertRaises(fi.ValidationError):
            fi.validate(self.rows, [], date(2027, 6, 1))

    def test_missing_geo(self):
        with self.assertRaises(fi.ValidationError):
            fi.validate([r for r in self.rows if r["geo"] != "EA"], [], date(2026, 12, 11))

    def test_jump(self):
        rows = [dict(r) for r in self.rows]
        rows[[i for i, r in enumerate(rows) if r["geo"] == "BG"][-1]]["value"] += 5
        with self.assertRaises(fi.ValidationError):
            fi.validate(rows, [], date(2026, 12, 11))

    def test_old_jump_is_note_on_first_run(self):
        rows = [dict(r) for r in self.rows]
        rows[20]["value"] += 5
        notes = fi.validate(rows, [], date(2026, 12, 11))
        self.assertTrue(any(n.startswith("CHECK") for n in notes))

    def test_big_revision_of_final_value(self):
        old = [dict(r) for r in self.rows]
        new = [dict(r) for r in self.rows]
        new[10]["value"] += 1.5
        with self.assertRaises(fi.ValidationError):
            fi.validate(new, old, date(2026, 12, 11))

    def test_flash_revision_is_note(self):
        old = [dict(r) for r in self.rows]
        new = [dict(r) for r in self.rows]
        i = [k for k, r in enumerate(new) if r["status"] == "e"][0]
        new[i]["value"] += 0.2
        new[i]["status"] = ""
        notes = fi.validate(new, old, date(2026, 12, 11))
        self.assertTrue(any("Revised" in n for n in notes))

    def test_point_disappears(self):
        with self.assertRaises(fi.ValidationError):
            fi.validate(self.rows[1:], self.rows, date(2026, 12, 11))


class Templates(unittest.TestCase):
    def test_sentences(self):
        cur = {"period": "2026-11", "value": 3.5, "status": ""}
        self.assertIn("3.5% higher in November 2026 than in November 2025",
                      tt.headline_sentence(cur, "2025-11"))
        self.assertIn("€103.50", tt.basket_sentence(cur, "2025-11"))
        neg = {"period": "2026-11", "value": -0.4, "status": ""}
        self.assertIn("0.4% lower", tt.headline_sentence(neg, "2025-11"))

    def test_highest_since(self):
        s = [{"period": f"2025-{m:02d}", "value": v, "status": ""}
             for m, v in zip(range(1, 13), [5, 4, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2])]
        s.append({"period": "2026-01", "value": 4.5, "status": ""})
        self.assertIn("highest rate since January 2025", tt.trend_sentence(s))


if __name__ == "__main__":
    unittest.main()
