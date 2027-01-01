"""Build the static site from data/ into site/."""
from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, SITE_DIR, STATIC_DIR, month_name, month_short  # noqa: E402
from chart import line_chart  # noqa: E402
import embed  # noqa: E402
import viz  # noqa: E402
import ranks  # noqa: E402
from eurostat import COUNTRY  # noqa: E402
import seo  # noqa: E402
import text_templates as tt  # noqa: E402
import page_pay  # noqa: E402
import page_wages  # noqa: E402
import page_unemployment  # noqa: E402
import page_minwage  # noqa: E402
import page_population  # noqa: E402
import page_gdp  # noqa: E402
import page_innovation  # noqa: E402
import page_industry  # noqa: E402
import page_vacancies  # noqa: E402
import page_provinces  # noqa: E402
import page_public_finances  # noqa: E402
import page_electricity  # noqa: E402
import power_mix  # noqa: E402
import protection  # noqa: E402
import renewable_energy  # noqa: E402
import page_household_energy  # noqa: E402
import page_migration  # noqa: E402
import page_trade  # noqa: E402
import page_rail  # noqa: E402
import page_road  # noqa: E402
import page_crime  # noqa: E402
import page_farm  # noqa: E402
import page_health  # noqa: E402
import page_education  # noqa: E402
import page_tourism  # noqa: E402
import page_elections  # noqa: E402
import page_house_prices  # noqa: E402
import page_growth  # noqa: E402
import page_eu_money  # noqa: E402
import page_taxes  # noqa: E402
import page_waste  # noqa: E402
import page_births  # noqa: E402
import page_climate  # noqa: E402
import page_emissions  # noqa: E402
import page_gas  # noqa: E402
import page_housing  # noqa: E402
import page_quality  # noqa: E402
import eu_trade  # noqa: E402
import core_inflation  # noqa: E402
import jobless  # noqa: E402
import trip_spending  # noqa: E402
import page_producer_prices  # noqa: E402
import trips  # noqa: E402
import energy_output  # noqa: E402
import investment_position  # noqa: E402
import page_online  # noqa: E402
import page_labor_costs  # noqa: E402
import page_construction  # noqa: E402
import page_poverty  # noqa: E402
import page_forecasts  # noqa: E402
import page_fuel  # noqa: E402
import page_basket  # noqa: E402
import page_euro  # noqa: E402
import page_pensions  # noqa: E402
import page_loans  # noqa: E402
import page_extdebt  # noqa: E402
import page_nsi  # noqa: E402
import page_method  # noqa: E402
import page_newsletter  # noqa: E402
import home  # noqa: E402
import hubs  # noqa: E402
import nav
import social_links  # noqa: E402
import support  # noqa: E402
import analysis  # noqa: E402
import latest  # noqa: E402
from page_newsletter import signup_block  # noqa: E402

SITE_URL = seo.SITE_URL
# Google Analytics 4 measurement ID, like "G-ABC123XYZ9". Empty means no analytics and no
# cookie banner at all. When set, nothing from Google loads until a reader accepts the banner
# (assets/consent.js). The GA_MEASUREMENT_ID environment variable, if set, wins.
GA_MEASUREMENT_ID = "G-X1B8CD7WSX"
# Search Console "HTML tag" verification: only the code inside content="...". Not needed if the
# domain was verified with a DNS record. The GOOGLE_SITE_VERIFICATION environment variable wins.
GOOGLE_SITE_VERIFICATION = ""
CHART_MONTHS = 60
TABLE_MONTHS = 24
GEO_NAMES = {"BG": "Bulgaria", "EA": "Euro area", "EU27_2020": "EU"}
# Where contact form messages go. Empty until the mailbox exists: the form then tells visitors
# it is not connected yet and sends nothing. Set it to e.g. "contact@bulgariainnumbers.eu".
CONTACT_EMAIL = "hi@bulgariainnumbers.eu"
# Sender of newsletter confirmation emails. It does not need to be a real mailbox to send,
# but replies and bounces go to it, so create it (or a forwarder) in cPanel when you can.
# Empty turns the signup off: the form then says it is not connected yet.
NEWSLETTER_FROM = "newsletter@bulgariainnumbers.eu"
# Pages that show their own signup form or where one would be out of place.
NO_SIGNUP_PATHS = ("/newsletter/", "/contact/", "/privacy/", "/corrections/", "/about/", "/support/", "/method/", "/search/")
TEMPLATES = Path(__file__).resolve().parent / "templates"
EURO_LINK = ('\n      <p>For how prices have moved since Bulgaria adopted the euro, category by category, '
             'see <a href="/prices-since-euro/">prices since the euro</a>.</p>')
DATABROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en"


def load():
    with (DATA_DIR / "hicp_annual_rate.csv").open(newline="") as f:
        rows = [{"geo": r["geo"], "period": r["period"], "value": float(r["value"]),
                 "status": r["status"]} for r in csv.DictReader(f)]
    meta = json.loads((DATA_DIR / "meta.json").read_text())
    by_geo = {}
    for r in rows:
        by_geo.setdefault(r["geo"], []).append(r)
    for s in by_geo.values():
        s.sort(key=lambda r: r["period"])
    return by_geo, meta


def load_cpi():
    """NSI national CPI rows and meta, or (None, None) before the first fetch."""
    path, meta_path = DATA_DIR / "nsi_cpi_annual_rate.csv", DATA_DIR / "nsi_cpi_meta.json"
    if not (path.exists() and meta_path.exists()):
        return None, None
    with path.open(newline="") as f:
        rows = [{"period": r["period"], "value": float(r["value"]), "status": r["status"]}
                for r in csv.DictReader(f)]
    return sorted(rows, key=lambda r: r["period"]), json.loads(meta_path.read_text())


def year_before(period: str) -> str:
    y, m = period.split("-")
    return f"{int(y) - 1}-{m}"


def fmt_date(iso: str) -> str:
    """'2026-12-11' or ISO timestamp -> 'December 11, 2026'."""
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")) if iso else None
    return d.strftime("%B %-d, %Y") if d else "[NEEDS SOURCE]"


def asset_version() -> str:
    """Short hash of the static assets, added to their URLs so browsers fetch new versions."""
    import hashlib
    h = hashlib.sha256()
    for f in sorted(STATIC_DIR.rglob("*")):
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


ASSET_V = asset_version()

# Runs in <head> before the page paints, so a saved choice never flashes the wrong colors.
# With no saved choice the CSS follows the system setting (prefers-color-scheme).
THEME_BOOT = ("try{var t=localStorage.getItem('theme');"
              "if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}")
THEME_BUTTON = (
    '<button class="theme-toggle" type="button" aria-label="Switch between light and dark mode" '
    'title="Light or dark mode">'
    '<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>'
    '<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'
    '</svg></button>')
# Turns on entrance motion (see assets/motion.js) before the page paints, so animated
# elements never flash their final state first. Skipped for reduced motion. If motion.js has
# not run within 4 seconds (blocked or failed), the class comes off and the page shows static.
MOTION_BOOT = ("(function(){var r=document.documentElement;"
               "if(!('IntersectionObserver' in window)||!window.matchMedia||"
               "matchMedia('(prefers-reduced-motion: reduce)').matches)return;"
               "r.classList.add('motion-ok');"
               "setTimeout(function(){if(!window.binMotion)r.classList.remove('motion-ok')},4000)})()")


FONTS_HEAD = """<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Merriweather:wght@400;700;900&display=swap" rel="stylesheet">"""
# Embedded charts follow the reader's system setting, or ?theme=light / ?theme=dark in the URL.
EMBED_THEME_BOOT = ("try{var t=new URLSearchParams(location.search).get('theme');"
                    "if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}")


def embed_pages() -> dict[str, str]:
    head = (f'<meta name="color-scheme" content="light dark">\n'
            f'<script>{EMBED_THEME_BOOT};{MOTION_BOOT}</script>\n{FONTS_HEAD}\n'
            f'<link rel="icon" href="/favicon.ico" sizes="any">\n'
            f'<link rel="stylesheet" href="/assets/style.css?v={ASSET_V}">')
    scripts = (f'<script src="/assets/chart.js?v={ASSET_V}" defer></script>\n'
               f'<script src="/assets/motion.js?v={ASSET_V}" defer></script>')
    return embed.pages(head, scripts)


def setting(name: str, value: str, pattern: str) -> str:
    v = (os.environ.get(name) or value).strip()
    if v and not re.fullmatch(pattern, v):
        raise SystemExit(f"{name} does not look right: {v!r}")
    return v


GA_ID = setting("GA_MEASUREMENT_ID", GA_MEASUREMENT_ID, r"G-[A-Z0-9]{4,16}")
SITE_VERIFICATION = setting("GOOGLE_SITE_VERIFICATION", GOOGLE_SITE_VERIFICATION, r"[A-Za-z0-9_-]{10,100}")


def available_pages() -> set[str]:
    """Page ids that are built (some appear only once their first data fetch has run)."""
    out = {"inflation", "wages", "unemployment", "population", "gdp"}
    if (page_fuel.DATA_DIR / "meta.json").exists():
        out.add("fuel")
    if page_basket.available():
        out.add("basket")
    if page_euro.available():
        out.add("euro")
    if page_innovation.available():
        out.add("innovation")
    if page_industry.available():
        out.add("industry")
    for pid, mod in NEW_PAGES.items():
        if mod.available():
            out.add(pid)
    return out


# Pages added on Dec 16, 2026: page id -> module with available(), build(page, fmt_date) and PATH.
NEW_PAGES = {"vacancies": page_vacancies, "rail": page_rail, "farm": page_farm,
             "migration": page_migration, "trade": page_trade, "publicfinance": page_public_finances,
             "electricity": page_electricity, "householdenergy": page_household_energy, "gas": page_gas, "housing": page_housing, "health": page_health, "education": page_education,
             "tourism": page_tourism, "elections": page_elections,
             "taxes": page_taxes, "eumoney": page_eu_money, "waste": page_waste, "births": page_births, "climate": page_climate, "emissions": page_emissions, "quality": page_quality, "producer": page_producer_prices, "online": page_online, "growth": page_growth, "laborcosts": page_labor_costs, "construction": page_construction,
             "houseprices": page_house_prices, "poverty": page_poverty, "forecasts": page_forecasts, "provinces": page_provinces,
             "pensions": page_pensions, "loans": page_loans, "extdebt": page_extdebt,
             "road": page_road, "crime": page_crime}
# Files copied to /data/ for download: page id -> [(file in the page's DATA_DIR, public name)]
NEW_CSV = {
    "taxes": [("taxes.csv", "taxes.csv")],
    "eumoney": [("eu-money.csv", "eu-money.csv")],
    "emissions": [("emissions.csv", "climate-and-emissions.csv")], "quality": [("quality.csv", "quality-of-life.csv")],
    "gas": [("gas.csv", "natural-gas-prices.csv")], "housing": [("housing.csv", "housing-conditions.csv")],
    "waste": [("waste.csv", "waste-and-recycling.csv")],
    "climate": [("nsi-climate/nsi-climate.csv", "business-climate.csv"), ("sentiment/sentiment.csv", "economic-sentiment.csv")],
    "producer": [("producer-prices/producer-prices.csv", "producer-prices.csv"),
                 ("nsi-service-prices/nsi-service-prices.csv", "service-producer-prices.csv"),
                 ("industry/nsi_industrial_production.csv", "industrial-production-nsi.csv")],
    "births": [("births.csv", "births-and-families.csv")],
    "online": [("online.csv", "life-online.csv")],
    "growth": [("growth.csv", "economic-growth.csv")],
    "laborcosts": [("labor-costs.csv", "labor-costs.csv")],
    "construction": [("construction.csv", "construction.csv")],
    "health": [("health.csv", "health.csv")],
    "education": [("education.csv", "education.csv")],
    "tourism": [("tourism.csv", "tourism.csv")],
    "elections": [("turnout.csv", "election-turnout.csv"), ("results.csv", "election-results.csv")],
    "houseprices": [("house_price_index.csv", "house-price-index.csv")],
    "poverty": [("poverty_living_standards.csv", "poverty-living-standards.csv")],
    "forecasts": [("forecasts.csv", "economic-forecasts.csv")],
    "provinces": [("province_population.csv", "provinces-population.csv"),
                  ("province_population_change.csv", "provinces-population-change.csv"),
                  ("province_gdp.csv", "provinces-gdp.csv"), ("region_labour.csv", "regions-labour.csv")],
    "houseprices": [("house_price_index.csv", "house-price-index.csv")],
    "poverty": [("poverty_living_standards.csv", "poverty-living-standards.csv")],
    "forecasts": [("forecasts.csv", "economic-forecasts.csv")],
    "road": [("road_deaths.csv", "road-deaths.csv"),
             ("road_deaths_bulgaria_by_person.csv", "road-deaths-bulgaria-by-person.csv"),
             ("mvr_road_monthly.csv", "road-accidents-mvr-monthly.csv"),
             ("mvr_road_year_to_date.csv", "road-accidents-mvr-year-to-date.csv"),
             ("../road-nsi/road-nsi.csv", "road-accidents-nsi.csv"), ("../road-police/road-police.csv", "road-police.csv")],
    "crime": [("mvr_crimes_by_year.csv", "crime-mvr-by-year.csv"), ("mvr_crimes_by_kind.csv", "crime-mvr-by-kind.csv"),
              ("mvr_crimes_by_province.csv", "crime-mvr-by-province.csv"),
              ("mvr_crimes_monthly.csv", "crime-mvr-monthly.csv"), ("recorded_offences_eu.csv", "crime-eu.csv"),
              ("../justice/justice.csv", "courts-and-convictions-nsi.csv")],
    "pensions": [("monthly.csv", "pensions-monthly.csv"), ("by_type.csv", "pensions-by-type.csv"),
                 ("pension_spending_eu.csv", "pension-spending-eu.csv")],
    "loans": [("interest_rates.csv", "bnb-interest-rates.csv"), ("loans_outstanding.csv", "bnb-loans-outstanding.csv")],
    "extdebt": [("external_debt.csv", "bnb-external-debt.csv"), ("external_debt_gdp.csv", "bnb-external-debt-gdp.csv"),
                ("reserves.csv", "bnb-reserves.csv")],
    "householdenergy": [("electricity.csv", "household-electricity-tariffs.csv"),
                        ("heating.csv", "district-heating-prices.csv"),
                        ("household-energy.csv", "household-energy-eurostat.csv")],
    "electricity": [("household_prices.csv", "electricity-household-prices.csv"),
                    ("business_prices.csv", "electricity-business-prices.csv")],
    "publicfinance": [("debt_quarterly.csv", "government-debt-quarterly.csv"),
                      ("deficit_debt_yearly.csv", "government-deficit-debt-yearly.csv"),
                      ("revenue_spending.csv", "government-revenue-spending.csv"),
                      ("spending_by_function.csv", "government-spending-by-function.csv"),
                      ("imf_forecasts.csv", "imf-forecasts-government-debt.csv")],
    "vacancies": [("job_vacancy_rate.csv", "job-vacancy-rate.csv"),
                  ("nsi_job_vacancies.csv", "job-vacancies-nsi.csv")],
    "rail": [("rail_accidents.csv", "rail-accidents.csv"), ("rail_victims.csv", "rail-victims.csv"),
             ("train_km.csv", "train-km.csv")],
    "trade": [("balance_of_payments.csv", "balance-of-payments.csv"), ("fdi_monthly.csv", "fdi-monthly.csv"),
              ("fdi_yearly.csv", "fdi-yearly.csv"), ("fdi_stock_by_country.csv", "fdi-by-country.csv"),
              ("trade_partners.csv", "trade-partners.csv")],
    "migration": [("international_migration.csv", "migration-international.csv"),
                  ("international_migration_by_citizenship.csv", "migration-by-citizenship.csv"),
                  ("international_migration_by_age.csv", "migration-by-age.csv")],
    "farm": [("farm_income_per_worker.csv", "farm-income-per-worker.csv"),
             ("farm_accounts_values.csv", "farm-output-values.csv")],
}


def page(title: str, description: str, path: str, body: str) -> str:
    e = html.escape
    verify = (f'\n<meta name="google-site-verification" content="{SITE_VERIFICATION}">'
              if SITE_VERIFICATION and path == "/" else "")
    cookie_link = ('<button class="cookie-settings" type="button" hidden>Cookie settings</button>'
                   if GA_ID else "")
    consent = (f'\n<script src="/assets/consent.js?v={ASSET_V}" data-ga="{GA_ID}" defer></script>'
               if GA_ID else "")
    hero = f'\n<script src="/assets/hero.js?v={ASSET_V}" defer></script>' if path == "/" else ""
    support_pop_on = support.popup_on(path)
    support_pop = "\n" + support.popup_html() if support_pop_on else ""
    support_pop_js = f'\n<script src="/assets/support-popup.js?v={ASSET_V}" defer></script>' if support_pop_on else ""
    body = embed.fill_share_title(body, title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{SITE_URL}{path}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
{seo.head(title, description, path)}{verify}
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#FAFAF7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#141416" media="(prefers-color-scheme: dark)">
<script>{THEME_BOOT};{MOTION_BOOT}</script>
{FONTS_HEAD}
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" href="/assets/logo.svg?v={ASSET_V}" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/style.css?v={ASSET_V}">
</head>
<body>
<header class="site-head">
  <div class="wrap head-row">
    <a class="brand" href="/"><img src="/assets/logo.svg?v={ASSET_V}" width="28" height="28" alt=""><b>Bulgaria</b> <span>in Numbers</span></a>
    <nav class="topics" aria-label="Topics">{nav.menus(available_pages())}</nav>
    <div class="util"><a href="/newsletter/">Newsletter</a><a href="/contact/">Contact</a>{THEME_BUTTON}</div>
  </div>
</header>
<main class="wrap">
{body}
{"" if path.startswith(NO_SIGNUP_PATHS) else signup_block()}{support.note(path)}
</main>
<footer class="site-foot">
  <div class="wrap">
    <p class="foot-links"><a href="/method/">How we get the numbers</a><a href="/about/">How this site is made</a><a href="/newsletter/">Newsletter</a><a href="/contact/">Contact</a><a href="/corrections/">Corrections</a><a href="/privacy/">Privacy</a>{support.footer_link()}{cookie_link}{social_links.icons_html()}</p>
  </div>
</footer>{support_pop}
<script src="/assets/theme.js?v={ASSET_V}" defer></script>
<script src="/assets/nav.js?v={ASSET_V}" defer></script>
<script src="/assets/fold.js?v={ASSET_V}" defer></script>
<script src="/assets/search.js?v={ASSET_V}" defer></script>
<script src="/assets/chart.js?v={ASSET_V}" defer></script>
<script src="/assets/motion.js?v={ASSET_V}" defer></script>{hero}
<script src="/assets/forms.js?v={ASSET_V}" defer></script>{consent}{support_pop_js}
</body>
</html>
"""


# NSI's announcement of November 18, 2026 on using retail chains' price data from January 2027.
NSI_SCANNER_NEWS = ("https://www.nsi.bg/en/news/the-national-statistical-institute-has-successfully-completed-a-"
                    "project-on-the-experimental-calculation-of-price-dynamics-for-food-and-beverages-from-"
                    "retail-chains-9901")


def inflation_page(by_geo, meta, cpi=None, cpi_meta=None) -> tuple[str, dict]:
    bg, ea, eu = by_geo["BG"], by_geo.get("EA", []), by_geo.get("EU27_2020", [])
    cur = bg[-1]
    ya = year_before(cur["period"])
    ea_cur = next((r for r in reversed(ea) if r["period"] == cur["period"]), None)
    eu_last = eu[-1] if eu else None
    flash = cur["status"] == "e"

    lead = tt.headline_sentence(cur, ya)
    paras = [lead + " " + tt.trend_sentence(bg), tt.basket_sentence(cur, ya),
             tt.comparison_sentence(cur, ea_cur, eu_last)]
    paras = [p.strip() for p in paras if p.strip()]

    start = bg[-CHART_MONTHS]["period"] if len(bg) >= CHART_MONTHS else bg[0]["period"]
    chart_series = [
        {"name": "Bulgaria", "key": "bg",
         "points": [r for r in bg if r["period"] >= start]},
        {"name": "Euro area", "key": "ea",
         "points": [r for r in ea if r["period"] >= start]},
    ]
    if cpi:
        chart_series[0]["name"] = "Bulgaria, EU method"
        chart_series[0]["end_label"] = "Bulgaria,\nEU method"
        chart_series[1]["end_label"] = "Euro area"
        chart_series.insert(1, {"name": "Bulgaria, national method", "end_label": "Bulgaria,\nnational", "key": "cpi", "points": [
            {**r, "status": "e" if r["status"] == "p" else ""} for r in cpi if r["period"] >= start]})
    chart_title = f"Annual inflation, Bulgaria and euro area, {month_name(start)} to {month_name(cur['period'])}"
    pad = 96 if cpi else 84
    gap_opts = dict(gap=("bg", "ea"), notes=True)
    chart = (line_chart(chart_series, chart_title, 720, 360, "wide", pad_r=pad, **gap_opts)
             + line_chart(chart_series, chart_title, 360, 300, "narrow", pad_r=pad, **gap_opts))

    idx = {g: {r["period"]: r for r in s} for g, s in by_geo.items()}
    if cpi:
        # NSI marks its flash month "p"; the table shows it with the same star as a Eurostat flash.
        idx["CPI"] = {r["period"]: {**r, "status": "e" if r["status"] == "p" else ""} for r in cpi}
    cpi_cur = cpi[-1] if cpi else None
    cpi_text = tt.cpi_sentence(cpi_cur, idx["BG"].get(cpi_cur["period"])) if cpi_cur else ""

    def cell(g, p):
        r = idx.get(g, {}).get(p)
        if not r:
            return '<td class="na">n/a</td>'
        star = '<span class="flag" title="Flash estimate">*</span>' if r["status"] == "e" else ""
        return f"<td>{tt.fmt_pct(r['value'])}{star}</td>"

    trows = "\n".join(
        f"<tr><th scope=\"row\">{month_short(r['period'])}</th>{cell('BG', r['period'])}"
        f"{cell('CPI', r['period']) if cpi else ''}"
        f"{cell('EA', r['period'])}{cell('EU27_2020', r['period'])}</tr>"
        for r in reversed(bg[-TABLE_MONTHS:]))
    any_flash = (any(r["status"] == "e" for s in by_geo.values() for r in s[-TABLE_MONTHS:])
                 or any(r["status"] == "p" for r in (cpi or [])[-TABLE_MONTHS:]))

    flash_note = ('<p class="badge">Flash estimate. Eurostat publishes the final figure '
                  'around the middle of the following month.</p>') if flash else ""
    flash_note = page_nsi.hicp_final_note(cur) or flash_note
    e = html.escape
    chips = []
    if len(bg) > 1:
        d = cur["value"] - bg[-2]["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} pts on {month_short(bg[-2]['period'])}"))
    if ea_cur:
        d = cur["value"] - ea_cur["value"]
        chips.append(viz.chip(d, f"{viz.signed(d)} pts vs euro area"))
    trend = viz.trend(chips, [r["value"] for r in bg[-24:]],
                      caption=f"Last two years, {month_short(bg[-24:][0]['period'])} to {month_short(cur['period'])}",
                      note=viz.record_note(bg, month_name))
    heat_title = f"Annual inflation in Bulgaria by month, {month_name(bg[0]['period'])} to {month_name(cur['period'])}"
    heat = viz.heatmap(bg, heat_title)
    calc = price_calculator()
    body = f"""
<article class="indicator">
  {nav.kicker("inflation")}
  <h1>Inflation in Bulgaria</h1>
  <section class="hero">
    {embed.headline("inflation-headline", "/inflation/", "Annual inflation in Bulgaria", f"""
      <span class="num">{tt.fmt_pct(cur['value'])}</span>
      <span class="num-label">Annual inflation, {month_name(cur['period'])}</span>
      {trend}
      {flash_note}""",
                    source=f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=DATABROWSER)}
    <div class="explain">
      {''.join(f'<p>{e(p)}</p>' for p in paras)}
    </div>
  </section>

  <section class="block">
    <h2>Five years of price growth compared with the euro area</h2>
    {embed.block("inflation", "/inflation/", chart_title,
                 ('<span class="key s-bg"></span>Bulgaria, EU method (HICP, Eurostat) '
                  '<span class="key s-cpi"></span>Bulgaria, national method (CPI, NSI) '
                  if cpi else '<span class="key s-bg"></span>Bulgaria ') + '<span class="key s-ea"></span>Euro area, EU method '
                 '<span class="key gap-up"></span>Bulgaria (EU method) higher <span class="key gap-down"></span>Bulgaria lower '
                 '<span class="hint">Annual rate of change, %. A hollow dot marks a flash estimate.'
                 + (' Bulgaria has two lines because it has two official measures: the EU method, used to '
                    'compare countries, and the national method of its statistics institute (NSI), which '
                    'Bulgarian news usually quotes.' if cpi else '') + '</span>',
                 chart, f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}"
                 + (f"; national CPI: NSI, {cpi_meta['file']}" if cpi else ""),
                 DATABROWSER)}
  </section>

  <section class="block two">
    <div>
      <h2>Why we use the EU's harmonized index</h2>
      <p>This page uses the Harmonised Index of Consumer Prices (HICP), which every EU country
      calculates the same way so that rates can be compared. Bulgaria's National Statistical
      Institute also publishes a national consumer price index (CPI). The CPI weights goods and
      services by what Bulgarian households spend, while the HICP counts all consumer spending
      inside the country, including by foreign tourists. Because of this the two rates often
      differ, and news reports in Bulgaria usually quote the CPI.</p>{f"""
      <p class="cpi-figure"><span class="num">{tt.fmt_pct(cpi_cur['value'])}</span>
      <span class="num-label">National CPI (NSI), {month_name(cpi_cur['period'])}{', flash estimate' if cpi_cur['status'] == 'p' else ''}</span></p>
      <p>{e(cpi_text)}</p>""" if cpi_cur else ""}
      <p>Starting with the January 2027 figures, NSI's consumer price indices also use the prices of
      food and drinks sold in Bulgaria's largest supermarket chains, which the chains send to NSI
      directly. <a href="{NSI_SCANNER_NEWS}">NSI says</a> the method makes the indices more accurate,
      and it tested it throughout 2026 alongside the official figures.</p>
    </div>
    <div>
      <h2>What the inflation rate measures</h2>
      <p>The annual rate compares the price of a fixed basket of goods and services with the
      same month a year earlier. It is an average. Your own costs can rise faster or slower
      depending on how much of your budget goes on food, energy or rent.</p>{EURO_LINK if page_euro.available() else ""}
    </div>
  </section>

{countries_section(bg, ea)}
{core_inflation.section("/inflation/", fmt_date, bg) if core_inflation.available() else ""}
  <section class="block">
    <h2>Every month since {bg[0]['period'][:4]} at a glance</h2>
    <p>Each square is one month's annual inflation rate. Green means prices were lower than a year
    earlier, and the deeper the red, the faster they were rising.</p>
    {embed.visual("inflation-heatmap", "/inflation/", heat_title, heat, legend="HICP, annual rate of change, %.",
                  source=f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                  source_url=DATABROWSER)}
    <p class="note">Bulgaria, HICP, annual rate of change, %. Eurostat, dataset {e(meta['dataset'])}.{' <span class="flag">*</span> Flash estimate.' if flash else ''}</p>
  </section>
{calc}
{page_nsi.inflation_section(fmt_date)}  <section class="block">
    <h2>Month by month for the last two years</h2>
    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Month</th><th scope="col">Bulgaria{' (HICP)</th><th scope="col">Bulgaria (national CPI)' if cpi else ''}</th><th scope="col">Euro area</th><th scope="col">EU</th></tr></thead>
      <tbody>
{trows}
      </tbody>
    </table>
    </div>
    {'<p class="note"><span class="flag">*</span> Flash estimate, subject to revision.</p>' if any_flash else ''}
    <p class="download"><a href="/data/inflation-hicp-annual-rate.csv" download>Download the full series as CSV</a> (from {month_name(bg[0]['period'])}){f""". National CPI from NSI: <a href="/data/inflation-nsi-cpi-annual-rate.csv" download>CSV</a> (from {month_name(cpi[0]['period'])})""" if cpi else ""}</p>
  </section>

  <section class="block source">
    <h2>Source and method</h2>
    <dl>
      <dt>Institution</dt><dd>Eurostat, the statistical office of the European Union</dd>
      <dt>Dataset</dt><dd><a href="{DATABROWSER}">{e(meta.get('dataset_label') or 'HICP, monthly data (annual rate of change)')}</a>, code {e(meta['dataset'])}</dd>
      <dt>Series</dt><dd>All items (coicop18 TOTAL), annual rate of change (RCH_A). Euro area is the changing composition aggregate (EA). EU is EU27_2020.</dd>
      {core_inflation.source_row(fmt_date) if core_inflation.available() else ""}
      <dt>Latest period</dt><dd>{month_name(cur['period'])}{' (flash estimate)' if flash else ''}</dd>
      <dt>Updated by Eurostat</dt><dd>{fmt_date(meta.get('eurostat_updated', ''))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(meta['retrieved'])}, <a href="{e(meta['query_url'])}">API query</a></dd>
    </dl>
{f"""    <h3>National CPI</h3>
    <dl>
      <dt>Institution</dt><dd>{e(cpi_meta['institution'])}</dd>
      <dt>Table</dt><dd><a href="{e(cpi_meta['page_url'])}">Consumer price indices</a>, corresponding month of the previous year = 100, row "Total CPI", from the time series file <a href="{e(cpi_meta['file_url'])}">{e(cpi_meta['file'])}</a></dd>
      <dt>Latest period</dt><dd>{month_name(cpi_cur['period'])}{' (flash estimate)' if cpi_cur['status'] == 'p' else ''}</dd>
      <dt>File updated by NSI</dt><dd>{fmt_date(page_wages._http_date(cpi_meta.get('file_last_modified', '')))}</dd>
      <dt>Retrieved</dt><dd>{fmt_date(cpi_meta['retrieved'])}</dd>
    </dl>
""" if cpi_cur else ""}    <p>Text is generated from the data by code. Figures are rounded to one decimal place, as Eurostat and NSI publish them.</p>
  </section>

  <section class="block reuse">
    <h2>Reuse</h2>
    <p>The text and chart on this page are licensed under
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Please credit
    Bulgaria in Numbers with a link to this page. The underlying data is
    &copy; European Union, published by Eurostat and reused under its
    <a href="https://ec.europa.eu/eurostat/about-us/policies/copyright">copyright policy</a>.{" National CPI figures come from the National Statistical Institute of Bulgaria." if cpi else ""}</p>
  </section>
</article>
"""
    summary = {"value": cur["value"], "period": cur["period"], "flash": flash, "lead": lead, "paras": paras,
               "source": {"label": f"Eurostat, dataset {meta['dataset']}", "url": DATABROWSER,
                          "retrieved": meta["retrieved"]}}
    title = f"Inflation in Bulgaria: {tt.fmt_pct(cur['value'])} in {month_name(cur['period'])}"
    return page(title, lead, "/inflation/", body), summary


EU_INFLATION_CSV = DATA_DIR / "hicp_eu_countries.csv"
EU_INFLATION_META = DATA_DIR / "hicp_eu_meta.json"
NEIGHBORS = [("RO", "Romania"), ("EL", "Greece"), ("HR", "Croatia")]


def countries_section(bg: list[dict], ea: list[dict]) -> str:
    """Bulgaria among the EU countries (fetch_inflation_eu.py): a ranking for the latest month
    most countries have, and small charts of Bulgaria beside three neighbors on one scale.
    Empty until the first fetch has run."""
    if not (EU_INFLATION_CSV.exists() and EU_INFLATION_META.exists()):
        return ""
    with EU_INFLATION_CSV.open(newline="", encoding="utf-8") as f:
        rows = [{**r, "value": float(r["value"])} for r in csv.DictReader(f)]
    meta = json.loads(EU_INFLATION_META.read_text())
    by: dict[str, dict[str, dict]] = {}
    for r in rows:
        by.setdefault(r["geo"], {})[r["period"]] = r
    count: dict[str, int] = {}
    for r in rows:
        count[r["period"]] = count.get(r["period"], 0) + 1
    months = [p for p, n in count.items() if n >= 20]
    if not months or "BG" not in by:
        return ""
    p = max(months)
    vals = {g: s[p]["value"] for g, s in by.items() if p in s}
    if "BG" not in vals:
        return ""
    ranked = ranks.order(vals, high_first=True)
    place = ranks.phrase(ranked, "highest")
    bars = ranks.bars(ranked, lambda v: f"{v:.1f}%".replace("-", "\u2212"))
    star = any(by[g][p]["status"] == "e" for g in vals)
    e = html.escape
    lead = (f"In {month_name(p)}, Bulgaria's annual inflation rate of {vals['BG']:.1f}% was {place}." if place else "")

    # Small multiples: Bulgaria (blue) and one neighbor (gray) per chart, shaded between.
    start = bg[-CHART_MONTHS]["period"] if len(bg) >= CHART_MONTHS else bg[0]["period"]
    bg_pts = [r for r in bg if r["period"] >= start]
    nb = [(name, [by[g][q] for q in sorted(by.get(g, {})) if q >= start]) for g, name in NEIGHBORS]
    nb = [(name, pts) for name, pts in nb if len(pts) > 12]
    if not nb:
        return ""
    allv = [r["value"] for r in bg_pts] + [r["value"] for _n, pts in nb for r in pts]
    dom = (min(allv), max(allv))
    multiples = []
    for name, pts in nb:
        series = [{"name": "Bulgaria", "key": "bg", "points": bg_pts},
                  {"name": name, "key": "ea", "points": [{**r, "status": r["status"]} for r in pts]}]
        title = f"Annual inflation, Bulgaria and {name}, {month_name(start)} to {month_name(bg_pts[-1]['period'])}"
        svg = line_chart(series, title, 340, 230, "", gap=("bg", "ea"), y_domain=dom,
                         x_label=lambda q: q[:4] if q.endswith("-01") and int(q[:4]) % 2 == 0 else None)
        multiples.append(f'<figure class="multiple"><figcaption>Bulgaria and {e(name)}</figcaption>'
                         f'<div class="chart-wrap">{svg}</div></figure>')
    return f"""  <section class="block">
    <h2>How Bulgaria compares with other EU countries</h2>
    <p>{e(lead)} The list runs from the highest rate to the lowest.</p>
    {embed.visual("inflation-eu", "/inflation/", f"Annual inflation across the EU, {month_name(p)}", f"""<ol class="ranking">
{bars}
    </ol>""",
                  legend="Annual rate of change, %, HICP." + (" Some figures are flash estimates." if star else ""),
                  source=f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}", source_url=DATABROWSER)}
    <p class="note">Annual rate of change, %, {month_name(p)}, HICP.{" Some figures are flash estimates." if star else ""}{e(ranks.missing(ranked, month_name(p)))} Eurostat, dataset {e(meta['dataset'])}, retrieved {fmt_date(meta['retrieved'])}.</p>
    <h3 class="multiples-title">Bulgaria beside its neighbors</h3>
    {embed.visual("inflation-neighbors", "/inflation/",
                  f"Annual inflation, Bulgaria and its neighbors, {month_name(start)} to {month_name(bg_pts[-1]['period'])}",
                  f"""<p class="legend"><span class="key s-bg"></span>Bulgaria <span class="key s-ea"></span>Neighbor {viz.GAP_KEYS}<span class="hint">Annual inflation, %, on one scale so the charts can be compared.</span></p>
    <div class="multiples">{"".join(multiples)}</div>""",
                  source=f"Eurostat, dataset {meta['dataset']}, retrieved {fmt_date(meta['retrieved'])}",
                  source_url=DATABROWSER, noun="charts")}
    <p class="download"><a href="/data/inflation-eu-countries.csv" download>Download all EU countries as CSV</a> (from {month_name(min(r['period'] for r in rows))})</p>
  </section>
"""


def price_calculator() -> str:
    """'What does 100 euros of shopping from month X cost now?' from the HICP all-items index
    (Eurostat prc_hicp_minr, 2025=100), the same file as the prices-since-the-euro page. The
    page works without JavaScript: the default answer (a year earlier) is written here, and
    assets/calc.js recomputes it when the reader picks another month."""
    if not page_euro.available():
        return ""
    idx, meta, _studies = page_euro.load()
    s = idx.get(("BG", "TOTAL"), {})
    periods = sorted(s)
    if len(periods) < 13:
        return ""
    now = periods[-1]
    est = s[now]["status"] == "e"
    # Default: December 2025, the last month before the euro; else a year before the latest.
    default = "2025-12" if "2025-12" in s and now > "2025-12" else (year_before(now) if year_before(now) in s else periods[0])
    data = {p: s[p]["value"] for p in periods}

    def cost(p):
        return 100 * s[now]["value"] / s[p]["value"]
    picks = periods[:-1]
    now_txt = month_name(now) + (" (flash estimate)" if est else "")
    return f"""  <section class="block">
    <h2>What 100 euros of shopping from an earlier month costs now</h2>
    <div class="calc" data-index='{html.escape(json.dumps(data))}' data-now="{now}" data-now-label="{html.escape(now_txt)}">
      <div>
        <label for="calc-month">Slide to the month the shopping was bought</label>
        <span class="calc-month" id="calc-when" aria-live="polite">{month_name(default)}</span>
        <input type="range" id="calc-month" min="0" max="{len(picks) - 1}" step="1" value="{picks.index(default)}"
               data-periods='{html.escape(json.dumps(picks))}' aria-valuetext="{month_name(default)}">
        <span class="calc-ends"><span>{month_short(picks[0])}</span><span>{month_short(picks[-1])}</span></span>
      </div>
      <div>
        <div class="calc-out" id="calc-out">&euro;{cost(default):.2f}</div>
        <p class="calc-text" id="calc-text">is what the same mix of goods and services costs in {now_txt}, if its
        price moved with all consumer prices in Bulgaria since {month_name(default)}.</p>
      </div>
    </div>
    <p class="note">Bulgaria, HICP all items, index 2025=100, {month_name(periods[0])} to {month_name(now)}. Eurostat, dataset {html.escape(meta.get('dataset', 'prc_hicp_minr'))}, retrieved {fmt_date(meta['retrieved'])}. Rounded to the cent. Your own shopping can differ from the average.</p>
  </section>
<script src="/assets/calc.js?v={ASSET_V}" defer></script>"""


def moved_hubs() -> dict[str, str]:
    """A redirect (301 rule for Apache, HTML fallback) at the address of every topic that was merged into another (nav.MOVED_HUBS)."""
    out = {}
    for old, new in nav.MOVED_HUBS.items():
        out[old.strip("/") + "/.htaccess"] = (
            "# This topic moved in December 2026.\n<IfModule mod_rewrite.c>\nRewriteEngine On\n"
            f"RewriteRule ^ {SITE_URL}{new} [R=301,L]\n</IfModule>\n")
        name = html.escape(next(t["name"] for t in nav.TOPICS if t["path"] == new))
        out[old.strip("/") + "/index.html"] = (
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="robots" content="noindex">\n<title>{name} | Bulgaria in Numbers</title>\n'
            f'<link rel="canonical" href="{SITE_URL}{new}">\n'
            f'<meta http-equiv="refresh" content="0; url={new}">\n</head>\n'
            f'<body><p>This topic is now part of <a href="{new}">{name}</a>.</p></body>\n</html>\n')
    return out


def corrections_page() -> str:
    body = """
<article class="indicator">
  <h1>Corrections</h1>
  <p>When we get something wrong, we fix it and record the change here with the date.</p>
  <h2>December 29, 2026: Road deaths article</h2>
  <p>Our <a href="/articles/road-deaths-2026/">article on road deaths in 2026</a> said that 11 people died in the
  crashes on the Trakia motorway on November 10. That was the toll a day later. It rose to 13 by November 14, as
  <a href="https://www.novinite.com/view_news.php?id=241612">Novinite reported</a>. Without those crashes, deaths in January to
  November would be 36 higher than a year earlier, where we had written 38. The totals from the Ministry of Interior were
  not affected.</p>
  <h2>December 13, 2026: Fuel prices</h2>
  <p>The page compared the latest Bulgarian petrol price with the European Commission's bulletin of
  November 30, 2026, and said it had fallen 10.2% in a week. The Bulgarian figures in that bulletin
  are far out of line with the weeks before and after it (petrol €1.59, against €1.48 a week earlier
  and €1.43 a week later; LPG €0.65, against €0.76 and €0.77), and Bulgarian pump price trackers
  show no such swing. The page now compares with the last bulletin before such a week, says why,
  and marks these weeks in the table. The figures themselves are still shown as the Commission
  published them.</p>
</article>
"""
    return page("Corrections | Bulgaria in Numbers",
                "Every correction to figures or text on Bulgaria in Numbers, with the date it was made.",
                "/corrections/", body)


def about_page() -> str:
    body = """
<article class="indicator">
  <h1>How this site is made</h1>
  <p class="lead">Bulgaria in Numbers is an independent site. Every figure on it comes from a
  public source, which is named and linked beside the figure.</p>
  <h2>Where the numbers come from</h2>
  <p>A program runs four times a day. It downloads the latest data from Eurostat, the National
  Statistical Institute, the European Commission and the Commission for Consumer Protection,
  checks it, and rebuilds the pages, charts and downloads from it. If a download fails or a value
  moves in a way that looks implausible, the old figures stay up until the change has been checked
  by hand. Only two kinds of figure are entered by hand: the minimum wage amounts, copied from the
  decrees published in the State Gazette, and one estimate from the European Central Bank on the
  prices since the euro page. Both are marked as such where they appear. The institutions
  behind the figures are listed on <a href="/method/">How we get the numbers</a>.</p>
  <h2>How we use AI</h2>
  <p>We use an AI assistant, Claude by Anthropic, to help write the code that runs the site and to
  draft the sentence templates that turn the data into plain English. The AI does not supply any
  figures. Each number in the text is filled in by the code from the downloaded data, so a sentence
  such as "prices rose 6.0%" changes only when the official figure changes. A person reviews the
  code, the wording and the published pages, and checks the figures against the original sources.</p>
  <h2>When we get something wrong</h2>
  <p>If something looks wrong, please <a href="/contact/">tell us</a>. Every correction is listed
  with its date on the <a href="/corrections/">corrections page</a>.</p>""" + support.about_section() + """
</article>
"""
    return page("How this site is made | Bulgaria in Numbers",
                "Where the figures on Bulgaria in Numbers come from, how they are checked, and how "
                "we use AI to build the site.",
                "/about/", body)


CONTACT_ERRORS = {
    "email": "That email address does not look right. Please check it and send the form again.",
    "short": "The message is too short. A sentence or two is enough for us to understand what you need.",
    "long": "The message is longer than 5,000 characters. Please shorten it, or split it into two messages.",
    "limit": "Too many messages have come from your connection in the last hour. Please try again later.",
    "send": "Your message could not be sent because of a problem on our side. Please try again in a few minutes.",
    "offline": "The form is not connected to a mailbox yet, so your message was not sent. "
               "Please check back in a few days.",
}


def contact_page() -> str:
    errors = "\n".join(f'  <p class="notice" id="err-{k}" role="alert">{v}</p>'
                       for k, v in CONTACT_ERRORS.items())
    body = f"""
<article class="indicator contact">
  <h1>Contact</h1>
  <div class="contact-grid">
  <div class="contact-intro">
  <p class="lead">Write to us if a figure looks wrong, if you want to reuse our charts or data, or if
  there is a question about Bulgaria you would like us to answer with official numbers.</p>
  <p>If you think something on the site is wrong, please name the page and the figure. We check every
  report against the original source, and when we make a mistake we fix it and list it on the
  <a href="/corrections/">corrections page</a>.</p>
  <p class="follow-label">Follow us</p>
  {social_links.icons_html("social-icons large")}
  </div>
  <div class="contact-main">
{errors}
  <form class="contact-form" method="post" action="/contact/send.php">
    <label for="c-name">Your name <span class="opt">(optional)</span></label>
    <input id="c-name" name="name" type="text" maxlength="100" autocomplete="name">

    <label for="c-email">Your email</label>
    <input id="c-email" name="email" type="email" required maxlength="200" autocomplete="email">
    <span class="hint">We only use it to reply to you.</span>

    <label for="c-topic">What is it about?</label>
    <select id="c-topic" name="topic">
      <option value="question">A question about a figure</option>
      <option value="correction">A possible error or correction</option>
      <option value="data">Data or reuse request</option>
      <option value="media">Media inquiry</option>
      <option value="other" selected>Something else</option>
    </select>

    <label for="c-message">Message</label>
    <textarea id="c-message" name="message" rows="8" required minlength="10" maxlength="5000"></textarea>

    <div class="hp" aria-hidden="true">
      <label for="c-website">Leave this field empty</label>
      <input id="c-website" name="website" type="text" tabindex="-1" autocomplete="off">
    </div>
    <input type="hidden" name="t" value="">

    <button type="submit">Send message</button>
  </form>
  <p class="note">Your message reaches us by email. The website does not store it, and we do not
  share your address with anyone or add it to any mailing list.</p>
  </div>
  </div>
</article>
<script>document.querySelector('.contact-form input[name="t"]').value=Math.floor(Date.now()/1000)</script>
"""
    return page("Contact | Bulgaria in Numbers",
                "Send a question, a correction or a data request to Bulgaria in Numbers.", "/contact/", body)


def contact_sent_page() -> str:
    body = """
<article class="indicator contact">
  <h1>Thank you</h1>
  <p class="lead">Your message is on its way. We read everything that comes in and usually reply
  within a few days.</p>
  <p><a href="/">Back to the homepage</a></p>
</article>
"""
    out = page("Message sent | Bulgaria in Numbers", "Your message was sent.", "/contact/sent/", body)
    return out.replace("<head>\n", '<head>\n<meta name="robots" content="noindex">\n', 1)


def images_handler() -> str:
    """The sign-in page for the private social images (scripts/social_images.py)."""
    return (TEMPLATES / "my_images.php").read_text().replace("__CONTACT_EMAIL__", CONTACT_EMAIL)


def contact_handler() -> str:
    import re
    if CONTACT_EMAIL and not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", CONTACT_EMAIL):
        raise SystemExit(f"CONTACT_EMAIL is not a valid address: {CONTACT_EMAIL!r}")
    return (TEMPLATES / "contact_send.php").read_text().replace("__CONTACT_EMAIL__", CONTACT_EMAIL)


def main() -> int:
    by_geo, meta = load()
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    shutil.copytree(STATIC_DIR, SITE_DIR)
    cpi, cpi_meta = load_cpi()
    inf_html, summary = inflation_page(by_geo, meta, cpi, cpi_meta)
    wages_html, wage_summary, minw_summary = page_pay.build(page, fmt_date, by_geo["BG"])
    unemp_html, unemp_summary = page_unemployment.build(page, fmt_date)
    pop_html, pop_summary = page_population.build(page, fmt_date)
    gdp_html, gdp_summary = page_gdp.build(page, fmt_date)
    inno_html, inno_summary = (page_innovation.build(page, fmt_date) if page_innovation.available()
                               else (None, None))
    ind_html, ind_summary = (page_industry.build(page, fmt_date) if page_industry.available()
                             else (None, None))
    new_built = {pid: mod.build(page, fmt_date) for pid, mod in NEW_PAGES.items() if mod.available()}
    # The fuel page appears once its first fetch has stored data.
    has_fuel = (page_fuel.DATA_DIR / "meta.json").exists()
    fuel_html, fuel_summary = page_fuel.build(page, fmt_date) if has_fuel else ("", None)
    # The basket page appears once the first KZP archive has been stored.
    basket_html, basket_summary = (page_basket.build(page, fmt_date) if page_basket.available()
                                   else (None, None))
    # The prices since the euro page appears once its first fetch has stored data.
    euro_html, euro_summary = (page_euro.build(page, fmt_date) if page_euro.available() else (None, None))
    summaries = {"inflation": summary, "average-wage": wage_summary,
                 "minimum-wage": minw_summary, "unemployment": unemp_summary,
                 "population": pop_summary, "gdp": gdp_summary, "industry": ind_summary,
                 "ai": inno_summary,
                 **{pid: s for pid, (_h, s) in new_built.items()},
                 "petrol": fuel_summary, "basket": basket_summary,
                 "euro": euro_summary}
    # Topic hubs, the All numbers index and the search page (scripts/hubs.py).
    hub_files, figure_rows = hubs.build(page, fmt_date, summaries, available_pages(), ASSET_V)
    for path, content in [("inflation/index.html", inf_html),
                          ("wages/index.html", wages_html),
                          *page_pay.redirects(SITE_URL).items(),
                          ("unemployment/index.html", unemp_html),
                          ("population/index.html", pop_html),
                          ("gdp-per-person/index.html", gdp_html),
                          *([("industrial-production/index.html", ind_html)] if ind_html else []),
                          *([("innovation-and-ai/index.html", inno_html)] if inno_html else []),
                          *[(NEW_PAGES[pid].PATH.strip("/") + "/index.html", h) for pid, (h, _s) in new_built.items()],
                          *([("fuel-prices/index.html", fuel_html)] if has_fuel else []),
                          *([("shopping-basket/index.html", basket_html)] if basket_html else []),
                          *([("prices-since-euro/index.html", euro_html)] if euro_html else []),
                          ("index.html", home.build(page, fmt_date, summaries,
                                                    lead_html=latest.lead_article(page))),
                          *moved_hubs().items(),
                          *hub_files.items(),
                          ("corrections/index.html", corrections_page()),
                          ("about/index.html", about_page()),
                          *page_method.build(page).items(),
                          ("contact/index.html", contact_page()),
                          ("contact/sent/index.html", contact_sent_page()),
                          ("contact/send.php", contact_handler()),
                          ("my-images/index.php", images_handler()),
                          *analysis.build(page).items(),
                          *latest.build(page).items(),
                          *page_newsletter.build(page, NEWSLETTER_FROM, analytics=bool(GA_ID),
                                                 figures=home.figures_for(page_newsletter.SAMPLE, summaries)).items(),
                          *support.page_html(page).items(),
                          *embed_pages().items()]:
        out = SITE_DIR / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content)
    (SITE_DIR / "data").mkdir(exist_ok=True)
    shutil.copy(DATA_DIR / "hicp_annual_rate.csv", SITE_DIR / "data" / "inflation-hicp-annual-rate.csv")
    if EU_INFLATION_CSV.exists():
        shutil.copy(EU_INFLATION_CSV, SITE_DIR / "data" / "inflation-eu-countries.csv")
    if cpi:
        shutil.copy(DATA_DIR / "nsi_cpi_annual_rate.csv", SITE_DIR / "data" / "inflation-nsi-cpi-annual-rate.csv")
    shutil.copy(page_wages.DATA_DIR / "average_wage_quarterly.csv", SITE_DIR / "data" / "average-wage-quarterly.csv")
    shutil.copy(page_wages.DATA_DIR / "eu_salary_fte.csv", SITE_DIR / "data" / "eu-salary-full-time.csv")
    shutil.copy(page_unemployment.DATA_DIR / "unemployment_rate.csv", SITE_DIR / "data" / "unemployment-rate.csv")
    shutil.copy(page_minwage.DATA_DIR / "minimum_wage_eurostat.csv", SITE_DIR / "data" / "minimum-wage-eu.csv")
    shutil.copy(page_minwage.DATA_DIR / "decrees.csv", SITE_DIR / "data" / "minimum-wage-decrees.csv")
    shutil.copy(page_population.DATA_DIR / "population_change.csv", SITE_DIR / "data" / "population-change.csv")
    shutil.copy(page_gdp.DATA_DIR / "gdp_aic_pps_index.csv", SITE_DIR / "data" / "gdp-aic-pps-index.csv")
    shutil.copy(page_gdp.DATA_DIR / "gdp_per_person.csv", SITE_DIR / "data" / "gdp-per-person.csv")
    if ind_html:
        shutil.copy(page_industry.DATA_DIR / "industrial_production.csv", SITE_DIR / "data" / "industrial-production.csv")
    if inno_html:
        shutil.copy(page_innovation.DATA_DIR / "ai_use.csv", SITE_DIR / "data" / "ai-use-enterprises.csv")
        shutil.copy(page_innovation.DATA_DIR / "innovation_active.csv", SITE_DIR / "data" / "innovation-active-enterprises.csv")
    for pid in new_built:
        for src, name in NEW_CSV[pid]:
            if (NEW_PAGES[pid].DATA_DIR / src).exists():
                shutil.copy(NEW_PAGES[pid].DATA_DIR / src, SITE_DIR / "data" / name)
    if "electricity" in new_built:
        page_electricity.write_downloads(SITE_DIR / "data")
        page_electricity.copy_files(SITE_DIR / "data")
        if power_mix.available():
            shutil.copy(power_mix.DATA_DIR / "power-mix.csv", SITE_DIR / "data" / "electricity-by-source.csv")
        if renewable_energy.available():
            shutil.copy(renewable_energy.DATA_DIR / "renewable-energy.csv", SITE_DIR / "data" / "renewable-energy.csv")
    for pid, mod, name in (("tourism", trips, "trips-and-visits.csv"), ("tourism", trip_spending, "trip-spending.csv"), ("electricity", energy_output, "energy-production.csv"),
                           ("extdebt", investment_position, "investment-position.csv")):
        if pid in new_built and mod.available():
            shutil.copy(mod.DATA_DIR / f"{mod.DATA_DIR.name}.csv", SITE_DIR / "data" / name)
    # Parts of pages that are always built.
    for mod, name in ((core_inflation, "core-inflation.csv"), (eu_trade, "trade-with-eu.csv"), (jobless, "long-term-unemployment.csv")):
        if mod.available():
            shutil.copy(mod.DATA_DIR / f"{mod.DATA_DIR.name}.csv", SITE_DIR / "data" / name)
    if "migration" in new_built and protection.available():
        shutil.copy(protection.DATA_DIR / "protection.csv", SITE_DIR / "data" / "temporary-protection.csv")
    # Ministry of Finance bulletins dropped into inbox/minfin/: the figures and the archived PDFs.
    if (page_public_finances.MINFIN_DIR / "budget_monthly.csv").exists():
        shutil.copy(page_public_finances.MINFIN_DIR / "budget_monthly.csv", SITE_DIR / "data" / "minfin-budget-monthly.csv")
        shutil.copytree(page_public_finances.MINFIN_DIR / "bulletins", SITE_DIR / "data" / "minfin", dirs_exist_ok=True)
    if (page_public_finances.MINFIN_DIR / "state_budget_monthly.csv").exists():
        shutil.copy(page_public_finances.MINFIN_DIR / "state_budget_monthly.csv", SITE_DIR / "data" / "minfin-state-budget-monthly.csv")
    if (page_public_finances.MINFIN_DIR / "debt_monthly.csv").exists():
        shutil.copy(page_public_finances.MINFIN_DIR / "debt_monthly.csv", SITE_DIR / "data" / "minfin-debt-monthly.csv")
        shutil.copytree(page_public_finances.MINFIN_DIR / "debt", SITE_DIR / "data" / "minfin", dirs_exist_ok=True)
    if (page_public_finances.MINFIN_DIR / "kfp_monthly.csv").exists():
        shutil.copy(page_public_finances.MINFIN_DIR / "kfp_monthly.csv", SITE_DIR / "data" / "minfin-kfp-monthly.csv")
        shutil.copytree(page_public_finances.MINFIN_DIR / "kfp", SITE_DIR / "data" / "minfin", dirs_exist_ok=True)
    if has_fuel:
        shutil.copy(page_fuel.DATA_DIR / "fuel_prices_weekly.csv", SITE_DIR / "data" / "fuel-prices-weekly.csv")
        shutil.copy(page_fuel.DATA_DIR / "fuel_prices_latest_eu.csv", SITE_DIR / "data" / "fuel-prices-eu-latest.csv")
        if page_fuel.hicp_available():
            shutil.copy(page_fuel.HICP_DIR / "fuel-hicp.csv", SITE_DIR / "data" / "fuel-price-changes-eu.csv")
    if basket_html:
        shutil.copy(page_basket.DATA_DIR / "basket_daily.csv", SITE_DIR / "data" / "shopping-basket-daily.csv")
    if (page_basket.DATA_DIR / "hicp_food_annual_rate.csv").exists():
        shutil.copy(page_basket.DATA_DIR / "hicp_food_annual_rate.csv", SITE_DIR / "data" / "food-inflation-hicp.csv")
    if euro_html:
        shutil.copy(page_euro.DATA_DIR / "hicp_index.csv", SITE_DIR / "data" / "hicp-index-since-euro.csv")
    # Published articles, for the ready-made X posts (scripts/social_post.py).
    # Outside site/, so not published.
    private = SITE_DIR.parent / "private" / "social"
    private.mkdir(parents=True, exist_ok=True)
    (private / "articles.json").write_text(json.dumps(
        [{"path": p, "title": a["title"], "chart": a.get("chart", "")} for p, a in seo.ARTICLES.items()],
        indent=1, ensure_ascii=False), encoding="utf-8")
    # Written last, from the finished pages, so every page and article is searchable.
    (SITE_DIR / "search-index.json").write_text(hubs.search_index(SITE_DIR, figure_rows), encoding="utf-8")
    print(f"Built site at {SITE_DIR} ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
