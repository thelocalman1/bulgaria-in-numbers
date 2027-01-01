"""Search engine and link preview tags, structured data, sitemap.xml and robots.txt.

head() is called by build_site.page() for every page. It adds Open Graph and Twitter tags
(title, description, URL, preview image) and schema.org JSON-LD: WebSite and Organization on
the homepage, Dataset on each indicator page.

finalize() runs as its own step after the chart PNGs are made (python scripts/seo.py). It
points any preview image that was not made at the default image, drops CSV downloads from the
Dataset markup if the file is missing, and writes sitemap.xml and robots.txt from the pages that
were actually built. Pages with <meta name="robots" content="noindex"> stay out of the sitemap.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SITE_DIR  # noqa: E402
from eurostat_titles import TITLES  # noqa: E402

SITE_URL = "https://bulgariainnumbers.eu"
SITE_NAME = "Bulgaria in Numbers"
DEFAULT_IMAGE = "/assets/og-default.png"   # 1200x630, in site_static
DEFAULT_IMAGE_ALT = "Bulgaria in Numbers logo: three bars in white, green and red on blue"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
# Eurostat's own reuse terms: free reuse with the source acknowledged, with a few exceptions.
EUROSTAT_LICENSE = "https://ec.europa.eu/eurostat/help/copyright-notice"

EUROSTAT = {"@type": "Organization", "name": "Eurostat", "url": "https://ec.europa.eu/eurostat"}
BNB = {"@type": "Organization", "name": "Bulgarian National Bank", "url": "https://www.bnb.bg"}
MVR = {"@type": "Organization", "name": "Ministry of Interior of Bulgaria", "url": "https://www.mvr.bg"}
NOI = {"@type": "Organization", "name": "National Social Security Institute of Bulgaria", "url": "https://www.nssi.bg"}
NSI = {"@type": "Organization", "name": "National Statistical Institute of Bulgaria", "url": "https://www.nsi.bg/en"}
EC = {"@type": "Organization", "name": "European Commission", "url": "https://energy.ec.europa.eu"}
CIK = {"@type": "Organization", "name": "Central Election Commission (Bulgaria)", "url": "https://www.cik.bg"}
ECFIN = {"@type": "Organization", "name": "European Commission", "url": "https://economy-finance.ec.europa.eu"}
IMF = {"@type": "Organization", "name": "International Monetary Fund", "url": "https://www.imf.org"}
WB = {"@type": "Organization", "name": "World Bank", "url": "https://www.worldbank.org"}
KZP = {"@type": "Organization", "name": "Commission for Consumer Protection (Bulgaria)", "url": "https://kolkostruva.bg"}


def databrowser(code: str) -> str:
    return f"https://ec.europa.eu/eurostat/databrowser/view/{code}/default/table?lang=en"


# One entry per indicator page. The descriptions are fixed text with no figures, so they never
# go stale and never need a number checked. "chart" is the embed slug whose PNG is the preview.
DATASETS = {
    "/inflation/": {
        "name": "Annual inflation in Bulgaria and the euro area (HICP)",
        "description": "Monthly annual rate of change of the Harmonised Index of Consumer Prices (HICP) "
                       "for Bulgaria, the euro area and the EU, from Eurostat, updated daily by code.",
        "keywords": ["inflation", "consumer prices", "HICP", "Bulgaria", "euro area"],
        "sources": [(EUROSTAT, "prc_hicp_minr")],
        "csv": ["inflation-hicp-annual-rate.csv", "core-inflation.csv"],
        "chart": "inflation",
    },
    "/wages/": {
        "name": "Average and minimum wage in Bulgaria",
        "description": "Quarterly average gross monthly wage in Bulgaria from the National Statistical "
                       "Institute, the monthly minimum wage, and comparisons with other EU countries "
                       "from Eurostat, in euros.",
        "keywords": ["wages", "average wage", "minimum wage", "salaries", "Bulgaria", "EU"],
        "sources": [(NSI, "https://www.nsi.bg/en/statistical-data/179/570"),
                    (EUROSTAT, "nama_10_fte"), (EUROSTAT, "earn_mw_cur")],
        "csv": ["average-wage-quarterly.csv", "eu-salary-full-time.csv",
                "minimum-wage-eu.csv", "minimum-wage-decrees.csv"],
        "chart": "average-wage",
    },
    "/unemployment/": {
        "name": "Unemployment rate in Bulgaria and the EU",
        "description": "Monthly seasonally adjusted unemployment rate for Bulgaria compared with the EU "
                       "and the euro area, from the Eurostat labour force survey series.",
        "keywords": ["unemployment", "jobs", "labour market", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "une_rt_m"), (EUROSTAT, "sdg_08_40"), (EUROSTAT, "sdg_08_20")],
        "csv": ["unemployment-rate.csv", "long-term-unemployment.csv"],
        "chart": "unemployment",
    },
    "/population/": {
        "name": "Population of Bulgaria, births and deaths",
        "description": "Population of Bulgaria on January 1 of each year, with live births, deaths "
                       "and net migration, from Eurostat demographic data.",
        "keywords": ["population", "demography", "births", "deaths", "migration", "Bulgaria"],
        "sources": [(EUROSTAT, "demo_gind")],
        "csv": ["population-change.csv"],
        "chart": "population",
    },
    "/migration/": {
        "name": "International migration to and from Bulgaria",
        "description": "People who moved to Bulgaria from abroad and people who moved away each year "
                       "by citizenship and age, from the National Statistical Institute, "
                       "with net migration per thousand residents in every EU country and people under "
                       "temporary protection from Eurostat.",
        "keywords": ["migration", "emigration", "immigration", "net migration", "Ukraine", "temporary protection", "Bulgaria", "EU"],
        "sources": [(NSI, "https://www.nsi.bg/en/statistical-data/208"), (EUROSTAT, "demo_gind"),
                    (EUROSTAT, "migr_asytpsm"), (EUROSTAT, "migr_asytpspop")],
        "csv": ["migration-international.csv", "migration-by-citizenship.csv", "migration-by-age.csv",
                "temporary-protection.csv"],
        "chart": "migration",
    },
    "/gdp-per-person/": {
        "name": "GDP per person in Bulgaria compared with the EU (PPS)",
        "description": "Gross domestic product per person in Bulgaria in purchasing power standards, "
                       "as an index of the EU average, with actual individual consumption, from Eurostat.",
        "keywords": ["GDP per capita", "PPS", "purchasing power", "living standards", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "prc_ppp_ind_1"), (EUROSTAT, "nama_10_pc")],
        "csv": ["gdp-aic-pps-index.csv", "gdp-per-person.csv"],
        "chart": "gdp-per-person",
    },
    "/trade-and-investment/": {
        "name": "Bulgaria's balance of payments, foreign direct investment and trade partners",
        "description": "Bulgaria's current account, exports and imports of goods and services, foreign "
                       "direct investment by month, year and investor country, and the main trading "
                       "partners, from the Bulgarian National Bank.",
        "keywords": ["balance of payments", "current account", "foreign direct investment", "FDI",
                     "exports", "imports", "trade", "Bulgaria"],
        "sources": [(BNB, "https://www.bnb.bg/Statistics/StExternalSector/index.htm"), (EUROSTAT, "ext_lt_intratrd")],
        "csv": ["balance-of-payments.csv", "fdi-monthly.csv", "fdi-yearly.csv", "fdi-by-country.csv",
                "trade-partners.csv", "trade-with-eu.csv"],
        "chart": "trade-goods",
    },
    "/industrial-production/": {
        "name": "Industrial production in Bulgaria compared with the euro area and the EU",
        "description": "Monthly index of industrial production volume for Bulgaria, the euro area and "
                       "EU countries, with changes on the previous month and the previous year, from "
                       "Eurostat and the National Statistical Institute.",
        "keywords": ["industrial production", "industry", "manufacturing", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "sts_inpr_m")],
        "csv": ["industrial-production.csv"],
        "chart": "industrial-production",
    },
    "/job-vacancies/": {
        "name": "Job vacancy rate in Bulgaria compared with the EU",
        "description": "Quarterly job vacancy rate for Bulgaria, the EU and the euro area, a ranking of "
                       "EU countries and rates by kind of work, from Eurostat, with vacancy counts "
                       "from the National Statistical Institute.",
        "keywords": ["job vacancies", "labor market", "hiring", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "jvs_q_r21"), (NSI, "https://www.nsi.bg/en/statistical-data/177/568")],
        "csv": ["job-vacancy-rate.csv", "job-vacancies-nsi.csv"],
        "chart": "job-vacancies",
    },
    "/provinces/": {
        "name": "Bulgaria's provinces compared: GDP per person, population and jobs",
        "description": "GDP per person in euros and in purchasing power for each of Bulgaria's "
                       "provinces, population and its change, births minus deaths and net migration, "
                       "and unemployment and employment in the six planning regions, from Eurostat.",
        "keywords": ["provinces", "regions", "regional GDP", "population", "Bulgaria"],
        "sources": [(EUROSTAT, "nama_10r_3gdp"), (EUROSTAT, "demo_r_pjanaggr3"), (EUROSTAT, "demo_r_gind3"),
                    (EUROSTAT, "lfst_r_lfu3rt"), (EUROSTAT, "lfst_r_lfe2emprt")],
        "csv": ["provinces-population.csv", "provinces-population-change.csv", "provinces-gdp.csv",
                "regions-labour.csv"],
        "chart": "provinces-gdp",
    },
    "/government-debt-and-budget/": {
        "name": "Bulgaria's government debt and budget deficit compared with the EU",
        "description": "Quarterly government debt and yearly budget balance for Bulgaria, the EU and "
                       "every EU country, revenue and spending as a share of GDP, spending by function, "
                       "from Eurostat, with IMF forecasts.",
        "keywords": ["government debt", "budget deficit", "public finances", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "gov_10q_ggdebt"), (EUROSTAT, "gov_10dd_edpt1"),
                    (EUROSTAT, "gov_10a_main"), (EUROSTAT, "gov_10a_exp")],
        "csv": ["government-debt-quarterly.csv", "government-deficit-debt-yearly.csv"],
        "chart": "government-debt",
    },
    "/pensions/": {
        "name": "Average pension in Bulgaria, by month and by kind of pension",
        "description": "Monthly average pension and number of pensioners in Bulgaria, pensions by kind, "
                       "men and women, from the National Social Security Institute, and pension spending "
                       "compared with the EU, from Eurostat.",
        "keywords": ["pensions", "average pension", "pensioners", "NOI", "Bulgaria", "EU"],
        "sources": [(NOI, "https://www.nssi.bg/publikacii/statistika/pensii-statistika/"),
                    (EUROSTAT, "spr_exp_pens")],
        "csv": ["pensions-monthly.csv", "pensions-by-type.csv", "pension-spending-eu.csv"],
        "chart": "average-pension",
    },
    "/interest-rates-and-loans/": {
        "name": "Interest rates on loans and deposits and bank lending in Bulgaria",
        "description": "Monthly interest rates on new home loans, consumer loans, loans to companies and "
                       "savings deposits in Bulgaria, and loans outstanding, from the Bulgarian National Bank.",
        "keywords": ["interest rates", "mortgage rates", "home loans", "consumer loans", "deposits", "Bulgaria"],
        "sources": [(BNB, "https://www.bnb.bg/Statistics/StMonetaryInterestRate/StInterestRate/StIRInterestRate/index.htm"),
                    (BNB, "https://www.bnb.bg/Statistics/StMonetaryInterestRate/StMonetaryStatistics/index.htm")],
        "csv": ["bnb-interest-rates.csv", "bnb-loans-outstanding.csv"],
        "chart": "interest-rates",
    },
    "/external-debt-and-reserves/": {
        "name": "Bulgaria's gross external debt and official reserves",
        "description": "Monthly gross external debt of Bulgaria by sector and as a share of GDP, and the "
                       "Bulgarian National Bank's official reserve assets, from the Bulgarian National Bank.",
        "keywords": ["external debt", "foreign debt", "reserves", "BNB", "Bulgaria"],
        "sources": [(BNB, "https://www.bnb.bg/Statistics/StExternalSector/StGrossExternalDebt/index.htm"),
                    (BNB, "https://www.bnb.bg/Statistics/StExternalSector/StTemplateInternationalReserves/index.htm")],
        "csv": ["bnb-external-debt.csv", "bnb-reserves.csv"],
        "chart": "external-debt",
    },
    "/electricity-prices/": {
        "name": "Electricity prices in Bulgaria: wholesale, household and business",
        "description": "Monthly and daily day-ahead electricity prices on Bulgaria's power exchange (IBEX), "
                       "prices in neighboring countries, and household and business electricity prices "
                       "and the share of renewables compared with the EU, from Eurostat.",
        "keywords": ["electricity prices", "IBEX", "power exchange", "renewables", "solar", "energy", "Bulgaria", "EU"],
        "sources": [({"@type": "Organization", "name": "Independent Bulgarian Energy Exchange",
                      "url": "https://ibex.bg"}, "https://ibex.bg/"),
                    ({"@type": "Organization", "name": "Ember", "url": "https://ember-energy.org"},
                     "https://ember-energy.org/data/european-wholesale-electricity-price-data"),
                    (EUROSTAT, "nrg_pc_204"), (EUROSTAT, "nrg_pc_205"),
                    (EUROSTAT, "nrg_cb_pem"), (EUROSTAT, "nrg_ind_ren")],
        "csv": ["electricity-wholesale-monthly.csv", "electricity-household-prices.csv", "electricity-by-source.csv",
                "renewable-energy.csv"],
        "chart": "electricity-wholesale",
    },
    "/household-energy-prices/": {
        "name": "Household electricity and district heating prices in Bulgaria",
        "description": "What homes in Bulgaria pay for electricity by day and night and for district heating in "
                       "each city, set by the energy regulator KEVR, with the price history and an EU comparison from Eurostat.",
        "keywords": ["electricity prices", "heating prices", "KEVR", "district heating", "households", "Bulgaria"],
        "sources": [({"@type": "GovernmentOrganization", "name": "Energy and Water Regulatory Commission",
                      "url": "https://www.dker.bg"}, "https://www.dker.bg/"),
                    (EUROSTAT, "prc_hicp_minr"), (EUROSTAT, "nrg_pc_204")],
        "csv": ["household-electricity-tariffs.csv", "district-heating-prices.csv", "household-energy-eurostat.csv"],
        "chart": "household-energy-index",
    },
    "/natural-gas-prices/": {
        "name": "Natural gas prices in Bulgaria compared with the EU",
        "description": "The gas price approved every month, what homes and businesses in Bulgaria have paid since 2007, "
                       "and prices in every EU country with data, from the energy regulator KEVR and Eurostat.",
        "keywords": ["natural gas", "gas prices", "households", "energy", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "nrg_pc_202"), (EUROSTAT, "nrg_pc_203"), (EUROSTAT, "nrg_pc_202_c"), (EUROSTAT, "nrg_d_hhq"),
                    ({"@type": "GovernmentOrganization", "name": "Energy and Water Regulatory Commission",
                      "url": "https://www.dker.bg"}, "https://www.dker.bg/")],
        "csv": ["natural-gas-prices.csv", "natural-gas-monthly.csv"],
        "chart": "natural-gas",
    },
    "/housing-conditions/": {
        "name": "Housing conditions in Bulgaria compared with the EU",
        "description": "Overcrowded homes, owners and tenants, housing costs, damp and cold homes, and young adults living "
                       "with their parents in Bulgaria and every EU country, from Eurostat.",
        "keywords": ["housing", "overcrowding", "home ownership", "rent", "housing costs", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "ilc_lvho05a"), (EUROSTAT, "ilc_lvho02"), (EUROSTAT, "ilc_lvho07a"), (EUROSTAT, "ilc_lvho08a"),
                    (EUROSTAT, "ilc_lvho03"), (EUROSTAT, "ilc_lvps08"), (EUROSTAT, "ilc_mdes01"), (EUROSTAT, "ilc_mdho01"),
                    (EUROSTAT, "ilc_mddw01"), (EUROSTAT, "ilc_mdho05")],
        "csv": ["housing-conditions.csv"],
        "chart": "overcrowding",
    },
    "/road-safety/": {
        "name": "Road deaths in Bulgaria compared with the EU",
        "description": "People killed on Bulgaria's roads each year and relative to population compared "
                       "with every EU country, who died by road user and age, and this year's "
                       "accidents, deaths and injuries month by month, and where, when and why people were killed, "
                       "from Eurostat, the Ministry of Interior and NSI.",
        "keywords": ["road safety", "road deaths", "traffic accidents", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "sdg_11_40"), (EUROSTAT, "tran_sf_roadus"),
                    (MVR, "https://www.mvr.bg/opp/"), (NSI, "https://www.nsi.bg/en/statistical-data/423")],
        "csv": ["road-deaths.csv", "road-deaths-bulgaria-by-person.csv", "road-accidents-mvr-monthly.csv",
                "road-accidents-nsi.csv", "road-police.csv"],
        "chart": "road-deaths",
    },
    "/crime/": {
        "name": "Recorded crime in Bulgaria by kind, province and month",
        "description": "Crimes registered and solved by the police in Bulgaria since 2000, by kind of "
                       "crime and by province, the monthly police bulletin, and murder, robbery and "
                       "theft rates compared with other EU countries, and people convicted in court by crime and "
                       "punishment, from the Ministry of Interior, NSI and Eurostat.",
        "keywords": ["crime", "police statistics", "murder rate", "theft", "Bulgaria", "EU"],
        "sources": [(MVR, "https://www.mvr.bg/dkiad/"), (NSI, "https://www.nsi.bg/en/statistical-data/152"), (EUROSTAT, "crim_off_cat")],
        "csv": ["crime-mvr-by-year.csv", "crime-mvr-by-kind.csv", "crime-mvr-by-province.csv",
                "crime-mvr-monthly.csv", "crime-eu.csv", "courts-and-convictions-nsi.csv"],
        "chart": "crime-registered",
    },
    "/rail-safety/": {
        "name": "Rail accidents in Bulgaria compared with the EU",
        "description": "Significant railway accidents, deaths and serious injuries in Bulgaria, and "
                       "accidents per million train-kilometers compared with other EU countries, "
                       "from Eurostat and the National Statistical Institute.",
        "keywords": ["rail safety", "railway accidents", "trains", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "tran_sf_railac"), (EUROSTAT, "tran_sf_railvi"),
                    (EUROSTAT, "rail_tf_trainmv"), (NSI, "https://www.nsi.bg/en/statistical-data/367/1043")],
        "csv": ["rail-accidents.csv", "rail-victims.csv", "train-km.csv"],
        "chart": "rail-safety",
    },
    "/farm-productivity/": {
        "name": "Farm income per worker in Bulgaria compared with the EU",
        "description": "Real income from farming per full-time worker in Bulgaria and the EU since "
                       "2005, the yearly change in every EU country, and the value of Bulgarian farm "
                       "output, from Eurostat's economic accounts for agriculture.",
        "keywords": ["agriculture", "farm income", "labor productivity", "farming", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "aact_eaa06"), (EUROSTAT, "aact_eaa01")],
        "csv": ["farm-income-per-worker.csv", "farm-output-values.csv"],
        "chart": "farm-productivity",
    },
    "/business-climate/": {
        "name": "Business climate and consumer confidence in Bulgaria",
        "description": "NSI's monthly business climate indicator for Bulgaria by sector and the obstacles companies "
                       "report, with economic sentiment and consumer confidence in every EU country from Eurostat.",
        "keywords": ["business climate", "economic sentiment", "consumer confidence", "business survey", "Bulgaria", "EU"],
        "sources": [(NSI, "https://www.nsi.bg/en/statistical-data/410/1174"), (EUROSTAT, "ei_bssi_m_r2"),
                    (EUROSTAT, "ei_bsco_m"), (EUROSTAT, "ei_bsin_q_r2")],
        "csv": ["business-climate.csv", "economic-sentiment.csv"],
        "chart": "business-climate",
    },
    "/producer-prices/": {
        "name": "Producer prices in Bulgaria compared with the EU",
        "description": "What industrial and service companies in Bulgaria charge, by branch, from NSI, with producer "
                       "price changes in every EU country from Eurostat.",
        "keywords": ["producer prices", "PPI", "industry", "services", "inflation", "Bulgaria", "EU"],
        "sources": [(NSI, "https://www.nsi.bg/en/statistical-data/331/961"), (NSI, "https://www.nsi.bg/en/statistical-data/323/940"),
                    (EUROSTAT, "sts_inpp_m"), (EUROSTAT, "sts_inppd_m"), (EUROSTAT, "sts_inppnd_m"), (EUROSTAT, "sts_sepp_q")],
        "csv": ["producer-prices.csv", "service-producer-prices.csv", "industrial-production-nsi.csv"],
        "chart": "producer-prices",
    },
    "/births-and-families/": {
        "name": "Births and families in Bulgaria compared with the EU",
        "description": "Children per woman in Bulgaria and every EU country, births since 1960, the age of "
                       "mothers at their first birth, births outside marriage and marriages, from Eurostat.",
        "keywords": ["births", "fertility rate", "families", "marriage", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "demo_find"), (EUROSTAT, "demo_nind"), (EUROSTAT, "demo_gind"),
                    (EUROSTAT, "demo_fasec"), (EUROSTAT, "demo_pjangroup")],
        "csv": ["births-and-families.csv"],
        "chart": "fertility",
    },
    "/life-online/": {
        "name": "Internet use and digital skills in Bulgaria compared with the EU",
        "description": "Share of people in Bulgaria and every EU country who use the internet, shop, bank and "
                       "deal with public authorities online, and digital skills, from Eurostat.",
        "keywords": ["internet use", "online shopping", "digital skills", "e-government", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "isoc_ci_ifp_iu"), (EUROSTAT, "isoc_ec_ib20"), (EUROSTAT, "isoc_ci_ac_i"),
                    (EUROSTAT, "isoc_ciegi_ac"), (EUROSTAT, "sdg_04_70"), (EUROSTAT, "isoc_ci_in_h")],
        "csv": ["life-online.csv"],
        "chart": "internet-use",
    },
    "/health/": {
        "name": "Life expectancy and health care in Bulgaria compared with the EU",
        "description": "Life expectancy at birth in Bulgaria and every EU country, health spending and "
                       "the share paid by households, infant mortality, hospital stays, unmet need for medical care, "
                       "causes of death, deaths linked to air pollution, smoking and the number of doctors, from Eurostat.",
        "keywords": ["health", "life expectancy", "health care", "infant mortality", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "demo_mlexpec"), (EUROSTAT, "hlth_sha11_hf"), (EUROSTAT, "demo_minfind"),
                    (EUROSTAT, "hlth_silc_08"), (EUROSTAT, "hlth_rinpat2"), (EUROSTAT, "hlth_ralos1"), (EUROSTAT, "hlth_rs_prs2"),
                    (EUROSTAT, "hlth_cd_asdr2"), (EUROSTAT, "sdg_11_52"), (EUROSTAT, "sdg_03_30")],
        "csv": ["health.csv"],
        "chart": "life-expectancy",
    },
    "/education/": {
        "name": "Early school leavers and degree holders in Bulgaria compared with the EU",
        "description": "Share of young people in Bulgaria who leave school early, young adults "
                       "with a degree, adult learning and government spending on education, compared "
                       "with every EU country, from Eurostat.",
        "keywords": ["education", "early school leavers", "tertiary education", "schools", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "edat_lfse_14"), (EUROSTAT, "edat_lfse_03"), (EUROSTAT, "trng_lfse_01"), (EUROSTAT, "sdg_04_40"),
                    (EUROSTAT, "gov_10a_exp")],
        "csv": ["education.csv"],
        "chart": "early-school-leavers",
    },
    "/tourism/": {
        "name": "Tourist nights and arrivals in Bulgaria by month",
        "description": "Nights spent and guests arriving at hotels and other tourist accommodation in "
                       "Bulgaria each month, guests from abroad and from Bulgaria, and nights per "
                       "resident compared with the EU, from Eurostat.",
        "keywords": ["tourism", "tourist nights", "hotels", "travel", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "tour_occ_nim"), (EUROSTAT, "tour_occ_arm"), (EUROSTAT, "tour_occ_ninat"), (EUROSTAT, "tour_occ_arnat")],
        "csv": ["tourism.csv"],
        "chart": "tourist-nights",
    },
    "/elections/": {
        "name": "Election results and turnout in Bulgaria",
        "description": "Turnout and results of every election for Bulgaria's National Assembly, "
                       "President and European Parliament, from the national results of "
                       "the Central Election Commission.",
        "keywords": ["elections", "turnout", "National Assembly", "president", "Bulgaria"],
        "sources": [(CIK, "https://results.cik.bg/")],
        "csv": ["election-turnout.csv", "election-results.csv"],
        "chart": "election-turnout",
    },
    "/economic-growth/": {
        "name": "Economic growth in Bulgaria compared with the EU",
        "description": "Quarterly GDP growth in Bulgaria and every EU country, on a year earlier and on the "
                       "previous quarter, with employment, from Eurostat's national accounts.",
        "keywords": ["GDP", "economic growth", "employment", "economy", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "namq_10_gdp"), (EUROSTAT, "namq_10_pe"), (EUROSTAT, "nama_10_gdp")],
        "csv": ["economic-growth.csv"],
        "chart": "economic-growth",
    },
    "/labor-costs/": {
        "name": "Hourly labor costs in Bulgaria compared with the EU",
        "description": "How fast the cost of an hour of work is rising in Bulgaria and every EU country, "
                       "and what an hour costs employers in euros, from Eurostat.",
        "keywords": ["labor costs", "labour costs", "wages", "employers", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "lc_lci_r2_q"), (EUROSTAT, "lc_lci_lev")],
        "csv": ["labor-costs.csv"],
        "chart": "labor-costs",
    },
    "/construction/": {
        "name": "Construction output in Bulgaria compared with the EU",
        "description": "Monthly volume of construction work in Bulgaria and the EU countries, with changes "
                       "on the previous month and the previous year, from Eurostat.",
        "keywords": ["construction", "building", "construction output", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "sts_copr_m")],
        "csv": ["construction.csv"],
        "chart": "construction",
    },
    "/taxes/": {
        "name": "Taxes in Bulgaria as a share of GDP, compared with the EU",
        "description": "Taxes and social security contributions in Bulgaria and every EU country as a share of "
                       "GDP, with VAT, income tax, excise duties and company tax, from Eurostat.",
        "keywords": ["taxes", "tax revenue", "VAT", "social security", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "gov_10a_taxag")],
        "csv": ["taxes.csv"],
        "chart": "taxes",
    },
    "/eu-money/": {
        "name": "EU money received and paid in by Bulgaria since 2007",
        "description": "What Bulgaria has received from the EU budget and NextGenerationEU and what it has paid in, "
                       "year by year since 2007, with a comparison of the EU countries, from the European Commission.",
        "keywords": ["EU funds", "EU budget", "NextGenerationEU", "cohesion policy", "Bulgaria", "EU"],
        "sources": [(EC, "https://commission.europa.eu/strategy-and-policy/eu-budget/long-term-eu-budget/"
                         "2021-2027/spending-and-revenue_en")],
        "csv": ["eu-money.csv"],
        "chart": "eu-money",
    },
    "/climate-and-emissions/": {
        "name": "Greenhouse gas emissions, degree days and weather losses in Bulgaria compared with the EU",
        "description": "Greenhouse gas emissions of Bulgaria by source since 1990, emissions per person in every EU "
                       "country, cooling and heating degree days, and losses from extreme weather, from Eurostat.",
        "keywords": ["climate", "greenhouse gases", "emissions", "degree days", "extreme weather", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "env_air_gge"), (EUROSTAT, "sdg_13_10"), (EUROSTAT, "nrg_chdd_a"), (EUROSTAT, "sdg_13_40")],
        "csv": ["climate-and-emissions.csv"],
        "chart": "emissions",
    },
    "/quality-of-life/": {
        "name": "Quality of life and trust in Bulgaria compared with the EU",
        "description": "Satisfaction with life, trust in other people, healthy life years, how independent courts are "
                       "seen to be and the Corruption Perceptions Index for Bulgaria and every EU country, from Eurostat.",
        "keywords": ["quality of life", "life satisfaction", "trust", "courts", "corruption", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "ilc_pw01"), (EUROSTAT, "ilc_pw05"), (EUROSTAT, "ilc_pw01b"), (EUROSTAT, "ilc_pw03"),
                    (EUROSTAT, "sdg_03_11"), (EUROSTAT, "sdg_16_40"), (EUROSTAT, "sdg_16_50")],
        "csv": ["quality-of-life.csv"],
        "chart": "courts-independence",
    },
    "/waste-and-recycling/": {
        "name": "Waste and recycling in Bulgaria compared with the EU",
        "description": "Share of municipal waste recycled in Bulgaria and every EU country, waste and landfill "
                       "per person, and recycled materials used by the economy, from Eurostat.",
        "keywords": ["recycling", "waste", "landfill", "circular economy", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "cei_wm011"), (EUROSTAT, "env_ac_cur"), (EUROSTAT, "env_wasmun")],
        "csv": ["waste-and-recycling.csv"],
        "chart": "recycling",
    },
    "/house-prices/": {
        "name": "House prices in Bulgaria compared with the EU",
        "description": "How fast home prices are rising in Bulgaria and every EU country, quarter by "
                       "quarter, for new and existing homes, from Eurostat's house price index.",
        "keywords": ["house prices", "home prices", "property", "real estate", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "prc_hpi_q")],
        "csv": ["house-price-index.csv"],
        "chart": "house-prices",
    },
    "/poverty-and-inequality/": {
        "name": "Poverty and income inequality in Bulgaria compared with the EU",
        "description": "The share of people at risk of poverty, the poverty line in euros, material "
                       "deprivation and income inequality in Bulgaria and every EU country, from the "
                       "EU-SILC survey published by Eurostat.",
        "keywords": ["poverty", "inequality", "Gini", "living standards", "EU-SILC", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "ilc_li02"), (EUROSTAT, "ilc_peps01n"), (EUROSTAT, "ilc_mdsd11"),
                    (EUROSTAT, "ilc_di12"), (EUROSTAT, "ilc_di11")],
        "csv": ["poverty-living-standards.csv"],
        "chart": "poverty",
    },
    "/economic-forecasts/": {
        "name": "Economic forecasts for Bulgaria from the European Commission, central bank, IMF and World Bank",
        "description": "Forecasts of growth, inflation, unemployment, the budget and government debt in "
                       "Bulgaria from the European Commission, the Bulgarian National Bank, the IMF and the World Bank, side by side.",
        "keywords": ["economic forecast", "GDP growth", "outlook", "IMF", "European Commission", "Bulgaria"],
        "sources": [(ECFIN, "https://economy-finance.ec.europa.eu/economic-research-and-databases/economic-databases/ameco-database_en"),
                    (BNB, "https://www.bnb.bg/AboutUs/ResearchAndPublications/PubPeriodical/PubP_MacroeconomicForecast/index.htm?toLang=_EN"),
                    (IMF, "https://data.imf.org/en/datasets/IMF.RES:WEO"),
                    (WB, "https://www.worldbank.org/en/publication/global-economic-prospects")],
        "csv": ["economic-forecasts.csv"],
        "chart": "economic-forecasts",
    },
    "/innovation-and-ai/": {
        "name": "AI use and innovation in Bulgarian companies compared with the EU",
        "description": "Share of companies in Bulgaria and the EU using artificial intelligence, from "
                       "the Eurostat ICT usage survey, and innovation-active companies from the "
                       "Community Innovation Survey.",
        "keywords": ["artificial intelligence", "AI adoption", "innovation", "enterprises", "Bulgaria", "EU"],
        "sources": [(EUROSTAT, "isoc_e_aits"), (EUROSTAT, "inn_cis14_bas")],
        "csv": ["ai-use-enterprises.csv", "innovation-active-enterprises.csv"],
        "chart": "ai-use",
    },
    "/fuel-prices/": {
        "name": "Petrol and diesel prices in Bulgaria and the EU",
        "description": "Weekly retail prices of Euro-super 95 petrol and diesel in Bulgaria and the EU, "
                       "taxes included, from the European Commission Weekly Oil Bulletin.",
        "keywords": ["fuel prices", "petrol", "diesel", "gasoline", "Bulgaria", "EU"],
        "sources": [(EC, "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"),
                    (EUROSTAT, "prc_hicp_minr")],
        "csv": ["fuel-prices-weekly.csv", "fuel-prices-eu-latest.csv", "fuel-price-changes-eu.csv"],
        "chart": "petrol-prices",
    },
    "/shopping-basket/": {
        "name": "Everyday food prices in Bulgarian shops",
        "description": "Daily median shop prices of everyday foods in Bulgaria from the Commission for "
                       "Consumer Protection open data, with annual food inflation from Eurostat.",
        "keywords": ["food prices", "shopping basket", "groceries", "supermarket prices", "Bulgaria"],
        "sources": [(KZP, "https://kolkostruva.bg"), (EUROSTAT, "prc_hicp_minr")],
        "csv": ["shopping-basket-daily.csv", "food-inflation-hicp.csv"],
        "chart": "shopping-basket",
    },
    "/prices-since-euro/": {
        "name": "Consumer prices in Bulgaria since the euro changeover",
        "description": "Change in consumer prices in Bulgaria since December 2025, before the country "
                       "adopted the euro, by category of spending, from the Eurostat HICP index.",
        "keywords": ["euro adoption", "euro changeover", "prices", "HICP", "Bulgaria"],
        "sources": [(EUROSTAT, "prc_hicp_minr")],
        "csv": ["hicp-index-since-euro.csv"],
        "chart": "prices-since-euro",
    },
}

ORGANIZATION = {"@type": "Organization", "@id": f"{SITE_URL}/#org", "name": SITE_NAME, "url": f"{SITE_URL}/",
                "logo": f"{SITE_URL}/assets/icon-512.png"}
try:  # the site's social profiles, for search engines
    import social_links
    if social_links.live():
        ORGANIZATION["sameAs"] = [a["url"] for a in social_links.live()]
except ImportError:
    pass


def _source(org: dict, ref: str) -> dict:
    if ref.startswith("http"):
        return {"@type": "CreativeWork", "url": ref, "creator": org}
    # Google reads this as a dataset of its own, so it needs a description of 50+ characters.
    title = TITLES[ref]
    return {"@type": "Dataset", "name": f"{title} ({ref})",
            "description": f"Eurostat dataset {ref}: {title}. Official statistics published by Eurostat, "
                           "the statistical office of the European Union.",
            "identifier": ref, "url": databrowser(ref), "license": EUROSTAT_LICENSE,
            "isAccessibleForFree": True, "creator": org}


# Analysis articles: path -> chart slug for the preview image, headline and publication date.
# Filled in by analysis.build() before the pages are written.
ARTICLES: dict[str, dict] = {}


def json_ld(path: str, title: str, description: str) -> list[dict]:
    a = ARTICLES.get(path)
    if a:
        return [{"@type": "Article", "headline": a["title"], "description": description,
                 "url": f"{SITE_URL}{path}", "datePublished": a["published"], "inLanguage": "en",
                 "image": f"{SITE_URL}/charts/{a['chart']}.png", "license": LICENSE,
                 "isAccessibleForFree": True,
                 "author": {"@type": "Organization", "name": SITE_NAME, "url": f"{SITE_URL}/"},
                 "publisher": {"@id": f"{SITE_URL}/#org", "@type": "Organization", "name": SITE_NAME,
                               "logo": ORGANIZATION["logo"]}}]
    if path == "/":
        return [ORGANIZATION,
                {"@type": "WebSite", "@id": f"{SITE_URL}/#website", "name": SITE_NAME,
                 "url": f"{SITE_URL}/", "description": description, "inLanguage": "en",
                 "publisher": {"@id": f"{SITE_URL}/#org"}}]
    d = DATASETS.get(path)
    if not d:
        return []
    return [{
        "@type": "Dataset",
        "name": d["name"],
        "description": d["description"],
        "url": f"{SITE_URL}{path}",
        "keywords": d["keywords"],
        "license": LICENSE,
        "isAccessibleForFree": True,
        "inLanguage": "en",
        "spatialCoverage": {"@type": "Place", "name": "Bulgaria"},
        "creator": {"@id": f"{SITE_URL}/#org", "@type": "Organization", "name": SITE_NAME,
                    "url": f"{SITE_URL}/"},
        "isBasedOn": [_source(org, ref) for org, ref in d["sources"]],
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                          "contentUrl": f"{SITE_URL}/data/{f}"} for f in d["csv"]],
    }]


def head(title: str, description: str, path: str) -> str:
    """Tags for <head>, after <title>, the description and the canonical link."""
    e = html.escape
    chart = DATASETS.get(path, {}).get("chart")
    image, alt = ((f"/charts/{chart}.png", f"Chart: {DATASETS[path]['name']}") if chart
                  else (DEFAULT_IMAGE, DEFAULT_IMAGE_ALT))
    if path in ARTICLES:
        a = ARTICLES[path]
        image, alt = f"/charts/{a['chart']}.png", f"Chart: {a['chart_title']}"
    tags = [
        f'<meta property="og:type" content="{"website" if path == "/" else "article"}">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        f'<meta property="og:url" content="{SITE_URL}{path}">',
        f'<meta property="og:image" content="{SITE_URL}{image}">',
        f'<meta property="og:image:alt" content="{e(alt)}">',
        '<meta property="og:locale" content="en_US">',
        '<meta name="twitter:card" content="summary_large_image">',
        # X falls back to the og: tags, but showed no picture for a post on Dec 22, 2026, so
        # its own tags are spelled out too.
        '<meta name="twitter:site" content="@BGinNumbers">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(description)}">',
        f'<meta name="twitter:image" content="{SITE_URL}{image}">',
    ]
    blocks = json_ld(path, title, description)
    if blocks:
        data = {"@context": "https://schema.org", "@graph": blocks}
        # "</" inside JSON could end the script element early; escape it.
        tags.append('<script type="application/ld+json">'
                    + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
                    + "</script>")
    return "\n".join(tags)


# ---- after the build ---------------------------------------------------------------------------

def is_noindex(text: str) -> bool:
    return bool(re.search(r'<meta name="robots" content="[^"]*noindex', text))


def url_for(file: Path, site: Path) -> str:
    rel = file.relative_to(site).as_posix()
    return "/" + rel[: -len("index.html")]


def fix_images(text: str, site: Path) -> str:
    """Point preview images that were not made (a chart PNG that failed) at the default image."""
    def swap(m):
        local = site / m.group(2).lstrip("/")
        return m.group(0) if local.is_file() else f'{m.group(1)}{DEFAULT_IMAGE}"'
    text = re.sub(r'(<meta (?:property="og:image"|name="twitter:image") content="' + re.escape(SITE_URL) + r')(/[^"]+)"', swap, text)
    if f'content="{SITE_URL}{DEFAULT_IMAGE}"' in text:
        text = re.sub(r'<meta property="og:image:alt" content="[^"]*">',
                      f'<meta property="og:image:alt" content="{html.escape(DEFAULT_IMAGE_ALT)}">', text)
    return text


def fix_downloads(text: str, site: Path) -> str:
    """Drop CSV downloads from the Dataset markup when the file was not copied into the site."""
    def fix(m):
        data = json.loads(m.group(1).replace("<\\/", "</"))
        for node in data.get("@graph", []):
            if "distribution" in node:
                node["distribution"] = [d for d in node["distribution"]
                                        if (site / d["contentUrl"][len(SITE_URL):].lstrip("/")).is_file()]
                if not node["distribution"]:
                    del node["distribution"]
        return ('<script type="application/ld+json">'
                + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
                + "</script>")
    return re.sub(r'<script type="application/ld\+json">(.*?)</script>', fix, text, flags=re.S)


def sitemap(urls: list[str]) -> str:
    def prio(u):
        return "1.0" if u == "/" else "0.8" if u in DATASETS else "0.3"
    items = "\n".join(f"  <url><loc>{SITE_URL}{u}</loc><priority>{prio(u)}</priority></url>" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + items + "\n</urlset>\n")


ROBOTS = f"""# Bulgaria in Numbers. Everything is open to crawlers; the form handlers have nothing to read.
User-agent: *
Disallow: /contact/send.php
Disallow: /newsletter/subscribe.php
Disallow: /newsletter/confirm.php
Disallow: /newsletter/unsubscribe.php
Disallow: /x-connect/

Sitemap: {SITE_URL}/sitemap.xml
"""


def finalize(site: Path = SITE_DIR) -> list[str]:
    urls = []
    for f in sorted(site.rglob("index.html")):
        text = f.read_text()
        new = fix_downloads(fix_images(text, site), site)
        if new != text:
            f.write_text(new)
        # Later pages of the Latest lists (/latest/page/2/) only repeat links to pages listed here.
        if not is_noindex(new) and f.parent.parent.name != "page":
            urls.append(url_for(f, site))
    urls.sort(key=lambda u: (u != "/", u not in DATASETS, u))
    (site / "sitemap.xml").write_text(sitemap(urls))
    (site / "robots.txt").write_text(ROBOTS)
    return urls


if __name__ == "__main__":
    found = finalize()
    print(f"sitemap.xml lists {len(found)} pages:", " ".join(found))
