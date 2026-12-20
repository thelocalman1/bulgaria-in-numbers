"""Parsers and checks for the health, education, tourism and elections fetchers.

The CIK page below is the structure of results.cik.bg/pe202604/rezultati/index.html (Dec 20,
2026) with most parties left out and the remaining votes kept as published; the second page
is SYNTHETIC, built to look like a combined vote (president and parliament on one page)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eurostat_topic as et  # noqa: E402
import fetch_elections as fe  # noqa: E402

PROTOCOL = """<table class="table table-sm table-responsive"><tr><td>ПРИ СЪСТАВЯНЕ НА ПРОТОКОЛА ВЪЗ ОСНОВА НА ПРОТОКОЛИТЕ НА СИК ЦИК КОНСТАТИРА:</td></tr>
<tr><td>А. Брой на получените бюлетини в предизборния ден</td><td>5 348 499</td></tr>
<tr><td>Б. Брой на СИК в района</td><td>12 721</td></tr>
<tr><td>В. Брой на СИК, предали протокол</td><td>{reported}</td></tr>
<tr><td>Г. Брой на избирателите в избирателните списъци при предаването им на СИК</td><td>6 627 747</td></tr>
<tr><td>ДАННИ ОТ ИЗБИРАТЕЛНИТЕ СПИСЪЦИ:</td></tr>
<tr><td>1. Брой на избирателите, вписани в допълнителните страници (под чертата) на избирателните списъци в изборния ден</td><td>267 045</td></tr>
<tr><td>2. Брой на гласувалите избиратели според положените подписи в избирателните списъци, включително и подписите в допълнителните страници (под чертата)</td><td>3 360 330</td></tr>
<tr><td>4. Общ брой на унищожените ... недействителни хартиени бюлетини</td><td>19 233</td></tr>
<tr><td>17. Брой на намерените в избирателните кутии недействителни гласове (бюлетини)</td><td>69 222</td></tr>
<tr><td>18. Брой на бюлетините с отбелязан вот „Не подкрепям никого“</td><td>50 733</td></tr></table>"""

PE = """<html><body><h1 class="title">Избори за народни представители 19 април 2026</h1>
<h1 class="main-title">Сумарни данни</h1>
<h3>Обобщени данни от гласуването</h3>
<table class="table-results table table-sm table-responsive"><tr><th>№</th><th>Партия, Коалиция, ИК</th><th>Гласове</th><th>Разпределение</th><th>Мандати</th></tr>
<tr><td></td></tr>
<tr><td>7</td><td>КОАЛИЦИЯ ПРОДЪЛЖАВАМЕ ПРОМЯНАТА – ДЕМОКРАТИЧНА БЪЛГАРИЯ</td><td class="text-right">408 846</td><td class="text-right">12.618%</td><td class="text-right">37</td></tr>
<tr><td>8</td><td>ВЪЗРАЖДАНЕ</td><td class="text-right">137 940</td><td class="text-right">4.257%</td><td class="text-right">12</td></tr>
<tr><td>15</td><td>ГЕРБ-СДС</td><td class="text-right">433 755</td><td class="text-right">13.387%</td><td class="text-right">39</td></tr>
<tr><td>17</td><td>Движение за права и свободи - ДПС</td><td class="text-right">230 693</td><td class="text-right">7.120%</td><td class="text-right">21</td></tr>
<tr><td>21</td><td>ПРОГРЕСИВНА БЪЛГАРИЯ</td><td class="text-right">1 444 920</td><td class="text-right">44.594%</td><td class="text-right">131</td></tr>
<tr><td>99</td><td>ALL OTHER PARTIES (test only)</td><td class="text-right">584 002</td><td class="text-right">18.024%</td><td class="text-right"></td></tr>
<tr><td>22 / 25</td><td>ИК Тодор Тодоров Батков</td><td class="text-right">2 093</td><td class="text-right"></td><td class="text-right"></td></tr>
<tr><td>-</td><td>Не подкрепям никого</td><td class="text-right">50 733</td><td class="text-right"></td><td class="text-right"></td></tr></table>
<table class="table-results table table-sm table-responsive"><tr><td></td></tr>
<tr><td></td><td>129606.24 - 4% от броя на действителните гласове 3240156</td></tr></table>
""" + PROTOCOL.format(reported="12 721") + "</body></html>"

COMBINED = """<html><body><h1 class="title">Избори за президент и вицепрезидент и народни представители14 ноември 2021</h1>
<h3>Обобщени данни от избор на президент и вицепрезидент</h3>
<table class="table-results"><tr><th>№</th><th>Кандидатска двойка</th><th>Гласове</th><th>Разпределение</th></tr>
<tr><td>1</td><td>Candidate A</td><td>1 000 000</td><td>60.00%</td></tr>
<tr><td>2</td><td>Candidate B</td><td>666 667</td><td>40.00%</td></tr></table>
<h3>Обобщени данни от избор на народни представители</h3>
<table class="table-results"><tr><th>№</th><th>Партия, Коалиция, ИК</th><th>Гласове</th><th>Разпределение</th><th>Мандати</th></tr>
<tr><td>1</td><td>Party A</td><td>900 000</td><td>55.00%</td><td>132</td></tr>
<tr><td></td><td>Без отбелязано предпочитание</td><td>61 923</td><td>50.94%</td><td></td></tr>
<tr><td>2</td><td>Party B</td><td>736 364</td><td>45.00%</td><td>108</td></tr></table>
""" + PROTOCOL.format(reported="12 721") + PROTOCOL.format(reported="12 721") + "</body></html>"


class ElectionsTest(unittest.TestCase):
    def test_parliament_page(self):
        res, tur = fe.parse(PE, "pe202604")
        self.assertEqual(len(tur), 1)
        t = tur[0]
        self.assertEqual((t["date"], t["kind"], t["round"]), ("2026-04-19", "parliament", 1))
        self.assertEqual((t["registered"], t["added"], t["voted"]), (6627747, 267045, 3360330))
        self.assertAlmostEqual(t["turnout"], round(3360330 / (6627747 + 267045) * 100, 2))
        self.assertEqual(t["invalid"], 69222)
        self.assertEqual(t["none_of_the_above"], 50733)
        pb = next(r for r in res if r["number"] == "21")
        self.assertEqual((pb["votes"], pb["share"], pb["seats"]), (1444920, 44.594, 131))
        ind = next(r for r in res if r["number"] == "22 / 25")
        self.assertEqual((ind["share"], ind["seats"]), ("", ""))
        self.assertEqual(fe.validate(res, tur, []), [])

    def test_incomplete_count_is_refused(self):
        with self.assertRaisesRegex(fe.ValidationError, "count not complete"):
            fe.parse(PE.replace("<td>12 721</td></tr>\n<tr><td>Г.", "<td>11 000</td></tr>\n<tr><td>Г."), "pe202604")

    def test_combined_page(self):
        res, tur = fe.parse(COMBINED, "pvrns2021/tur1")
        self.assertEqual([t["kind"] for t in tur], ["president", "parliament"])
        self.assertEqual(tur[0]["date"], "2021-11-14")
        self.assertEqual(len([r for r in res if r["kind"] == "parliament"]), 2)  # preference row skipped
        fe.validate(res, tur, [])

    def test_runoff_date_from_open_data_page(self):
        od = "резултатите от новите избори за президент и вицепрезидент 1 ноември 2026 г., решение 03.11.2026"
        self.assertEqual(fe.runoff_date("2026-10-25", od), "2026-11-01")
        self.assertIsNone(fe.runoff_date("2026-10-25", "25 октомври 2026"))

    def test_seat_total_checked(self):
        res, tur = fe.parse(PE.replace(">131<", ">130<"), "pe202604")
        with self.assertRaisesRegex(fe.ValidationError, "seats"):
            fe.validate(res, tur, [])

    def test_slugs(self):
        idx = ('<a href="https://results.cik.bg/pvr202610/tur1/rezultati/index.html">'
               '<a href="https://results.cik.bg/pe202410/rezultati/index.html">'
               '<a href="https://results.cik.bg/pe202410_ks/rezultati/index.html">'
               '<a href="https://results.cik.bg/europe2024/rezultati/index.html">'
               '<a href="https://results.cik.bg/mi2023/tur1/rezultati/index.html">'
               '<a href="https://results.cik.bg/ep2019/rezultati/index.html">'
               '<a href="https://results.cik.bg/pi2021_07/rezultati/index.html">')
        self.assertEqual(fe.slugs(idx), ["pi2021_07", "europe2024", "pe202410_ks", "pvr202610/tur1"])

    def test_court_corrected_page_replaces_original(self):
        res, tur = fe.parse(PE, "pe202410_ks")
        old = [{"election": "pe202410", "kind": "parliament", "turnout": "38.9"}]
        fe.validate(res, tur, old)   # no "disappeared" error


def _doc(geos, periods, values, status=None):
    return {"id": ["geo", "time"], "size": [len(geos), len(periods)],
            "dimension": {"geo": {"category": {"index": {g: i for i, g in enumerate(geos)}}},
                          "time": {"category": {"index": {p: i for i, p in enumerate(periods)}}}},
            "value": values, "status": status or {}}


class EurostatTopicTest(unittest.TestCase):
    NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def test_validate_and_revision(self):
        s = et.Series("x", "ds", [], "x", (0, 100), geos=["BG", "EU27_2020"], max_revision=1.0)
        rows = et.rows_for(s, _doc(["BG", "EU27_2020"], ["2024", "2025"], {"0": 10, "1": 11, "2": 9, "3": 9.5}))
        self.assertEqual(len(rows), 4)
        self.assertEqual(et.validate(s, rows, [], self.NOW), [])
        old = [{"series": "x", "geo": "BG", "period": "2024", "value": 13.0, "status": ""}]
        with self.assertRaises(et.ValidationError):
            et.validate(s, rows, old, self.NOW)
        old[0]["period"] = "2019"
        with self.assertRaisesRegex(et.ValidationError, "disappeared"):
            et.validate(s, rows, old, self.NOW)

    def test_stale_and_range(self):
        s = et.Series("x", "ds", [], "x", (0, 100), geos=["BG"], max_age=0.75)
        rows = et.rows_for(s, _doc(["BG"], ["2025-12"], {"0": 5}))
        with self.assertRaisesRegex(et.ValidationError, "latest"):
            et.validate(s, rows, [], self.NOW)
        s.max_age = 3
        rows = et.rows_for(s, _doc(["BG"], ["2025-12"], {"0": 500}))
        with self.assertRaisesRegex(et.ValidationError, "outside"):
            et.validate(s, rows, [], self.NOW)

    def test_pick_prefers_first_code(self):
        doc = {"id": ["wstatus", "geo", "time"], "size": [2, 1, 1],
               "dimension": {"wstatus": {"category": {"index": {"PACT": 0, "PRACT": 1}}},
                             "geo": {"category": {"index": {"BG": 0}}},
                             "time": {"category": {"index": {"2025": 0}}}},
               "value": {"0": 527.9, "1": 400.0}}
        s = et.Series("d", "ds", [], "d", (0, 1000), geos=["BG"], pick={"wstatus": ["PRACT", "PACT"]})
        self.assertEqual([r["value"] for r in et.rows_for(s, doc)], [400.0])
        doc["value"] = {"0": 527.9}
        self.assertEqual([r["value"] for r in et.rows_for(s, doc)], [527.9])


if __name__ == "__main__":
    unittest.main()
