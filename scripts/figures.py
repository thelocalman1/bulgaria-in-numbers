"""Every figure on the site in one list: the rows of the "All numbers" index, the hub tables
and the figure entries of the site search.

Each row has the topic, the figure's name, its latest value, what it measures (with the
period), the source and the page it comes from. The main figure of each page comes from that
page's summary (home.tile_parts, the same text as the homepage tiles). The other rows are
read here from the CSV files in data/, the same files the pages are built from. Nothing
here contains a number: every value is read from the data.

A row whose file is missing or unreadable is left out with a printed note, so one broken file
never stops the build.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from common import ROOT, drop_flash, month_name

DATA = ROOT / "data"


def eurostat_src(dataset: str, retrieved: str = "") -> dict:
    return {"label": f"Eurostat, dataset {dataset}",
            "url": f"https://ec.europa.eu/eurostat/databrowser/view/{dataset}/default/table?lang=en",
            "retrieved": retrieved}


def _rows(path: str) -> list[dict]:
    with (DATA / path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _meta(path: str) -> dict:
    return json.loads((DATA / path).read_text(encoding="utf-8"))


def _last(rows: list[dict], **match) -> dict:
    """The newest row (by period) whose columns equal match; numeric value required."""
    keep = [r for r in rows if all(r.get(k) == v for k, v in match.items()) and r.get("value", "x") != ""]
    if not keep:
        raise ValueError(f"no rows for {match}")
    return max(keep, key=lambda r: r.get("period") or r.get("year") or r.get("date"))


def _monthly_final(rows: list[dict], **match) -> dict:
    """Like _last, but drops trailing flash estimates (status "e"), as the pages do."""
    keep = sorted((r for r in rows if all(r.get(k) == v for k, v in match.items()) and r["value"] != ""),
                  key=lambda r: r["period"])
    keep = drop_flash(keep, keys=())
    if not keep:
        raise ValueError(f"no final rows for {match}")
    return keep[-1]


def pct(v: float) -> str:
    return f"{v:.1f}%".replace("-", "−")


def signed_pct(v: float) -> str:
    r = round(v, 1)
    return "0.0%" if r == 0 else ("+" if r > 0 else "−") + f"{abs(r):.1f}%"


def whole(v: float) -> str:
    return f"{v:,.0f}".replace("-", "−")


def signed_whole(v: float) -> str:
    return ("+" if round(v) > 0 else "") + whole(v)


def eur_bn(million: float) -> str:
    return f"€{million / 1000:.1f}bn".replace("€-", "−€")


def quarter(p: str) -> str:
    y, q = p.split("-Q")
    return f"{['first', 'second', 'third', 'fourth'][int(q) - 1]} quarter of {y}"


def prov(status: str) -> str:
    return " (provisional)" if "p" in (status or "") else (" (estimate)" if "e" in (status or "") else "")


# --- extra figures, one function each: (topic id, name, value, label, source, page path) ---

def nsi_cpi():
    r = _monthly_final(_rows("inflation/nsi_cpi_annual_rate.csv"))
    m = _meta("inflation/nsi_cpi_meta.json")
    return ("prices", "National consumer price index (NSI)", pct(float(r["value"])),
            f"Annual change in NSI's national CPI, {month_name(r['period'])}",
            {"label": f"{m['institution']}, {m['file']}", "url": m["page_url"], "retrieved": m["retrieved"]},
            "/inflation/")


def core_inflation():
    return _topic("core-inflation", "core", "prices", "Core inflation", "Annual change in prices without energy, food, alcohol and tobacco",
                  "/inflation/", pct, month_name)


def euro_area_inflation():
    r = _monthly_final(_rows("inflation/hicp_annual_rate.csv"), geo="EA")
    m = _meta("inflation/meta.json")
    return ("prices", "Euro area inflation, for comparison", pct(float(r["value"])),
            f"Annual inflation in the euro area as a whole, {month_name(r['period'])}",
            eurostat_src(m["dataset"], m["retrieved"]), "/inflation/")


def food_inflation():
    r = _monthly_final(_rows("basket/hicp_food_annual_rate.csv"), geo="BG")
    m = _meta("basket/food_meta.json")
    return ("prices", "Food price inflation", pct(float(r["value"])),
            f"Annual change in prices of food and soft drinks, {month_name(r['period'])}",
            eurostat_src(m["dataset"], m["retrieved"]), "/shopping-basket/")


def _fuel(product: str, name: str):
    import text_fuel
    r = _last(_rows("fuel/fuel_prices_weekly.csv"), geo="BG", product=product)
    m = _meta("fuel/meta.json")
    return ("prices", name, text_fuel.eur(float(r["value"])),
            f"Average price of a liter of {text_fuel.NAMES[product]}, week of {text_fuel.day(r['period'])}",
            {"label": f"{m['institution']}, Weekly Oil Bulletin", "url": m["page_url"], "retrieved": m["retrieved"]},
            "/fuel-prices/")


def diesel():
    return _fuel("diesel", "Diesel price")


def lpg():
    return _fuel("lpg", "LPG price")


def youth_unemployment():
    r = _monthly_final(_rows("unemployment/unemployment_rate.csv"), geo="BG", age="Y_LT25")
    m = _meta("unemployment/meta.json")
    return ("work", "Youth unemployment", pct(float(r["value"])),
            f"Unemployment rate of people under 25, {month_name(r['period'])}",
            eurostat_src(m["dataset"], m["retrieved"]), "/unemployment/")


def _decrees():
    rows = sorted(_rows("minimum-wage/decrees.csv"), key=lambda r: r["effective_from"])
    return rows


def _decree_src(r):
    return {"label": f"{r['act']}, {r['gazette']}", "url": r["gazette_url"], "retrieved": ""}


def minimum_hourly():
    from datetime import date
    import text_minwage
    today = date.today().isoformat()
    cur = [r for r in _decrees() if r["effective_from"] <= today][-1]
    return ("work", "Minimum hourly wage", f"€{float(cur['hourly_eur']):.2f}",
            f"Minimum hourly wage before tax, since {text_minwage.long_date(cur['effective_from'])}",
            _decree_src(cur), "/wages/#minimum")


def minimum_next():
    from datetime import date
    import text_minwage
    today = date.today().isoformat()
    nxt = [r for r in _decrees() if r["effective_from"] > today]
    if not nxt:
        return None
    r = nxt[0]
    return ("work", "Next minimum wage", text_minwage.eur(float(r["monthly_eur"])),
            f"Minimum monthly wage before tax from {text_minwage.long_date(r['effective_from'])}",
            _decree_src(r), "/wages/#minimum")


def nsi_vacancies():
    r = max(_rows("vacancies/nsi_job_vacancies.csv"), key=lambda r: r["period"])
    m = _meta("vacancies/meta.json")["nsi"]
    return ("work", "Job vacancies (NSI)", whole(float(r["vacancies"])),
            f"Vacant jobs at the end of the {quarter(r['period'])}{prov(r['status'])}",
            {"label": f"{m['institution']}, {m['file']}", "url": m["page"], "retrieved": m["retrieved"]},
            "/job-vacancies/")


def _demo(code: str, name: str, label: str, signed: bool = False):
    r = _last(_rows("population/population_change.csv"), geo="BG", indic_de=code)
    m = _meta("population/meta.json")
    v = float(r["value"])
    return ("people", name, signed_whole(v) if signed else whole(v), f"{label}, {r['period']}{prov(r['status'])}",
            eurostat_src(m["dataset"], m["retrieved"]), "/population/")


def births():
    return _demo("LBIRTH", "Births", "Babies born alive in Bulgaria")


def deaths():
    return _demo("DEATH", "Deaths", "Deaths in Bulgaria")


def natural_change():
    return _demo("NATGROW", "Natural change", "Births minus deaths", signed=True)


def _migration(col: str, name: str, label: str):
    r = max((x for x in _rows("migration/international_migration.csv") if x["sex"] == "total"),
            key=lambda x: x["year"])
    m = _meta("migration/meta.json")
    return ("people", name, whole(float(r[col])), f"{label}, {r['year']}",
            {"label": f"{m['institution']}, {m['age']['file']}", "url": m["age"]["page"],
             "retrieved": m["retrieved"]}, "/migration/")


def immigrants():
    return _migration("immigrants", "People who moved to Bulgaria", "People who moved to Bulgaria from abroad")


def emigrants():
    return _migration("emigrants", "People who left Bulgaria", "People who moved from Bulgaria to another country")


def gdp_euros():
    r = _last(_rows("gdp/gdp_per_person.csv"), geo="BG", unit="CP_EUR_HAB")
    m = _meta("gdp/meta.json")
    return ("economy", "GDP per person in euros", "€" + whole(float(r["value"])),
            f"Economic output per person at current prices, {r['period']}{prov(r['status'])}",
            eurostat_src(m["money"]["dataset"], m["retrieved"]), "/gdp-per-person/")


def industry_annual():
    r = _monthly_final(_rows("industry/industrial_production.csv"), geo="BG", s_adj="CA", unit="PCH_SM")
    m = _meta("industry/meta.json")
    return ("business", "Industrial output, annual change", signed_pct(float(r["value"])),
            f"Change in industrial output on the same month a year earlier, {month_name(r['period'])}",
            eurostat_src(m["dataset"], m["retrieved"]), "/industrial-production/")


def innovation_active():
    r = _last(_rows("innovation/innovation_active.csv"), geo="BG")
    m = _meta("innovation/meta.json")
    ds = m["innovation"][0]["dataset"] if isinstance(m.get("innovation"), list) else "inn_cis14_bas"
    return ("business", "Innovative companies", pct(float(r["value"])),
            f"Companies with 10 or more employees that were innovation-active, {int(r['period']) - 2} to {r['period']}",
            eurostat_src(ds, m["retrieved"]), "/innovation-and-ai/")


def _fdi(col: str, name: str, label: str):
    r = max(_rows("trade/fdi_yearly.csv"), key=lambda x: x["year"])
    m = _meta("trade/meta.json")
    return ("economy", name, eur_bn(float(r[col])), f"{label}, {r['year']}",
            {"label": f"{m['institution']}, {m['fdi']['title']}", "url": m["fdi"]["page"],
             "retrieved": m["retrieved"]}, "/trade-and-investment/")


def fdi_flow():
    return _fdi("flow_total", "Foreign direct investment", "New foreign direct investment in Bulgaria during the year")


def fdi_stock():
    return _fdi("stock_total", "Foreign investment held in Bulgaria",
                "Total foreign direct investment in Bulgaria at the end of the year")


def _rail_nsi(col: str, name: str, label: str):
    r = max(_rows("rail/nsi_rail_accidents.csv"), key=lambda x: x["period"])
    m = _meta("rail/meta.json")["nsi"]
    return ("safety", name, whole(float(r[col])), f"{label}, {r['period']}",
            {"label": f"{m['institution']}, {m['files'][0]}", "url": m["pages"][0], "retrieved": m["retrieved"]},
            "/rail-safety/")


def _mvr_road():
    import page_road as pr
    _d, _p, ytd, _m, meta = pr.load()
    run = pr.running(ytd)
    if not run:
        raise ValueError("no running total for an incomplete year")
    return run, meta["mvr"]


def road_running():
    import page_road as pr
    run, m = _mvr_road()
    return ("safety", "Road deaths so far this year", whole(run["killed"]),
            f"People killed on the roads, January to {pr.month_long(run['period'])} {run['period'][:4]} (not yet final)",
            {"label": "Ministry of Interior (MVR), road accident report", "url": m["page"], "retrieved": m["retrieved"]},
            "/road-safety/")


def road_injured():
    import page_road as pr
    run, m = _mvr_road()
    return ("safety", "Road injuries so far this year", whole(run["injured"]),
            f"People injured on the roads, January to {pr.month_long(run['period'])} {run['period'][:4]} (not yet final)",
            {"label": "Ministry of Interior (MVR), road accident report", "url": m["page"], "retrieved": m["retrieved"]},
            "/road-safety/")


def _crime_kind(kind: str, name: str, label: str):
    rows = [r for r in _rows("crime/mvr_crimes_by_kind.csv") if r["kind"] == kind]
    r = max(rows, key=lambda x: int(x["year"]))
    m = _meta("crime/meta.json")["mvr_yearly"]
    return ("safety", name, whole(float(r["registered"])), f"{label}, {r['year']}",
            {"label": f"Ministry of Interior (MVR), police statistics {r['year']}", "url": m["page"],
             "retrieved": m["retrieved"]}, "/crime/")


def murders():
    return _crime_kind("murder", "Murders", "Murders registered by the police")


def thefts():
    return _crime_kind("theft", "Thefts", "Thefts registered by the police")


def crime_month():
    r = max(_rows("crime/mvr_crimes_monthly.csv"), key=lambda x: x["period"])
    m = _meta("crime/meta.json")["mvr_monthly"]
    return ("safety", "Crimes in the latest month", whole(float(r["registered"])),
            f"All crimes registered by the police, {month_name(r['period'])}",
            {"label": "Ministry of Interior (MVR), monthly bulletin", "url": m["page"], "retrieved": m["retrieved"]},
            "/crime/")


def speeding_deaths():
    import road_report as rr
    by, m = rr.load()
    y = m["latest"]
    return ("safety", "Deaths in speeding accidents", whole(by[(y, "violation", "Speeding or driving too fast for the conditions")]["killed"]),
            f"People killed in accidents where the driver's main violation was speed, {y}",
            {"label": f"Ministry of Interior and NSI, Road accidents {y}", "url": m["page"], "retrieved": m["files"][y]["retrieved"]},
            "/road-safety/")


def _police(table: str, key: str, name: str, label: str):
    import road_police as rp
    rows, m = rp.load(), json.loads(rp.META_PATH.read_text())
    p = m["latest"][table]
    return ("safety", name, whole(rp.values(rows, table, p)[key]), f"{label}, {rp.period(p)}",
            {"label": "Ministry of Interior (MVR), Road Police", "url": m["pages"][table], "retrieved": m["retrieved"]}, "/road-safety/")


def drunk_drivers():
    return _police("checks", "drunk", "Drunk drivers caught", "Drivers caught with 0.5 per mille of alcohol or more")


def scooter_accidents():
    return _police("scooters", "Accidents", "Electric scooter accidents", "Accidents with electric scooters and similar vehicles")


def _convicted(table: str, name: str, label: str, file: str):
    import justice
    by, m = justice.load()
    y, v = max(by[(table, "Total")].items())
    return ("safety", name, whole(v), f"{label}, {y}",
            {"label": f"NSI, {file}", "url": m["files"][file]["page"], "retrieved": m["retrieved"]}, "/crime/")


def convicted():
    return _convicted("convicted", "People convicted", "People convicted of a crime and punished", "JST_3.6_en.xlsx")


def convicted_teens():
    return _convicted("convicted 14-17", "Teenagers convicted", "People aged 14 to 17 convicted of a crime", "JST_3.7_en.xlsx")


def rail_accidents():
    return _rail_nsi("accidents", "Rail accidents", "Accidents on Bulgaria's railways")


def rail_killed():
    return _rail_nsi("killed", "People killed on the railways", "People killed in rail accidents")


def _regions_src(key: str) -> dict:
    m = _meta("regions/meta.json")
    return eurostat_src(m["datasets"][key]["dataset"], m["retrieved"])


def sofia_city_population():
    r = _last(_rows("regions/province_population.csv"), geo="BG411")
    return ("people", "Population of Sofia city", whole(float(r["value"])),
            f"People living in Sofia city on January 1, {r['period']}", _regions_src("population"), "/provinces/")


def _region_unemployment(highest: bool):
    import page_provinces as pp
    rows = [r for r in _rows("regions/region_labour.csv") if r["indicator"] == "unemployment_rate"
            and r["geo"] in pp.REGION_EN]
    y = max(r["period"] for r in rows)
    pick = (max if highest else min)((r for r in rows if r["period"] == y), key=lambda r: float(r["value"]))
    word = "Highest" if highest else "Lowest"
    return ("people", f"{word} regional unemployment rate", pct(float(pick["value"])),
            f"Unemployment rate in the {pp.REGION_EN[pick['geo']]} region, the {word.lower()} of six, {y}",
            _regions_src("unemployment"), "/provinces/")


def region_unemployment_high():
    return _region_unemployment(True)


def region_unemployment_low():
    return _region_unemployment(False)

def _pov(ind: str, name: str, label: str, fmt):
    rows = [r for r in _rows("poverty/poverty_living_standards.csv") if r["indicator"] == ind and r["geo"] == "BG"]
    r = max(rows, key=lambda x: x["period"])
    m = _meta("poverty/meta.json")
    return ("people", name, fmt(float(r["value"])), f"{label}, {r['period']} survey",
            eurostat_src(m["datasets"][ind]["dataset"], m["retrieved"]), "/poverty-and-inequality/")


def arope():
    return _pov("arope", "At risk of poverty or social exclusion", "Share of people at risk of poverty or social exclusion", pct)


def gini():
    return _pov("gini", "Income inequality (Gini)", "Gini coefficient of disposable income, 0 to 100", lambda v: f"{v:.1f}")


def poverty_line():
    return _pov("threshold_single", "Poverty line, single adult", "Yearly income below which a single adult counts as at risk of poverty",
                lambda v: f"€{v:,.0f}")


def _fc(src: str, ind: str, name: str):
    import page_forecasts as pf
    by, meta = pf.load()
    y = pf.headline_year(by)
    d = by.get((src, "BG", ind), {})
    if y not in d:
        raise ValueError(f"no {src} {ind} for {y}")
    s = meta["sources"][src]
    return ("economy", name, pf.show(ind, d[y]["value"]), f"{pf.SOURCES[src]} forecast for {y}",
            {"label": f"{pf.SOURCES[src]}, {'AMECO' if src == 'ec' else 'Macroeconomic Forecast' if src == 'bnb' else 'World Economic Outlook' if src == 'imf' else 'Global Economic Prospects'}",
             "url": s["page"], "retrieved": s.get("retrieved", meta["retrieved"])}, "/economic-forecasts/")


def _topic(folder: str, key: str, topic: str, name: str, label: str, path: str, fmt, when):
    """Newest Bulgarian figure of one series in a topic CSV (scripts/eurostat_topic.py)."""
    r = max((r for r in _rows(f"{folder}/{folder}.csv") if r["series"] == key and r["geo"] == "BG"),
            key=lambda r: r["period"])
    m = _meta(f"{folder}/meta.json")
    prov = " (provisional)" if "p" in r["status"] else ""
    return (topic, name, fmt(float(r["value"])), f"{label}, {when(r['period'])}{prov}",
            eurostat_src(m["series"][key]["dataset"], m["retrieved"]), path)


def _change(v: float) -> str:
    from page_house_prices import signed
    return signed(v)


def _quarter(p: str) -> str:
    from page_house_prices import q_short
    return q_short(p)


def growth_quarter():
    return _topic("growth", "gdp_qoq", "economy", "Economic growth, quarterly", "Change in GDP on the previous quarter",
                  "/economic-growth/", _change, _quarter)


def gdp_quarter_euros():
    return _topic("growth", "gdp_meur", "economy", "Gross domestic product", "GDP in current prices",
                  "/economic-growth/", lambda v: f"€{v / 1000:.1f}bn", _quarter)


def employment():
    return _topic("growth", "employment_ths", "work", "People employed", "People working in Bulgaria, seasonally adjusted",
                  "/economic-growth/", lambda v: f"{v / 1000:.2f} million", _quarter)


def hourly_labor_cost():
    return _topic("labor-costs", "hourly_cost", "work", "Labor cost per hour", "Average cost of an hour of work to employers",
                  "/labor-costs/", lambda v: f"€{v:.2f}", str)


def construction_month():
    from common import month_name
    return _topic("construction", "output_mom", "business", "Construction output, monthly change",
                  "Change in construction output on the previous month", "/construction/", _change, month_name)


def consumption_per_person():
    r = max((r for r in _rows("gdp/gdp_aic_pps_index.csv") if r["geo"] == "BG" and r["ppp_cat"] == "A01"),
            key=lambda r: r["period"])
    m = _meta("gdp/meta.json")
    return ("economy", "Consumption per person", f"{float(r['value']):.0f}%",
            f"Goods and services used per person as a share of the EU average, adjusted for prices, {r['period']}",
            eurostat_src(m["index"]["dataset"], m["retrieved"]), "/gdp-per-person/")


def vat_revenue():
    return _topic("taxes", "vat", "money", "VAT revenue", "VAT as a share of GDP", "/taxes/", pct, str)


def hospital_stays():
    return _topic("health", "hospital_stays", "society", "Hospital stays per 100 residents",
                  "Hospital stays of at least one night per 100 residents", "/health/", lambda v: f"{v / 1000:.1f}", str)


def heart_deaths():
    return _topic("health", "cause_heart", "society", "Deaths from heart and blood vessel diseases",
                  "Deaths per 100,000 people, adjusted for age", "/health/", lambda v: f"{v:.0f}", str)


def air_pollution_deaths():
    return _topic("health", "pm25_rate", "society", "Early deaths linked to air pollution",
                  "Early deaths linked to fine particles, per 100,000 people", "/health/", lambda v: f"{v:.0f}", str)


def smokers():
    return _topic("health", "smokers_T", "society", "Smokers", "Share of people aged 15 and over who smoke",
                  "/health/", lambda v: f"{v:.0f}%", str)


def _nsi_figure(folder: str, key: str, topic: str, name: str, label: str, path: str, fmt, file: str):
    """Newest figure of one series from fetch_nsi_tables.py."""
    r = max((r for r in _rows(f"{folder}/{folder}.csv") if r["series"] == key), key=lambda r: r["period"])
    m = _meta(f"{folder}/meta.json")
    prov = " (preliminary)" if "p" in r["status"] else ""
    from page_house_prices import q_short
    when = q_short(r["period"]) if "Q" in r["period"] else month_name(r["period"])
    return (topic, name, fmt(float(r["value"])), f"{label}, {when}{prov}",
            {"label": "NSI", "url": m["files"][file]["page"], "retrieved": m["retrieved"]}, path)


def trips_abroad():
    return _nsi_figure("nsi-trips", "out", "business", "Trips abroad", "Trips abroad by people living in Bulgaria",
                       "/tourism/", lambda v: f"{v:,.0f}", "TUR_1.1_Bul_pr_en.xlsx")


def foreign_visits():
    return _nsi_figure("nsi-trips", "in", "business", "Visits from abroad", "Visits to Bulgaria by foreigners",
                       "/tourism/", lambda v: f"{v:,.0f}", "TUR_1.3_For_pr_en.xlsx")


def electricity_generated():
    return _nsi_figure("nsi-energy", "power_gross", "prices", "Electricity generated", "Electricity generated in Bulgaria",
                       "/electricity-prices/", lambda v: f"{v:,.0f} GWh", "Energy-1.4.Electricity_en.xlsx")


def gas_delivered():
    return _nsi_figure("nsi-energy", "gas_use", "prices", "Natural gas used", "Natural gas delivered to users",
                       "/electricity-prices/", lambda v: f"{v:,.0f} million m³", "Energy-1.3.natural_gas_en.xlsx")


def economic_sentiment():
    return _topic("sentiment", "sentiment", "business", "Economic sentiment", "Economic sentiment, long-term average = 100",
                  "/business-climate/", lambda v: f"{v:.1f}", month_name)


def consumer_confidence():
    return _topic("sentiment", "consumers", "business", "Consumer confidence", "Hopeful answers minus gloomy ones",
                  "/business-climate/", lambda v: f"{v:.1f}".replace("-", "\u2212"), month_name)


def capacity_use():
    return _topic("sentiment", "capacity", "business", "Use of factory capacity", "Share of factory capacity in use",
                  "/business-climate/", pct, _quarter)


def service_producer_prices():
    import page_producer_prices as pp
    _n, _nm, serv, m, _e, _em = pp.load()
    s = serv[("all", "BG")]
    p = s[-1]["period"]
    return ("prices", "Prices of business services", pp.signed(pp.change(s, p)),
            f"Change in prices of services for businesses in a year, {_quarter(p)}",
            {"label": "NSI", "url": next(iter(m["files"].values()))["page"], "retrieved": m["retrieved"]}, "/producer-prices/")


def investment_position():
    return _topic("investment-position", "net_gdp", "money", "Net investment position",
                  "What Bulgaria owns abroad minus what it owes abroad, share of GDP",
                  "/external-debt-and-reserves/", lambda v: pct(v).replace("-", "\u2212"), _quarter)


def first_birth_age():
    return _topic("births", "first_birth_age", "people", "Mothers' age at first birth",
                  "Average age of women at the birth of their first child", "/births-and-families/",
                  lambda v: f"{v:.1f} years", str)


def outside_marriage():
    return _topic("births", "outside_marriage", "people", "Births outside marriage",
                  "Share of babies born outside marriage", "/births-and-families/", pct, str)


def online_shoppers():
    return _topic("online", "shopping", "society", "Online shoppers",
                  "People aged 16 to 74 who bought something online in the past three months", "/life-online/", pct, str)


def digital_skills():
    return _topic("online", "skills", "society", "Basic digital skills",
                  "People aged 16 to 74 with at least basic digital skills", "/life-online/", pct, str)


def recycled_materials():
    return _topic("waste", "circular_use", "society", "Recycled materials in the economy",
                  "Share of all materials used that comes from recycled waste", "/waste-and-recycling/", pct, str)


def municipal_waste():
    return _topic("waste", "municipal_waste", "society", "Municipal waste per person",
                  "Municipal waste per person in a year", "/waste-and-recycling/", lambda v: f"{v:.0f} kg", str)


def emissions_per_person():
    import page_emissions as pe
    by, m = pe.load()
    c = by[("per_head", "BG")][-1]
    return ("society", "Emissions per person", f"{c['value']:.1f} t", f"Metric tons of greenhouse gases per person, {c['period']}",
            eurostat_src(m["series"]["per_head"]["dataset"], m["retrieved"]), pe.PATH)


def gas_monthly():
    import page_gas as m
    rows = m.monthly()
    if not rows:
        return None
    r = rows[-1]
    return ("prices", "Monthly natural gas price, Sofia", m.short(r["home"]),
            f"Highest approved price for homes supplied by Overgas per kWh, before VAT, {month_name(r['period'])}",
            {"label": f"KEVR, Decision {r['decision']}", "url": r["url"], "retrieved": _meta("gas/kevr.json")["retrieved"]}, m.PATH + "#monthly")


def gas_business():
    from page_gas import months, short
    return _topic("gas", "business", "prices", "Natural gas price for businesses", "Natural gas for medium-sized businesses per kWh, before VAT",
                  "/natural-gas-prices/", lambda v: short(100 * v), months)


def home_owners():
    return _topic("housing", "owner", "people", "Home ownership", "People living in a home their household owns", "/housing-conditions/", pct, str)


def housing_costs():
    return _topic("housing", "cost_heavy", "people", "Heavy housing costs", "People in households that spend over 40% of income on housing",
                  "/housing-conditions/", pct, str)


def with_parents():
    return _topic("housing", "parents", "people", "Adults living with their parents", "People aged 25 to 34 who live with their parents",
                  "/housing-conditions/", pct, str)


def healthy_years():
    return _topic("quality", "healthy_years", "society", "Healthy life years",
                  "Years a newborn can expect to live without a limiting health problem", "/quality-of-life/", lambda v: f"{v:.1f}", str)


def courts_independent():
    return _topic("quality", "courts_good", "society", "Independence of courts",
                  "People who rate the independence of courts and judges as good", "/quality-of-life/", lambda v: f"{v:.0f}%", str)


def corruption_index():
    return _topic("quality", "corruption", "society", "Corruption Perceptions Index", "From 0 (highly corrupt) to 100 (very clean)",
                  "/quality-of-life/", lambda v: f"{v:.0f}", str)


def long_term_unemployment():
    return _topic("jobless", "long_term", "work", "Long-term unemployment",
                  "Share of the labor force out of work for a year or longer", "/unemployment/", pct, str)


def young_not_working():
    return _topic("jobless", "neet", "work", "Young people not in work or education",
                  "People aged 15 to 29 not in work, education or training", "/unemployment/", pct, str)


def exports_to_eu():
    return _topic("eu-trade", "exports", "economy", "Exports to the EU", "Share of exported goods that go to other EU countries",
                  "/trade-and-investment/", pct, str)


def trip_spending():
    return _nsi_figure("nsi-trip-spending", "total", "business", "Spending on trips", "Spent on tourist trips by people living in Bulgaria",
                       "/tourism/", lambda v: f"\u20ac{v / 1000:,.0f} million", "TUR_3.1.1_HSS_EUR_en.xlsx")


def proper_meal():
    return _pov("meal", "Cannot afford a proper meal",
                "Share of people who cannot afford a meal with meat, fish or a vegetarian equivalent every second day", pct)


def imf_growth():
    return _fc("imf", "gdp_growth", "IMF growth forecast")


def wb_growth():
    return _fc("wb", "gdp_growth", "World Bank growth forecast")


def ec_inflation():
    return _fc("ec", "inflation", "EC inflation forecast")


def renewable_electricity():
    import power_mix as pm
    if not pm.available():
        return None
    q = pm.load()
    p = pm.latest(q)
    return ("prices", "Renewable electricity", pct(pm.share(q, "renewables", "BG", p)),
            f"Share of electricity generation from renewable sources, {pm.q_short(p)}",
            eurostat_src(pm.DATASET, pm.meta()["retrieved"]), "/electricity-prices/")


def heating_sofia():
    import page_household_energy as m
    if not m.available():
        return None
    c = m.current()
    r = c["heat"]["sofia"]
    return ("prices", "District heating price, Sofia", f"€{m.heat_price(r):.2f}",
            "One megawatt-hour of heat, before VAT", {"label": f"KEVR, Decision {r['decision']}", "url": r["url"], "retrieved": c["kevr"]["retrieved"]}, m.PATH)


def bnb_growth():
    return _fc("bnb", "gdp_growth", "BNB growth forecast")


def bnb_inflation():
    return _fc("bnb", "inflation", "BNB inflation forecast")


def temporary_protection():
    import protection as m
    if not m.available():
        return None
    by, meta = m.load()
    p = m.latest(by)
    v = next(r["value"] for r in by[("people", "BG")] if r["period"] == p)
    return ("people", "People under temporary protection", whole(v),
            f"People under temporary protection in Bulgaria, nearly all from Ukraine, {month_name(p)}",
            eurostat_src("migr_asytpsm", meta["retrieved"]), "/migration/#temporary-protection")


def renewable_all_energy():
    import renewable_energy as m
    if not m.available():
        return None
    by, meta = m.load()
    y = m.latest(by)
    v = next(r["value"] for r in by[("overall", "BG")] if r["period"] == y)
    return ("prices", "Renewables in all energy", pct(v), f"Share of all energy used that came from renewable sources, {y}",
            eurostat_src(m.DATASET, meta["retrieved"]), "/electricity-prices/#all-energy")


EXTRAS = [heating_sofia, renewable_electricity, renewable_all_energy, core_inflation, nsi_cpi, euro_area_inflation, food_inflation, diesel, lpg,
          youth_unemployment, minimum_hourly, minimum_next, nsi_vacancies,
          births, deaths, natural_change, immigrants, emigrants, temporary_protection,
          gdp_euros, growth_quarter, gdp_quarter_euros, employment, hourly_labor_cost, construction_month,
          consumption_per_person, industry_annual, innovation_active, fdi_flow, fdi_stock,
          road_running, road_injured, speeding_deaths, drunk_drivers, scooter_accidents, murders, thefts, crime_month, convicted, convicted_teens, rail_accidents, rail_killed, arope, proper_meal, gini, poverty_line, vat_revenue, hospital_stays, heart_deaths, air_pollution_deaths, smokers, trips_abroad, foreign_visits, trip_spending, emissions_per_person, gas_monthly, gas_business, home_owners, housing_costs, with_parents, healthy_years, courts_independent, corruption_index, long_term_unemployment, young_not_working, exports_to_eu, electricity_generated, gas_delivered, economic_sentiment, consumer_confidence, capacity_use, service_producer_prices, investment_position, first_birth_age, outside_marriage, online_shoppers, digital_skills, recycled_materials, municipal_waste, bnb_growth, imf_growth, wb_growth, ec_inflation, bnb_inflation,
          sofia_city_population, region_unemployment_high, region_unemployment_low]


# The homepage tiles are named after their page; in a table of figures the figure's own name reads better.
FIGURE_NAMES = {"petrol": "Petrol price", "basket": "Shopping basket cost", "migration": "Net migration",
                "industry": "Industrial output, monthly change", "ai": "Companies using AI",
                "electricity": "Wholesale electricity price", "householdenergy": "Household electricity price",
                "farm": "Real farm income per worker", "trade": "Current account balance",
                "rail": "Rail accident rate", "road": "Road deaths", "crime": "Registered crimes", "euro": "Price rise since the euro", "inflation": "Annual inflation",
                "vacancies": "Job vacancy rate", "unemployment": "Unemployment rate",
                "health": "Life expectancy at birth", "education": "Early school leavers",
                "elections": "Election turnout", "tourism": "Tourist nights",
                "taxes": "Taxes as a share of GDP", "eumoney": "Money received from the EU", "waste": "Municipal waste recycled", "births": "Children per woman", "climate": "Business climate", "emissions": "Greenhouse gas emissions", "gas": "Natural gas price for homes", "housing": "Overcrowded homes", "quality": "Satisfaction with life", "producer": "Producer prices, change in a year", "online": "Internet use",
                "growth": "Economic growth, yearly", "laborcosts": "Labor costs, change in a year",
                "construction": "Construction output, change in a year",
                "houseprices": "House prices, change in a year", "poverty": "At-risk-of-poverty rate",
                "forecasts": "EC growth forecast",
                "provinces": "Gap in GDP per person between provinces"}


def rows(summaries: dict) -> list[dict]:
    """Every figure, in menu order (topic, then main figures first, then extras)."""
    import home
    import nav
    out = []
    for t in nav.TOPICS:
        for key, name, ic in home.TILES.get(t["id"], []):
            s = summaries.get(key)
            parts = home.tile_parts(key, s) if s else None
            if not parts:
                continue
            value, label, href = parts
            src = s.get("source")
            out.append({"topic": t["id"], "key": key, "name": FIGURE_NAMES.get(key, name), "icon": ic, "value": value, "label": label,
                        "sources": [src] if isinstance(src, dict) else list(src or []), "href": href,
                        "main": True, "summary": s})
    built = {r["href"].split("#")[0] for r in out}
    for fn in EXTRAS:
        try:
            got = fn()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            print(f"All numbers: left out {fn.__name__} ({exc})")
            continue
        if not got:
            continue
        topic, name, value, label, src, href = got
        if href.split("#")[0] not in built:
            continue  # the page it belongs to is not built
        out.append({"topic": topic, "key": fn.__name__, "name": name, "icon": "", "value": value, "label": label,
                    "sources": [src], "href": href, "main": False, "summary": None})
    order = {t["id"]: i for i, t in enumerate(nav.TOPICS)}
    out.sort(key=lambda r: (order[r["topic"]], not r["main"]))
    return out
