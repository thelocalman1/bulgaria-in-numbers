"""Parsers and checks for the house prices, poverty and forecasts fetchers, and their pages."""
import io
import json
import sys
import unittest
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_forecasts as ff  # noqa: E402
import fetch_house_prices as fh  # noqa: E402
import fetch_poverty as fp  # noqa: E402
import page_forecasts  # noqa: E402


def hpi(geo, unit, period, value, purchase="TOTAL", status=""):
    return {"geo": geo, "purchase": purchase, "unit": unit, "period": period, "value": value, "status": status}


def hpi_rows(last=15.5):
    rows = []
    for g in ("BG", "EU27_2020"):
        rows += [hpi(g, "RCH_A", "2026-Q1", 14.8), hpi(g, "RCH_A", "2026-Q2", last, status="p"),
                 hpi(g, "I15_Q", "2026-Q1", 270.0), hpi(g, "I15_Q", "2026-Q2", 280.0)]
    return rows


class HousePrices(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(fh.validate(hpi_rows(), [], date(2026, 12, 20)), [])

    def test_jump(self):
        with self.assertRaises(fh.ValidationError):
            fh.validate(hpi_rows(40.0), [], date(2026, 12, 20))

    def test_stale(self):
        with self.assertRaises(fh.ValidationError):
            fh.validate(hpi_rows(), [], date(2027, 12, 20))

    def test_revision(self):
        old = [hpi("BG", "RCH_A", "2026-Q1", 14.0)]
        self.assertEqual(len(fh.validate(hpi_rows(), old, date(2026, 12, 20))), 1)
        old = [hpi("BG", "RCH_A", "2026-Q1", 9.0)]
        with self.assertRaises(fh.ValidationError):
            fh.validate(hpi_rows(), old, date(2026, 12, 20))


def pov_rows(year="2025", poverty=21.2):
    vals = {"poverty": poverty, "poverty_child": 27, "poverty_65": 24.6, "arope": 29, "deprivation": 15,
            "gini": 37.7, "s80s20": 6.9, "cold_home": 16.1, "meal": 15.8, "threshold_single": 5317,
            "threshold_family": 11167, "median_income": 8862}
    out = []
    for name, v in vals.items():
        geos = ["BG"] + ([] if fp.SPECS[name][2] is False else ["EU27_2020"])
        out += [{"indicator": name, "geo": g, "period": year, "value": float(v), "status": ""} for g in geos]
    return out


class Poverty(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(fp.validate(pov_rows(), [], 2026), [])

    def test_range(self):
        with self.assertRaises(fp.ValidationError):
            fp.validate(pov_rows(poverty=80), [], 2026)

    def test_revision(self):
        old = [{"indicator": "poverty", "geo": "BG", "period": "2025", "value": 15.0, "status": ""}]
        with self.assertRaises(fp.ValidationError):
            fp.validate(pov_rows(), old, 2026)

    def test_threshold_pick(self):
        raw = [{"geo": "BG", "unit": "EUR", "hhcomp": "A1", "statinfo": "MED_EI", "rskpovth": c,
                "period": "2025", "value": v, "status": ""} for c, v in (("A_60", 1.0), ("B_60", 5317.0))]
        self.assertEqual([r["value"] for r in fp.pick("threshold_single", raw)], [5317.0])


def ameco_zip():
    head = "CODE;COUNTRY;SUB-CHAPTER;TITLE;UNIT;2024;2025;2026;2027"
    lines = [head, "BGR.1.1.0.0.OVGD;Bulgaria;x;GDP;Mrd;100;103;105.06;107.27",
             "BGR.1.0.0.0.ZCPIH;Bulgaria;x;HICP;2025=100;97;100;104.6;108.7",
             "BGR.1.0.0.0.ZUTN;Bulgaria;x;U;%;4.2;3.5;3.4;NA"]
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        zi = zipfile.ZipInfo("AMECO1.TXT", date_time=(2026, 11, 24, 10, 0, 0))
        z.writestr(zi, "\n".join(lines))
    return b.getvalue()


class Forecasts(unittest.TestCase):
    def test_ameco(self):
        rows, info = ff.parse_ameco(ameco_zip())
        self.assertEqual(info["first_forecast_year"], "2026")
        g = {r["period"]: r for r in rows if r["indicator"] == "gdp_growth"}
        self.assertEqual(g["2025"]["value"], 3.0)
        self.assertEqual(g["2025"]["projection"], "")
        self.assertEqual(g["2026"]["value"], 2.0)
        self.assertEqual(g["2026"]["projection"], "1")
        self.assertNotIn("2027", {r["period"] for r in rows if r["indicator"] == "unemployment"})

    def test_wb(self):
        doc = [{"lastupdated": "2026-06-11"}, [{"date": "2027", "value": 2.9, "obs_status": "F",
                                                "indicator": {"value": "GDP growth"}},
                                               {"date": "2024", "value": 3.4, "obs_status": "",
                                                "indicator": {"value": "GDP growth"}}]]
        rows, info = ff.parse_wb(json.dumps(doc).encode())
        self.assertEqual({r["period"]: r["projection"] for r in rows}, {"2027": "1", "2024": ""})
        self.assertEqual(info["last_updated"], "2026-06-11")

    def test_validate_stale(self):
        rows = [{"source": s, "geo": "BG", "indicator": i, "period": "2027", "value": 20.0 if i == "debt" else 2.0, "projection": "1"}
                for s in ("ec", "imf", "wb") for i in ("gdp_growth", "inflation", "unemployment", "debt", "balance")]
        infos = {"ec": {"files_dated": "2026-11-24"}, "imf": {"publication_date": "2026-10-13"},
                 "wb": {"last_updated": "2026-06-11"}}
        ff.validate(rows, infos, date(2026, 12, 20))
        with self.assertRaises(ff.ValidationError):
            ff.validate(rows, infos, date(2027, 9, 1))

    def test_bnb_table(self):
        # SYNTHETIC figures; one row has its numbers on the next line, as in the real PDFs.
        filler = "\n".join("  Друг показател  1.0  2.0  3.0  4.0" for _ in range(12))
        text = ("Макроикономическа\nпрогноза\nДЕКЕМВРИ\n\n2026\nизготвена към 2 декември 2026 г.\f"
                "Годишен темп (%)  2025 г.  2026 г. п  2027 г. п  2028 г. п\n"
                "БВП по постоянни цени1  1.1  1.2  1.3  -1.4\nХИПЦ средно за периода  2.1  2.2  2.3  2.4\n"
                "ХИПЦ в края на периода  3.1  3.2  3.3  3.4\nРавнище на безработица (в %)  1\n   4.1  4.2  4.3  4.4\n"
                "Текуща сметка на платежния баланс  -5.1  -5.2  -5.3  -5.4\n" + filler)
        rows, info = ff.parse_bnb(text)
        self.assertEqual(info, {"edition": "2026-12", "prepared": "2026-12-02"})
        got = {(r["indicator"], r["period"]): (r["value"], r["projection"]) for r in rows}
        self.assertEqual(got[("gdp_growth", "2028")], (-1.4, "1"))
        self.assertEqual(got[("inflation", "2025")], (2.1, ""))
        self.assertEqual(got[("unemployment", "2026")], (4.2, "1"))
        with self.assertRaises(ff.ValidationError):
            ff.parse_bnb(text.replace("  2.4", ""))

    def test_headline_year(self):
        by = {("ec", "BG", "gdp_growth"): {"2026": {}, "2027": {}, "2028": {}}}
        self.assertEqual(page_forecasts.headline_year(by, date(2026, 12, 20)), "2027")
        self.assertEqual(page_forecasts.headline_year(by, date(2028, 3, 1)), "2028")
        self.assertEqual(page_forecasts.headline_year(by, date(2027, 1, 1)), "2027")
        self.assertEqual(page_forecasts.headline_year(by, date(2027, 9, 30)), "2027")
        self.assertEqual(page_forecasts.headline_year(by, date(2027, 10, 1)), "2028")

    def test_long_chart_labels(self):
        import chart
        self.assertEqual(chart.wrap_label("Euro area", 10), ["Euro area"])
        self.assertEqual(chart.wrap_label("Guests from Bulgaria", 10), ["Guests from", "Bulgaria"])


if __name__ == "__main__":
    unittest.main()
