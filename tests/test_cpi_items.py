"""Tests for reading NSI press release text. The text is SYNTHETIC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_cpi_items as fi  # noqa: E402

ITEMS = ", ".join(f"стока{i} - с {i}.5%" for i in range(1, 7))
TEXT = (f"През месец ноември 2026 г. са увеличени цените на следните хранителни продукти: {ITEMS}, и други.\n"
        f"Намалени са цените на следните хранителни продукти: зеле - със 17.0%, {ITEMS}, и други.\n"
        f"В групите е регистрирано увеличение на цените при: {ITEMS}, и други.\n"
        f"При тях е регистрирано намаление на цените при: бензин А95Н - със\n7.0%, {ITEMS}, и други.\n"
        "Регистрирано е увеличение на цените на а - с 1.4%, б - с 1.1%, и в - с 0.2%.\n")


class ItemsTest(unittest.TestCase):
    def test_parse(self):
        d = fi.parse(TEXT, "2026-11")
        self.assertEqual(d["food_up"][0], {"bg": "стока1", "value": 1.5})
        self.assertEqual(d["food_down"][0], {"bg": "зеле", "value": -17.0})
        self.assertEqual(d["other_down"][0], {"bg": "бензин А95Н", "value": -7.0})
        self.assertEqual([i["bg"] for i in d["health_up"]], ["а", "б", "в"])

    def test_wrong_month_fails(self):
        with self.assertRaises(fi.ParseError):
            fi.parse(TEXT, "2026-10")

    def test_latest_final_release(self):
        html = ('<a href="/press-release/inflaciya-i-indeksi-na-potrebitelskite-ceni-noemvri-2026-godina-9252">'
                '<a href="/press-release/inflaciya-i-indeksi-na-potrebitelskite-ceni-dekemvri-2026-godina-'
                'ekspresna-predvaritelna-ocenka-9400">'
                '<a href="/press-release/inflaciya-i-indeksi-na-potrebitelskite-ceni-oktomvri-2026-godina-9216">')
        self.assertEqual(fi.latest_release(html)[1], "2026-11")

    def test_january_release_steps(self):
        base = '<a href="/press-release/inflaciya-i-indeksi-na-potrebitelskite-ceni-'
        html = (base + 'dekemvri-2026-godina-9300">' + base + 'yanuari-2027-godina-predvaritelni-danni-9330">')
        self.assertEqual(fi.latest_release(html)[1], "2026-12")
        html += base + 'yanuari-2027-godina-okonchatelni-danni-i-fevruari-2027-godina-9360">'
        self.assertEqual(fi.latest_release(html)[1], "2027-02")


if __name__ == "__main__":
    unittest.main()
