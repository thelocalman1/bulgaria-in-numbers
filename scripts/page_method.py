"""The /method/ page: every source, dataset code, update schedule and validation check.

Dataset codes and retrieval dates come from the data/*/meta.json files the fetch scripts
write, and the check thresholds are read from the fetch scripts themselves, so the page
cannot drift from what the pipeline actually does.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from common import ROOT

import fetch_basket
import fetch_cpi
import fetch_euro_prices
import fetch_farm
import fetch_elections
import fetch_education
import fetch_health
import fetch_tourism
import fetch_forecasts
import fetch_house_prices
import fetch_growth
import fetch_taxes
import fetch_waste
import fetch_labor_costs
import fetch_construction
import fetch_poverty
import fetch_food_inflation
import fetch_fuel
import fetch_gdp
import fetch_industry
import fetch_industry_nsi
import fetch_inflation
import fetch_innovation
import fetch_minimum_wage
import fetch_population
import fetch_public_finances as fpf
import fetch_electricity as fel
import fetch_pensions as fpe
import fetch_bnb_money as fbm
import read_ibex_inbox as rib
import fetch_rail
import fetch_road
import fetch_crime
import fetch_unemployment
import fetch_migration
import fetch_trade
import fetch_vacancies
import fetch_regions
import fetch_wages

DATA = ROOT / "data"
e = html.escape


def _minfin_meta() -> dict:
    import page_public_finances
    rows = page_public_finances.load_minfin()
    return {"retrieved": rows[-1]["read"]} if rows else {}


def _meta(rel: str) -> dict:
    p = DATA / rel
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def _num(x: float) -> str:
    return f"{x:g}"


def _pct(share: float) -> str:
    return f"{share * 100:g}%"


def sources() -> list[dict]:
    """One row per source the pipeline reads. 'meta' gives the retrieval date."""
    infl = _meta("inflation/meta.json")
    cpi = _meta("inflation/nsi_cpi_meta.json")
    wages = _meta("wages/meta.json")
    gdp = _meta("gdp/meta.json")
    inno = _meta("innovation/meta.json")
    cis = ", ".join(i.get("dataset", "") for i in inno.get("innovation", [])) or "inn_cis14_bas"
    return [
        {"page": ("Inflation", "/inflation/"), "inst": "Eurostat",
         "what": "Harmonised index of consumer prices (HICP), annual rate, all items",
         "code": infl.get("dataset", "prc_hicp_minr"),
         "when": "Monthly, final figure around the middle of the following month. We do not show the earlier flash estimate.",
         "meta": infl},
        {"page": ("Inflation", "/inflation/"), "inst": "National Statistical Institute (NSI)",
         "what": "National consumer price index (CPI), annual rate",
         "code": cpi.get("file", "CPI_1.4_EN.xlsx"),
         "when": "Monthly, in the middle of the month.", "meta": cpi},
        {"page": ("Inflation", "/inflation/"), "inst": "National Statistical Institute (NSI)",
         "what": "Price changes for single items (tomatoes, petrol and so on), read from the "
                 "monthly CPI press release, which publishes them only as text in a PDF",
         "code": "CPI press release (PDF)",
         "when": "Monthly, with the final CPI.", "meta": _meta("inflation/nsi_items.json")},
        {"page": ("Inflation", "/inflation/"), "inst": "Eurostat",
         "what": "Annual inflation (HICP) for every EU country, for the country ranking and the neighbors charts",
         "code": _meta("inflation/hicp_eu_meta.json").get("dataset", "prc_hicp_minr"),
         "when": "Monthly, with Eurostat's inflation releases.", "meta": _meta("inflation/hicp_eu_meta.json")},
        {"page": ("Wages", "/wages/"), "inst": "National Statistical Institute (NSI)",
         "what": "Average monthly wage of employees under a labor contract",
         "code": wages.get("nsi", {}).get("file", "Labour_1.1.2.1_EUR_EN.xlsx"),
         "when": "Quarterly, about six weeks after the quarter ends.", "meta": wages.get("nsi", {})},
        {"page": ("Wages", "/wages/"), "inst": "Eurostat",
         "what": "Average full-time adjusted salary per employee, for the EU comparison",
         "code": wages.get("eurostat", {}).get("dataset", "nama_10_fte"),
         "when": "Once a year.", "meta": wages.get("eurostat", {})},
        {"page": ("Wages", "/wages/"), "inst": "Eurostat",
         "what": "Monthly minimum wages in euros and purchasing power standards",
         "code": _meta("minimum-wage/meta.json").get("dataset", "earn_mw_cur"),
         "when": "Twice a year, for January and July.", "meta": _meta("minimum-wage/meta.json")},
        {"page": ("Wages", "/wages/"), "inst": "Council of Ministers, State Gazette",
         "what": "Minimum wage decrees, including amounts set for the coming year. Entered by "
                 "hand from the published decree.",
         "code": "Decree text", "when": "When a new decree is published, usually in the autumn.",
         "meta": {}},
        {"page": ("Unemployment", "/unemployment/"), "inst": "Eurostat",
         "what": "Unemployment rate from the Labour Force Survey, seasonally adjusted",
         "code": _meta("unemployment/meta.json").get("dataset", "une_rt_m"),
         "when": "Monthly, about a month after the month ends.", "meta": _meta("unemployment/meta.json")},
        {"page": ("Population", "/population/"), "inst": "Eurostat, from NSI data",
         "what": "Population on January 1, births, deaths and net migration",
         "code": _meta("population/meta.json").get("dataset", "demo_gind"),
         "when": "Once a year.", "meta": _meta("population/meta.json")},
        {"page": ("Migration", "/migration/"), "inst": "National Statistical Institute (NSI)",
         "what": "International migration by age and sex, and by citizenship of migrants",
         "code": f"{fetch_migration.AGE_FILE}, {fetch_migration.CIT_FILE}",
         "when": "Once a year, by the end of April.", "meta": _meta("migration/meta.json")},
        {"page": ("GDP per person", "/gdp-per-person/"), "inst": "Eurostat",
         "what": "GDP and actual individual consumption per person in purchasing power "
                 "standards, EU = 100",
         "code": gdp.get("index", {}).get("dataset", "prc_ppp_ind_1") if isinstance(gdp.get("index"), dict) else "prc_ppp_ind_1",
         "when": "Once a year, with revisions later in the year.", "meta": gdp},
        {"page": ("GDP per person", "/gdp-per-person/"), "inst": "Eurostat",
         "what": "GDP per person in euros",
         "code": gdp.get("money", {}).get("dataset", "nama_10_pc") if isinstance(gdp.get("money"), dict) else "nama_10_pc",
         "when": "Once a year.", "meta": gdp},
        {"page": ("Trade and investment", "/trade-and-investment/"), "inst": "Bulgarian National Bank (BNB)",
         "what": "Balance of payments, standard presentation, monthly",
         "code": fetch_trade.BOP_FILE, "when": "Monthly, about seven weeks after the month ends.",
         "meta": _meta("trade/meta.json")},
        {"page": ("Trade and investment", "/trade-and-investment/"), "inst": "Bulgarian National Bank (BNB)",
         "what": "Foreign direct investment in Bulgaria by kind and by investor country, and exports "
                 "and imports of goods by main trading partner",
         "code": "BNB statistical database (FDI_BPM6, FTRD)",
         "when": "Monthly; investment by country once a year.", "meta": _meta("trade/meta.json")},
        {"page": ("Government debt and budget", "/government-debt-and-budget/"), "inst": "Eurostat",
         "what": "Government debt (quarterly and yearly), budget balance, revenue, spending and spending "
                 "by function, as reported by the Ministry of Finance and NSI under EU rules",
         "code": f"{fpf.DEBT_Q[0]}, {fpf.EDP[0]}, {fpf.MAIN[0]}, {fpf.COFOG[0]}",
         "when": "Debt quarterly, about 16 weeks after the quarter ends; deficit in April and October.",
         "meta": _meta("public-finances/meta.json")},
        {"page": ("Government debt and budget", "/government-debt-and-budget/"), "inst": "Ministry of Finance",
         "what": "Monthly bulletin on budget execution and the consolidated fiscal programme (PDF). The "
                 "ministry's website blocks automatic downloads, so we download each month's file by hand "
                 "and code reads the figures from its text; the PDF is kept as an archived copy.",
         "code": "Месечен бюлетин за изпълнението на бюджета",
         "when": "Monthly, in the last working days of the following month.",
         "meta": _minfin_meta()},
        {"page": ("Government debt and budget", "/government-debt-and-budget/"),
         "inst": "International Monetary Fund (IMF)",
         "what": "World Economic Outlook forecasts of government debt and budget balance",
         "code": ", ".join(fpf.IMF_INDICATORS), "when": "Twice a year, in April and October.",
         "meta": _meta("public-finances/meta.json").get("imf", {})},
        {"page": ("Pensions", "/pensions/"), "inst": "National Social Security Institute (NOI)",
         "what": "Quarterly statistical bulletin \"Pensions\" (Excel): number of pensioners and average pension "
                 "by month, by kind of pension and by sex. Months with one-off Easter and Christmas supplements "
                 "use the figure without them, from the note under the table.",
         "code": "STATB<quarter><year>.xls", "when": "Quarterly, about two months after the quarter ends.",
         "meta": _meta("pensions/meta.json")},
        {"page": ("Pensions", "/pensions/"), "inst": "Eurostat",
         "what": "Spending on all pensions as a share of GDP, EU countries",
         "code": fpe.SPENDING[0], "when": "Once a year.",
         "meta": _meta("pensions/meta.json").get("spending", {})},
        {"page": ("Interest rates and loans", "/interest-rates-and-loans/"), "inst": "Bulgarian National Bank (BNB)",
         "what": "Interest rates on new loans and deposits in euros (households and companies), and loans "
                 "outstanding to households and companies",
         "code": f"{fbm.FILES['rates']}, {fbm.FILES['loans']}", "when": "Monthly, about four weeks after the month ends.",
         "meta": _meta("bnb-money/meta.json")},
        {"page": ("External debt and reserves", "/external-debt-and-reserves/"), "inst": "Bulgarian National Bank (BNB)",
         "what": "Gross external debt by sector and as a share of GDP, and official reserve assets (Part I of "
                 "the international reserves template)",
         "code": f"{fbm.FILES['debt']}, {fbm.FILES['debt_gdp']}",
         "when": "External debt monthly, about seven weeks after the month ends; reserves monthly.",
         "meta": _meta("bnb-money/meta.json")},
        {"page": ("Electricity prices", "/electricity-prices/"),
         "inst": "Independent Bulgarian Energy Exchange (IBEX)",
         "what": "Day-ahead market prices and volumes for each delivery period. The exchange's website blocks "
                 "automatic downloads and keeps only the last three months, so we export the file by hand each "
                 "month; code averages each day and keeps a dated copy.",
         "code": "Day-ahead market, historical data",
         "when": "Daily; we add each finished month early in the next month.",
         "meta": {"retrieved": max(rib.load())} if rib.load() else {}},
        {"page": ("Electricity prices", "/electricity-prices/"), "inst": "Ember (energy think tank, not official)",
         "what": "Monthly average wholesale prices from ENTSO-E data, for months before our IBEX files and for "
                 "neighboring countries. CC BY 4.0.",
         "code": "European wholesale electricity price data", "when": "Monthly.",
         "meta": _meta("electricity/meta.json").get("ember", {})},
        {"page": ("Electricity prices", "/electricity-prices/"), "inst": "Eurostat",
         "what": "Electricity prices for households (2,500 to 4,999 kWh, all taxes) and businesses "
                 "(500 to 1,999 MWh, excluding VAT)",
         "code": f"{fel.HOUSE[0]}, {fel.BUSINESS[0]}", "when": "Twice a year, about four months after each half-year.",
         "meta": _meta("electricity/meta.json")},
        {"page": ("Job vacancies", "/job-vacancies/"), "inst": "Eurostat",
         "what": "Job vacancy rate, industry, construction and services, not seasonally adjusted",
         "code": _meta("vacancies/meta.json").get("dataset", fetch_vacancies.DATASET),
         "when": "Quarterly, about 11 weeks after the quarter ends.", "meta": _meta("vacancies/meta.json")},
        {"page": ("Job vacancies", "/job-vacancies/"), "inst": "National Statistical Institute (NSI)",
         "what": "Job vacancies, occupied posts and job vacancy rate at the end of the quarter",
         "code": fetch_vacancies.NSI_FILE, "when": "Quarterly.",
         "meta": _meta("vacancies/meta.json").get("nsi", {})},
        {"page": ("Road safety", "/road-safety/"), "inst": "Eurostat",
         "what": "Road traffic deaths, number and per 100,000 inhabitants, and people killed by road "
                 "user and age",
         "code": f"{fetch_road.SDG_DS}, {fetch_road.WHO_DS}",
         "when": "Once a year, about ten months after the year ends.", "meta": _meta("road/meta.json")},
        {"page": ("Road safety", "/road-safety/"), "inst": "Ministry of Interior (MVR)",
         "what": "Monthly road accident reports: accidents with casualties, people killed and injured "
                 "since January, and the table by month (PDF, read with pdftotext)",
         "code": "Road Police statistics page", "when": "Monthly, in the first half of the next month.",
         "meta": _meta("road/meta.json").get("mvr", {})},
        {"page": ("Crime", "/crime/"), "inst": "Ministry of Interior (MVR)",
         "what": "Yearly police statistics workbook: crimes registered and solved since 2000, by kind "
                 "and by province",
         "code": "STAT_<year>.xlsx", "when": "Once a year, early in the next year.",
         "meta": _meta("crime/meta.json").get("mvr_yearly", {})},
        {"page": ("Crime", "/crime/"), "inst": "Ministry of Interior (MVR)",
         "what": "Monthly bulletin on the state of crime: all crimes registered, share solved and the "
                 "main kinds of crime (PDF, read with pdftotext)",
         "code": "Monthly bulletin PDF", "when": "Monthly, about six weeks after the month ends.",
         "meta": _meta("crime/meta.json").get("mvr_monthly", {})},
        {"page": ("Crime", "/crime/"), "inst": "Eurostat",
         "what": "Police-recorded offences per 100,000 inhabitants in every EU country",
         "code": fetch_crime.DS, "when": "Once a year.", "meta": _meta("crime/meta.json")},
        {"page": ("Provinces compared", "/provinces/"), "inst": "Eurostat",
         "what": "Population on January 1, population change rates and GDP per person (euros and "
                 "purchasing power) for the 28 provinces (NUTS 3)",
         "code": f"{fetch_regions.POP_DS}, {fetch_regions.CHANGE_DS}, {fetch_regions.GDP_DS}",
         "when": "Once a year; GDP per province about 14 months after the year ends.",
         "meta": _meta("regions/meta.json")},
        {"page": ("Provinces compared", "/provinces/"), "inst": "Eurostat",
         "what": "Unemployment rate (age 15 to 74) and employment rate (age 20 to 64) for the six "
                 "planning regions (NUTS 2), from the Labour Force Survey",
         "code": f"{fetch_regions.UNEMP_DS}, {fetch_regions.EMP_DS}",
         "when": "Once a year, in spring for the previous year.", "meta": _meta("regions/meta.json")},
        {"page": ("Rail safety", "/rail-safety/"), "inst": "Eurostat",
         "what": "Significant rail accidents and their victims, and train-kilometers, for the "
                 "accident rate per million train-km",
         "code": f"{fetch_rail.ACC_DS}, {fetch_rail.VIC_DS}, {fetch_rail.TKM_DS}",
         "when": "Once a year, in December for the previous year.", "meta": _meta("rail/meta.json")},
        {"page": ("Rail safety", "/rail-safety/"), "inst": "National Statistical Institute (NSI)",
         "what": "Railway accidents, persons killed and injured, and train-kilometres",
         "code": f"{fetch_rail.NSI_ACC}, {fetch_rail.NSI_TKM}", "when": "Once a year.",
         "meta": _meta("rail/meta.json").get("nsi", {})},
        {"page": ("Industrial production", "/industrial-production/"), "inst": "Eurostat",
         "what": "Industrial production volume index and monthly and yearly changes",
         "code": _meta("industry/meta.json").get("dataset", "sts_inpr_m"),
         "when": "Monthly, about six weeks after the month ends.", "meta": _meta("industry/meta.json")},
        {"page": ("Industrial production", "/industrial-production/"), "inst": "National Statistical Institute (NSI)",
         "what": "Industrial production, turnover and producer price indices",
         "code": _meta("industry/nsi_meta.json").get("file", "IND_IndProd_Index_SA_EN.xlsx"),
         "when": "Monthly.", "meta": _meta("industry/nsi_meta.json")},
        {"page": ("Farm productivity", "/farm-productivity/"), "inst": "Eurostat",
         "what": "Real farm income per full-time worker (indicator A), and the value of farm "
                 "output and value added",
         "code": f"{fetch_farm.IND_DS}, {fetch_farm.VAL_DS}",
         "when": "First estimate in December, revised the next spring and autumn.",
         "meta": _meta("farm/meta.json")},
        *[{"page": (name, path), "inst": "Eurostat", "what": what,
           "code": ", ".join(sorted({x.dataset for x in mod.SERIES})), "when": when,
           "meta": _meta(f"{folder}/meta.json")}
          for name, path, mod, folder, what, when in (
            ("Economic growth", "/economic-growth/", fetch_growth, "growth",
             "GDP growth, GDP in current prices and the number of people employed",
             "Quarterly, about ten weeks after the quarter ends, with later revisions."),
            ("Labor costs", "/labor-costs/", fetch_labor_costs, "labor-costs",
             "Labor cost index, and labor cost per hour worked in euros",
             "Quarterly, about 11 weeks after the quarter ends; the cost per hour once a year in spring."),
            ("Construction", "/construction/", fetch_construction, "construction",
             "Volume of production in construction", "Monthly, about seven weeks after the month ends."),
            ("Taxes", "/taxes/", fetch_taxes, "taxes",
             "Taxes and social security contributions, in total and by kind, as a share of GDP",
             "Once a year, at the end of October."),
            ("Waste and recycling", "/waste-and-recycling/", fetch_waste, "waste",
             "Municipal waste, recycling and landfill, and the share of recycled materials in the economy",
             "Once a year for each figure, in the autumn."),
            ("Health", "/health/", fetch_health, "health",
             "Life expectancy, health spending, out-of-pocket payments, infant mortality, hospital stays, unmet need for "
             "care and doctors per 100,000 people", "Once a year for each figure, at different times."),
            ("Education", "/education/", fetch_education, "education",
             "Early leavers from education and training, degree holders aged 25 to 34, adult learning "
             "and government spending on education", "Once a year; the survey figures each spring."),
            ("Tourism", "/tourism/", fetch_tourism, "tourism",
             "Nights spent and guest arrivals at tourist accommodation, by guests from abroad and from "
             "Bulgaria, and nights per 1,000 residents", "Monthly, about two months after the month ends."))],
        {"page": ("Elections", "/elections/"), "inst": "Central Election Commission (CIK)",
         "what": "National results and protocol of each vote for the National Assembly, President and "
                 "European Parliament since 2021",
         "code": "results.cik.bg, national results pages", "when": "After each national election.",
         "meta": _meta("elections/meta.json")},
        {"page": ("House prices", "/house-prices/"), "inst": "Eurostat",
         "what": "House price index for all, new and existing dwellings, compiled in Bulgaria by NSI",
         "code": fetch_house_prices.DATASET,
         "when": "Quarterly, about three months after the quarter ends.",
         "meta": _meta("house-prices/meta.json")},
        {"page": ("Poverty and inequality", "/poverty-and-inequality/"), "inst": "Eurostat",
         "what": "EU survey on income and living conditions (EU-SILC), carried out in Bulgaria by NSI: "
                 "poverty rates, poverty lines, deprivation and income inequality",
         "code": ", ".join(dict.fromkeys(s[0] for s in fetch_poverty.SPECS.values())),
         "when": "Once a year; Bulgaria's figures usually come out in the spring after the survey year.",
         "meta": _meta("poverty/meta.json")},
        {"page": ("Economic forecasts", "/economic-forecasts/"), "inst": "European Commission",
         "what": "AMECO database, which carries the Commission's economic forecast",
         "code": ", ".join(c.split(".")[-1] for c, _h in fetch_forecasts.AMECO_CODES.values()),
         "when": "Spring and autumn.", "meta": _meta("forecasts/meta.json")},
        {"page": ("Economic forecasts", "/economic-forecasts/"), "inst": "International Monetary Fund (IMF)",
         "what": "World Economic Outlook forecasts", "code": ", ".join(fetch_forecasts.IMF_INDICATORS),
         "when": "Twice a year, in April and October.", "meta": _meta("forecasts/meta.json")},
        {"page": ("Economic forecasts", "/economic-forecasts/"), "inst": "World Bank",
         "what": "Global Economic Prospects growth forecast", "code": "NYGDPMKTPKDZ (source 27)",
         "when": "Twice a year, in January and June.", "meta": _meta("forecasts/meta.json")},
        {"page": ("Innovation and AI", "/innovation-and-ai/"), "inst": "Eurostat",
         "what": "Share of companies with 10 or more staff that use AI",
         "code": inno.get("ai", {}).get("dataset", "isoc_e_aits"),
         "when": "Once a year.", "meta": inno},
        {"page": ("Innovation and AI", "/innovation-and-ai/"), "inst": "Eurostat",
         "what": "Community Innovation Survey, share of innovative companies",
         "code": cis, "when": "Every two years.", "meta": inno},
        {"page": ("Fuel prices", "/fuel-prices/"), "inst": "European Commission, DG Energy",
         "what": "Weekly Oil Bulletin, pump prices of petrol, diesel and LPG with taxes",
         "code": "Weekly Oil Bulletin price history (XLSX)",
         "when": "Weekly, with prices as of each Monday.", "meta": _meta("fuel/meta.json")},
        {"page": ("Fuel prices", "/fuel-prices/"), "inst": "Eurostat",
         "what": "Yearly change in fuel prices, HICP categories CP0722 (all fuels), CP07221 (diesel) and CP07222 (petrol)",
         "code": "prc_hicp_minr", "when": "Monthly.", "meta": _meta("fuel-hicp/meta.json")},
        {"page": ("Shopping basket", "/shopping-basket/"), "inst": "Commission for Consumer Protection (KZP)",
         "what": "Kolko struva open data, shelf prices reported by retail chains",
         "code": "Daily open data archive (ZIP)", "when": "Daily.", "meta": _meta("basket/meta.json")},
        {"page": ("Shopping basket", "/shopping-basket/"), "inst": "Eurostat",
         "what": "Food and non-alcoholic beverages inflation, HICP category CP01",
         "code": _meta("basket/food_meta.json").get("dataset", "prc_hicp_minr"),
         "when": "Monthly.", "meta": _meta("basket/food_meta.json")},
        {"page": ("Shopping basket", "/shopping-basket/"), "inst": "Eurostat",
         "what": "Household spending on food per person",
         "code": _meta("basket/food_spending_meta.json").get("dataset", "nama_10_cp18"),
         "when": "Once a year.", "meta": _meta("basket/food_spending_meta.json")},
        {"page": ("Prices since the euro", "/prices-since-euro/"), "inst": "Eurostat",
         "what": "HICP index levels by spending category (2025 = 100), Bulgaria, euro area and Croatia",
         "code": _meta("euro-prices/meta.json").get("dataset", "prc_hicp_minr"),
         "when": "Monthly.", "meta": _meta("euro-prices/meta.json")},
        {"page": ("Prices since the euro", "/prices-since-euro/"), "inst": "European Central Bank",
         "what": "Published estimate of the euro changeover's effect on prices. Entered by hand "
                 "from the ECB text.",
         "code": "ECB blog, April 9, 2026", "when": "Fixed.", "meta": {}},
    ]


def checks() -> list[tuple[str, str]]:
    """(indicator, plain-English list of what stops publication), thresholds from the code."""
    i, c, w, u, m = fetch_inflation, fetch_cpi, fetch_wages, fetch_unemployment, fetch_minimum_wage
    p, g, f, b, x = fetch_population, fetch_gdp, fetch_fuel, fetch_basket, fetch_euro_prices
    fi = fetch_food_inflation
    return [
        ("Inflation (Eurostat HICP)",
         f"The annual rate moves more than {_num(i.MAX_MONTHLY_JUMP)} percentage points from one month "
         f"to the next, a final figure is revised by more than {_num(i.MAX_REVISION)} point, a month "
         f"that was published disappears, or the newest month is more than "
         f"{i.MAX_STALENESS_DAYS} days old."),
        ("Inflation (NSI CPI)",
         f"A rate outside {_num(c.VALUE_RANGE[0])}% to {_num(c.VALUE_RANGE[1])}%, a move of more than "
         f"{_num(c.MAX_JUMP)} points in a month, or a revision of more than {_num(c.MAX_REVISION)} point "
         f"to a final figure."),
        ("Food inflation",
         f"A move of more than {_num(fi.MAX_JUMP)} points in a month or a revision of more than "
         f"{_num(fi.MAX_REVISION)} points to a final figure."),
        ("Average wage",
         f"A wage outside €{w.WAGE_RANGE[0]:,} to €{w.WAGE_RANGE[1]:,} a month, a change of more than "
         f"{_pct(w.MAX_QQ_CHANGE)} from one quarter to the next, or a revision of more than "
         f"{_pct(w.MAX_REVISION)} to a published quarter."),
        ("Minimum wage",
         f"A change of more than {_pct(m.MAX_STEP)} between half-years, or a Eurostat figure that "
         f"differs from the decree by more than €{_num(m.DECREE_TOLERANCE)}."),
        ("Unemployment",
         f"The rate moves more than {_num(u.MAX_JUMP)} points in a month, or a published month is "
         f"revised by more than {_num(u.MAX_REVISION)} points."),
        ("Population",
         f"A population outside {p.BG_POP_RANGE[0] / 1e6:g} to {p.BG_POP_RANGE[1] / 1e6:g} million, "
         f"a change of more than {_pct(p.MAX_POP_CHANGE)} in a year, or a revision of more than "
         f"{_pct(p.MAX_REVISION)}."),
        ("Migration",
         f"Arrivals or departures outside {fetch_migration.FLOW_RANGE[0]:,} to "
         f"{fetch_migration.FLOW_RANGE[1]:,} a year, net migration that is not arrivals minus "
         f"departures, two NSI files that disagree, or a revision of more than "
         f"{_pct(fetch_migration.MAX_REVISION)} to a published year."),
        ("Trade and investment",
         f"Monthly goods exports or imports outside EUR {fetch_trade.GOODS_RANGE[0]:,} to "
         f"{fetch_trade.GOODS_RANGE[1]:,} million, investment parts that do not add up to the total, "
         f"investment by country that does not match the total, trade and balance of payments goods "
         f"figures more than 30% apart, a revision of more than {_pct(fetch_trade.MAX_REVISION)} to a "
         f"month more than two years old, or a newest month more than {fetch_trade.MAX_STALENESS_DAYS} days old."),
        ("GDP per person",
         f"A move of more than {_num(g.MAX_JUMP)} index points in a year, or a revision of more than "
         f"{_num(g.MAX_REVISION)} points."),
        ("Government debt and budget",
         f"Debt outside {_num(fpf.DEBT_RANGE[0])}% to {_num(fpf.DEBT_RANGE[1])}% of GDP, a budget balance outside "
         f"{_num(fpf.BALANCE_RANGE[0])}% to {_num(fpf.BALANCE_RANGE[1])}%, a move in Bulgarian debt of more than "
         f"{_num(fpf.MAX_DEBT_JUMP_Q)} points in a new quarter, a revision of more than {_num(fpf.MAX_REVISION)} "
         f"points, or a newest quarter more than {fpf.MAX_STALENESS_DAYS} days old."),
        ("Pensions",
         f"An average pension outside €{_num(fpe.AVG_RANGE[0])} to €{_num(fpe.AVG_RANGE[1])}, a number of pensioners "
         f"outside {fpe.PENSIONERS_RANGE[0]:,} to {fpe.PENSIONERS_RANGE[1]:,}, a move of more than "
         f"{_pct(fpe.MAX_MONTH_JUMP)} between months, a month with a one-off supplement but no figure without it, "
         f"or a newest month more than {fpe.MAX_STALENESS_DAYS} days old."),
        ("Interest rates and loans",
         f"A rate outside {_num(fbm.RATE_RANGE[0])}% to {_num(fbm.RATE_RANGE[1])}%, a move of more than "
         f"{_num(fbm.MAX_RATE_JUMP)} points in a month since 2015, a change in loans outstanding of more than "
         f"{_pct(fbm.MAX_LOAN_JUMP)} in a month over the last two years, or a newest month more than "
         f"{fbm.MAX_STALENESS_DAYS} days old."),
        ("External debt and reserves",
         f"External debt outside EUR {fbm.DEBT_RANGE[0]:,.0f} to {fbm.DEBT_RANGE[1]:,.0f} million, sectors that do "
         f"not add up to the total, reserves outside EUR {fbm.RESERVES_RANGE[0]:,.0f} to "
         f"{fbm.RESERVES_RANGE[1]:,.0f} million, or a newest month more than {fbm.MAX_STALENESS_DAYS} days old."),
        ("Electricity prices",
         f"An exchange price outside €{_num(rib.PRICE_RANGE[0])} to €{_num(rib.PRICE_RANGE[1])} per MWh, a day "
         f"without a full set of delivery periods, a monthly average outside €{_num(fel.WHOLESALE_RANGE[0])} to "
         f"€{_num(fel.WHOLESALE_RANGE[1])}, a consumer price outside €{_num(fel.PRICE_RANGE[0])} to "
         f"€{_num(fel.PRICE_RANGE[1])} per kWh, or a newest half-year more than {fel.MAX_STALENESS_DAYS} days old."),
        ("Job vacancies",
         f"A rate outside {_num(fetch_vacancies.RATE_RANGE[0])}% to {_num(fetch_vacancies.RATE_RANGE[1])}%, "
         f"a move of more than {_num(fetch_vacancies.MAX_JUMP)} points in a new quarter, a revision of more "
         f"than {_num(fetch_vacancies.MAX_REVISION)} point, or a newest quarter more than "
         f"{fetch_vacancies.MAX_STALENESS_DAYS} days old."),
        ("Road safety",
         f"Bulgarian road deaths outside {fetch_road.BG_DEATHS_RANGE[0]} to {fetch_road.BG_DEATHS_RANGE[1]} a year, "
         f"a rate outside {fetch_road.BG_RATE_RANGE[0]} to {fetch_road.BG_RATE_RANGE[1]} per 100,000, a revision "
         f"of more than {_pct(fetch_road.MAX_REVISION)}, or no figure for the last {fetch_road.MAX_STALENESS_YEARS} "
         f"years. The Ministry of Interior's monthly table must add up to its running totals."),
        ("Crime",
         f"A yearly total outside {fetch_crime.BG_TOTAL_RANGE[0]:,} to {fetch_crime.BG_TOTAL_RANGE[1]:,}, a "
         f"monthly total outside {fetch_crime.BG_MONTH_RANGE[0]:,} to {fetch_crime.BG_MONTH_RANGE[1]:,}, a "
         f"yearly workbook whose total does not match its own series, or a revision of more than "
         f"{_pct(fetch_crime.MAX_REVISION)} to a Eurostat count."),
        ("Provinces compared",
         f"A province missing from the newest year, provinces that do not add up to the national "
         f"population within {_pct(fetch_regions.POP_SUM_TOLERANCE)}, GDP per person outside "
         f"{_num(fetch_regions.GDP_PCT_RANGE[0])}% to {_num(fetch_regions.GDP_PCT_RANGE[1])}% of the EU average, "
         f"a revision of more than {_pct(fetch_regions.MAX_POP_REVISION)} to a population or "
         f"{_pct(fetch_regions.MAX_GDP_REVISION)} to GDP per person, or a newest population year more than "
         f"{fetch_regions.MAX_POP_AGE_YEARS} years old."),
        ("Rail safety",
         f"Bulgarian accidents outside {fetch_rail.BG_ACC_RANGE[0]} to {fetch_rail.BG_ACC_RANGE[1]} a year, "
         f"train-km outside {fetch_rail.BG_TKM_RANGE[0] / 1000:g} to {fetch_rail.BG_TKM_RANGE[1] / 1000:g} "
         f"million, a revision of more than {_pct(fetch_rail.MAX_REVISION)}, or no figure for the last "
         f"{fetch_rail.MAX_STALENESS_YEARS} years."),
        ("Industrial production",
         f"A Bulgarian monthly change of more than {_num(fetch_industry.MAX_BG_MONTHLY)}% in a new month, "
         f"a revision of more than {_num(fetch_industry.MAX_REVISION)} index points, or a newest month "
         f"more than {fetch_industry.MAX_STALENESS_DAYS} days old. The NSI workbooks get the same checks "
         f"(limit {_num(fetch_industry_nsi.MAX_TOTAL_MONTHLY)}%)."),
        ("Farm productivity",
         f"An index outside {_num(fetch_farm.INDEX_RANGE[0])} to {_num(fetch_farm.INDEX_RANGE[1])} "
         f"(2015 = 100), a yearly change outside {_num(fetch_farm.CHANGE_RANGE[0] - 100)}% to "
         f"+{_num(fetch_farm.CHANGE_RANGE[1] - 100)}%, or a revision of more than "
         f"{_num(fetch_farm.MAX_REVISION)} index points."),
        ("Economic growth, labor costs and construction",
         f"A stored Bulgarian figure that is revised by more than {_num(fetch_growth.MAX_REVISION)} points "
         f"(economic growth), {_num(fetch_labor_costs.MAX_REVISION)} points (labor costs) or "
         f"{_num(fetch_construction.MAX_REVISION)} points (construction), a stored figure that disappears, a "
         "value outside a plausible range, or a newest period that is older than expected."),
        ("Taxes, waste and recycling",
         f"A stored Bulgarian figure that is revised by more than {_num(fetch_taxes.MAX_REVISION)} points of GDP "
         f"(taxes) or {_num(fetch_waste.MAX_REVISION)} points (recycling shares), a stored figure that disappears, "
         "a value outside a plausible range, or a newest year that is older than expected."),
        ("Health, education and tourism",
         "A value outside the range set for each figure (for example life expectancy outside "
         f"{_num(fetch_health.LIFE_RANGE[0])} to {_num(fetch_health.LIFE_RANGE[1])} years), a Bulgarian "
         "figure that is older than expected, a stored figure that disappears, or a large revision "
         f"(for example more than {_num(fetch_education.MAX_REVISION)} points for the education shares)."),
        ("Elections",
         "A vote whose count is not complete is left out until it is. A turnout outside "
         f"{_num(fetch_elections.TURNOUT_RANGE[0])}% to {_num(fetch_elections.TURNOUT_RANGE[1])}%, seats "
         "that do not add up to the size of the parliament, vote shares that do not add up to 100%, or a "
         "stored election that disappears."),
        ("House prices",
         f"A yearly change outside {_num(fetch_house_prices.ANNUAL_RANGE[0])}% to "
         f"+{_num(fetch_house_prices.ANNUAL_RANGE[1])}%, a jump of more than "
         f"{_num(fetch_house_prices.MAX_BG_JUMP)} points in Bulgaria's yearly rate in a new quarter, a revision "
         f"of more than {_num(fetch_house_prices.MAX_REVISION)} points, or a newest quarter more than "
         f"{fetch_house_prices.MAX_STALENESS_DAYS} days old."),
        ("Poverty and inequality",
         f"Any figure outside its plausible range, a revision of more than "
         f"{_num(fetch_poverty.MAX_REVISION_PC)} points to a stored Bulgarian rate (Gini "
         f"{_num(fetch_poverty.MAX_REVISION['gini'])}, S80/S20 {_num(fetch_poverty.MAX_REVISION['s80s20'])}, "
         f"euro amounts 10%), or no survey in the last {fetch_poverty.MAX_STALENESS_YEARS} years."),
        ("Economic forecasts",
         f"A source with no forecast published in the last {fetch_forecasts.MAX_VINTAGE_DAYS} days, or a "
         f"figure outside its plausible range (growth {_num(fetch_forecasts.RANGES['gdp_growth'][0])}% to "
         f"+{_num(fetch_forecasts.RANGES['gdp_growth'][1])}%). If one source cannot be read, the last stored "
         f"copy of it stays."),
        ("Innovation and AI",
         f"A revision of more than {_num(fetch_innovation.MAX_REVISION)} points to a published figure."),
        ("Fuel prices",
         f"A price outside €{f.RANGE[0]:.2f} to €{f.RANGE[1]:.2f} a liter, a weekly move of more than "
         f"€{f.MAX_JUMP['petrol']:.2f} for petrol or diesel or €{f.MAX_JUMP['lpg']:.2f} for LPG, or "
         f"a revision of more than {_pct(f.MAX_REVISION)}."),
        ("Shopping basket",
         f"Any item without a price, an item outside €{b.ITEM_RANGE[0]:.2f} to €{b.ITEM_RANGE[1]:.0f}, "
         f"an item whose median price moves more than {_pct(b.MAX_ITEM_JUMP)} in a day, or a basket "
         f"total that moves more than {_pct(b.MAX_TOTAL_JUMP)}."),
        ("Prices since the euro",
         f"The all-items index moves more than {_num(x.MAX_MONTHLY_MOVE)}% in a month, or a final "
         f"index level is revised by more than {_num(x.MAX_REVISION)}%."),
    ]


def body(fmt_date) -> str:
    groups: dict[tuple[str, str], list[str]] = {}
    for s in sources():
        got = s["meta"].get("retrieved", "")
        code = e(s["code"]) if " " in s["code"] else f'<code>{e(s["code"])}</code>'
        when = f"Last retrieved {e(fmt_date(got))}." if got else "Entered by hand."
        groups.setdefault(s["page"], []).append(
            f'      <dt>{e(s["inst"])}</dt><dd>{e(s["what"].rstrip("."))}.<br>Dataset or file: '
            f'{code}. Changes: {e(s["when"][0].lower() + s["when"][1:])} {when}</dd>')
    rows = [f'    <h3><a href="{path}">{e(name)}</a></h3>\n    <dl>\n' + "\n".join(items) + "\n    </dl>"
            for (name, path), items in groups.items()]
    check_rows = "\n".join(f"      <dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in checks())
    return f"""
<article class="indicator">
  <h1>How we get the numbers</h1>
  <p class="lead">Every figure on this site is downloaded from an official source and put on the
  page by a program. Nobody types the numbers in, with two exceptions that are listed below. This
  page explains which sources we use, how often they change, and what we check before anything
  is published.</p>

  <section class="block">
    <h2>The daily update</h2>
    <p>The program runs four times a day, at about 11:20, 12:30, 15:00 and 20:00 Sofia time. The
    first two runs follow the usual release times of the National Statistical Institute and
    Eurostat, both around 11:00, and the scheduler can start a run up to an hour or so late. Each run downloads every source, checks it, saves the figures
    with the date they were retrieved, and rebuilds the pages, charts, tables and CSV downloads.
    Only files that changed are uploaded. If a source has not published anything new, the site
    stays as it is.</p>
    <p>The sentences around the figures are written as templates and filled in by the program.
    A sentence such as "prices rose 6.0% in a year" changes only when the official figure
    changes, and words like "highest since" are worked out from the full data series.</p>
  </section>

  <section class="block">
    <h2>Sources and dataset codes</h2>
    <p>Each indicator page also names its source, the dataset, the period covered and the date we
    retrieved it, with a link to the original data. This list collects them in one place.
    The retrieval date is the last time the figures were downloaded and saved.</p>
{chr(10).join(rows)}
    <p>For comparisons with other EU countries we use Eurostat's harmonised index of consumer
    prices (HICP), which is measured the same way across the EU. The National Statistical
    Institute's national CPI uses different weights, so the two rates can differ. The inflation
    page shows both and says which is which. Articles in the <a href="/latest/">Latest</a>
    section list their own sources at the end of each piece.</p>
  </section>

  <section class="block">
    <h2>What we check before publishing</h2>
    <p>A figure goes on the site only if it passes a set of checks. If a download fails, a file
    cannot be read, or a value looks implausible, the program publishes nothing new for that
    indicator. The last good figures stay on the page, and we get an alert to look at the
    original source by hand. Most indicators are checked separately, so a problem with fuel prices,
    for example, only holds back the fuel page.</p>
    <p>Every source is checked for the same basics. The download must arrive in full, Bulgaria
    must be in it, the values must fall within a sensible range, and the newest period must not
    be too old. Beyond that, each indicator has limits on how far a figure may move:</p>
    <dl>
{check_rows}
    </dl>
    <p>Hitting a limit does not mean a figure is wrong. The first time the program ran, it flagged
    the jump in Bulgaria's inflation between March and April 2026. We checked it against Eurostat's
    release and news reports, and it was real. When a source itself publishes a figure that is far out
    of line, we show it as published, mark it, and explain why on the page.</p>
  </section>

  <section class="block">
    <h2>Figures entered by hand</h2>
    <p>Two kinds of figure are typed in from documents rather than downloaded, because no data
    file exists for them. Minimum wage amounts come from the Council of Ministers decrees
    published in the State Gazette, and the program compares them with Eurostat's figures once
    Eurostat publishes them. The European Central Bank's estimate of the euro changeover's effect
    on prices is taken from the ECB's own text. Both are marked where they appear.</p>
    <p>NSI publishes the price changes of single items, such as tomatoes or petrol, only as
    sentences in its monthly press release. The program reads them from the release PDF. If the
    layout of the PDF changes and the items cannot be read, nothing is published and we check the
    release by hand.</p>
  </section>

  <section class="block">
    <h2>Revisions and corrections</h2>
    <p>Statistical offices revise their figures as better data comes in. When they do, our pages
    follow the latest official numbers. For inflation we wait for the final figure and leave out
    the flash estimates that Eurostat and NSI publish a few weeks earlier. These revisions are
    not corrections.</p>
    <p>When we make a mistake ourselves, in a figure, a chart or the text, we fix it and record
    the change with its date on the <a href="/corrections/">corrections page</a>. If you spot
    something that looks wrong, please <a href="/contact/">tell us</a>. How we use AI to build the
    site is explained on <a href="/about/">How this site is made</a>.</p>
  </section>
</article>
"""


def build(page, fmt_date) -> dict[str, str]:
    return {"method/index.html": page(
        "How we get the numbers | Bulgaria in Numbers",
        "Every source and dataset code behind Bulgaria in Numbers, how often each one is "
        "updated, and the checks every figure passes before it is published.",
        "/method/", body(fmt_date))}
