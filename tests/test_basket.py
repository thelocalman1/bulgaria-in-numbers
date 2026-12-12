"""Tests for the shopping basket pipeline. All prices here are SYNTHETIC and only
exercise the code; none of it is published."""
import io
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import kzp  # noqa: E402
import fetch_basket as fb  # noqa: E402
import text_basket as tb  # noqa: E402

HEADER = '"Населено място","Търговски обект","Наименование на продукта","Код на продукта","Категория","Цена на дребно","Цена в промоция"\r\n'
NAMES = {"bread": "Хляб бял 500г", "flour": "Брашно тип 500 1кг", "rice": "Ориз 1 кг", "beans": "Боб 1кг",
         "sugar": "Захар 1кг", "oil": "Олио 1л", "milk": "Прясно мляко 3% 1л", "yogurt": "Кисело мляко 400г",
         "cheese": "Сирене краве кг", "eggs": "Яйца М 10 бр", "chicken": "Пиле цяло", "mince": "Кайма смес",
         "potatoes": "Картофи", "onions": "Лук", "tomatoes": "Домати", "apples": "Ябълки", "bananas": "Банани"}


def archive(n_files=25, stores=40, scale=1.0, extra_rows=0) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in range(n_files):
            lines = [HEADER]
            for s in range(stores):
                for i, b in enumerate(kzp.BASKET):
                    price = round((1 + i * 0.1 + s * 0.001) * scale, 2)
                    lines.append(f'"68134","Магазин {s}","{NAMES[b["id"]]}","{i}","{b["group"]}","{price}",""\r\n')
                lines.append(f'"68134","Магазин {s}","Мляко 2л","x","6","9.99",""\r\n')
                lines.append(f'"68134","Онлайн магазин","Захар 1кг","y","38","50",""\r\n')
            lines += ['"68134","М","Друго","z","70","1",""\r\n'] * extra_rows
            z.writestr(f"Верига {f}_{100000 + f}.csv", "﻿" + "".join(lines))
    return buf.getvalue()


class Parsing(unittest.TestCase):
    def test_pack_sizes(self):
        self.assertEqual(kzp.pack_size("Прясно мляко 3% 1л"), (1.0, "l"))
        self.assertEqual(kzp.pack_size("Захар 10x1кг"), (10.0, "kg"))
        self.assertEqual(kzp.pack_size("Хляб 650 г"), (0.65, "kg"))
        self.assertEqual(kzp.pack_size("Мляко 1000мл"), (1.0, "l"))
        self.assertIsNone(kzp.pack_size("Банани"))
        self.assertEqual(kzp.egg_count("ЯЙЦА M10 ПОДОВО"), 10)
        self.assertEqual(kzp.egg_count("Яйца М 6Бр. Кутия"), 6)

    def test_unit_price_rules(self):
        g = kzp.GROUPS
        self.assertEqual(kzp.unit_price(g[6], "Мляко 1л", 1.5), 1.5)
        self.assertIsNone(kzp.unit_price(g[6], "Мляко 2л", 3.0))
        self.assertAlmostEqual(kzp.unit_price(g[1], "Хляб 500г", 1.0), 2.0)
        self.assertIsNone(kzp.unit_price(g[1], "Хляб без грамаж", 1.0))
        self.assertAlmostEqual(kzp.unit_price(g[31], "Яйца М 6 бр", 1.8), 3.0)
        self.assertIsNone(kzp.unit_price(g[61], "Сладки картофи", 2.0))
        self.assertIsNone(kzp.unit_price(g[54], "Домати чери 250 г", 2.0))
        self.assertIsNone(kzp.unit_price(g[61], "10КГ картофи", 5.0))
        self.assertIsNone(kzp.to_float("3."))
        self.assertEqual(kzp.to_float("7,72"), 7.72)

    def test_parse_archive_drops_bad_rows(self):
        res = kzp.parse_archive(archive(n_files=2, stores=3))
        self.assertEqual(res["files"], 2)
        self.assertEqual(res["items"]["milk"]["listings"], 6)  # the 2 l bottles are dropped
        self.assertLess(res["items"]["sugar"]["value"], 10)    # the online shop is dropped
        self.assertIsNotNone(kzp.basket_total(res["items"]))


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.patch = {"DATA_DIR": d, "DAILY_CSV": d / "daily.csv", "DAYS_CSV": d / "days.csv",
                      "META_PATH": d / "meta.json"}
        self.saved = {k: getattr(fb, k) for k in self.patch}
        for k, v in self.patch.items():
            setattr(fb, k, v)
        fb.MIN_ROWS = 1000

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(fb, k, v)
        self.tmp.cleanup()

    def listing(self, dates):
        return "".join(f'<a href="/opendata_files/{d}.zip">{d}</a>' for d in dates)

    def test_backfill_then_increment(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc)
        z = archive()
        calls = []
        fb.run(self.listing(["2026-12-10", "2026-12-11"]), lambda u: calls.append(u) or z, now)
        self.assertEqual(len(calls), 2)
        days = fb.load_days()
        self.assertEqual([r["date"] for r in days], ["2026-12-10", "2026-12-11"])
        fb.run(self.listing(["2026-12-10", "2026-12-11"]), lambda u: calls.append(u) or z, now)
        self.assertEqual(len(calls), 2)  # nothing new to download

    def test_jump_is_held_back(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc)
        fb.run(self.listing(["2026-12-10"]), lambda u: archive(), now)
        with self.assertRaises(fb.ValidationError):
            fb.run(self.listing(["2026-12-10", "2026-12-11"]), lambda u: archive(scale=1.8), now)
        self.assertEqual([r["date"] for r in fb.load_days()], ["2026-12-10"])

    def test_small_archive_rejected(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc)
        with self.assertRaises(fb.ValidationError):
            fb.run(self.listing(["2026-12-11"]), lambda u: archive(n_files=3), now)


class Text(unittest.TestCase):
    def test_change_sentence(self):
        days = [{"date": f"2026-12-{d:02d}", "total": 40 + d * 0.1} for d in range(1, 12)]
        self.assertIn("more than a week earlier", tb.change_sentence(days))
        self.assertIn("first day we tracked", tb.change_sentence(days[-3:]))
        self.assertEqual(tb.change_sentence(days[:1]), "")

    def test_food_sentence(self):
        bg = {"geo": "BG", "period": "2026-10", "value": 1.8}
        ea = {"geo": "EA", "period": "2026-10", "value": 2.5}
        s = tb.food_inflation_sentence(bg, ea, None)
        self.assertIn("1.8% higher in October 2026", s)
        self.assertIn("2.5% in the euro area", s)


if __name__ == "__main__":
    unittest.main()
