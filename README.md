# Bulgaria in Numbers

Source code for [bulgariainnumbers.eu](https://bulgariainnumbers.eu), a site that explains
Bulgaria through official statistics in plain English.

Every figure on the site is fetched by code from the official source named next to it.
No number is typed in by hand.

## How it works

A GitHub Actions workflow (`.github/workflows/daily.yml`) runs five times a day (the first at 02:17 Sofia, right after NSI's website gets its daily request allowance back). To stay
within the free Actions minutes of a private repository, `scripts/run_plan.py` decides first
which sources each run checks: the first run of the day checks every source and rebuilds the
site; later runs check only sources with a release in the official calendar, a release seen
by the release watch, a dataset Eurostat updated today or yesterday, or a failure earlier
that day, and rebuild and upload the site only if a data file changed. A new source needs a
line in `SOURCES` in that file and `if: contains(steps.plan.outputs.due, ' <id> ')` on its
step. The steps, in order:

1. `scripts/fetch_inflation.py` downloads HICP annual inflation for Bulgaria, the euro area
   and the EU from the Eurostat API (dataset `prc_hicp_minr`), validates it and stores the
   history in `data/inflation/`. If the fetch fails or a value looks wrong (a jump of more
   than 3 points in a month, a revision of more than 1 point to a final figure, a missing
   country or stale data), the script stops, nothing is published and an issue is opened.
2. `scripts/fetch_wages.py` downloads NSI's quarterly average wage workbook
   (`Labour_1.1.2.1_EUR_EN.xlsx`, total for all activities, in euros) and Eurostat's
   full-time adjusted salary per employee (`nama_10_fte`) for the EU countries, validates
   them and stores the history in `data/wages/`. A failure here leaves the last good wage
   data on the site, lets the inflation update go ahead, and marks the run as failed.
3. `scripts/fetch_unemployment.py` downloads the monthly unemployment rate (Eurostat
   `une_rt_m`, seasonally adjusted, ages 15-74 and under 25) for the EU countries, the EU and
   the euro area. `scripts/fetch_minimum_wage.py` downloads monthly minimum wages (Eurostat
   `earn_mw_cur`, euros and PPS) and checks them against `data/minimum-wage/decrees.csv`.
   That file is the only hand-kept data on the site: each row is a Council of Ministers decree
   with its State Gazette issue and a news report, so the page can show a rate before
   Eurostat publishes it. Once Eurostat covers a decree's period, the two must agree within
   one euro or the update stops. Failures in these steps behave like the wage step.
4. `scripts/fetch_population.py` downloads Eurostat `demo_gind` (population on January 1,
   births, deaths, natural change, net migration plus statistical adjustment) for the EU
   countries. `scripts/fetch_gdp.py` downloads GDP and actual individual consumption per
   person in PPS, EU = 100 (Eurostat `prc_ppp_ind_1`, which replaced `prc_ppp_ind`), and GDP
   per person in euros and PPS (`nama_10_pc`). Failures behave like the wage step.
5. `scripts/fetch_fuel.py` downloads the European Commission's Weekly Oil Bulletin price
   history workbook (`Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx`, sheets "Prices
   with taxes" and "Prices wo taxes"). It finds the file link on the bulletin page and falls
   back to the last known address. It keeps Euro-super 95, diesel and LPG in euros per liter:
   weekly history since 2015 for Bulgaria, Greece, Romania, the EU and the euro area in
   `data/fuel/fuel_prices_weekly.csv`, and the latest week for every EU country, with prices
   before tax, in `data/fuel/fuel_prices_latest_eu.csv`. It stops on a layout change, a
   bulletin older than 24 days, a weekly move of more than 12% for petrol or diesel (25% for
   LPG) in a new week, or a revision of more than 5% to a stored Bulgarian price. Failures
   behave like the wage step.
   `scripts/fetch_power_mix.py` downloads monthly electricity generation by source (Eurostat
   `nrg_cb_pem`) for the renewables part of `/electricity-prices/`. Failures behave the same way.
6. `scripts/build_site.py` builds static HTML pages with an SVG chart into `site/`.
   The average and minimum wage share one page, `/wages/` (`scripts/page_pay.py`), with each
   half built from its own data by `page_wages.py` and `page_minwage.py`. The old addresses
   `/average-wage/` and `/minimum-wage/` redirect to it.
   The homepage (`scripts/home.py`) shows the latest figure from every page, grouped by
   topic, then the question of the month beside the questions readers ask. Topics, page names
   and icons for the header menus, page labels, homepage and footer live in `scripts/nav.py`.
   Which question appears is set in
   `homepage.txt`, which can be edited on GitHub; the answers come from the indicator pages'
   own generated text, with their sources.
7. `scripts/social_cards.py` exports a 1080x1350 PNG card for each indicator (the portrait
   size Instagram and Facebook show in full) with a caption text file beside it, into
   `site/social/`. Each card is a small HTML page built from the same data and text helpers
   as the site, photographed by the headless Chrome that GitHub's runners already have
   (set `CHROME_BIN` to use another browser). Fonts (Merriweather and IBM Plex Sans, SIL Open
   Font License) and the logo are kept in `social/`. Before saving, each card checks that no
   text runs off the card or into a chart, and a card that does not fit is left out. The
   cards are published at `/social/` on the site and kept as the `social-cards` download on
   each workflow run for 30 days.
8. `scripts/deploy_ftps.py` uploads changed files to the host over FTPS (main branch only).

Only the Python standard library is used.

## Deploy secrets

Add these under Settings > Secrets and variables > Actions:

- `FTP_HOST` (for example ftp.bulgariainnumbers.eu)
- `FTP_USER`
- `FTP_PASSWORD`
- `FTP_DIR` (optional, defaults to `public_html`)

## Run locally

    python scripts/fetch_inflation.py
    python scripts/fetch_wages.py
    python scripts/fetch_unemployment.py
    python scripts/fetch_minimum_wage.py
    python scripts/fetch_population.py
    python scripts/fetch_gdp.py
    python scripts/fetch_fuel.py
    python scripts/build_site.py
    python -m http.server -d site

## License

Text and charts are published under CC BY 4.0. Data is © European Union, Eurostat, and from the National Statistical Institute of Bulgaria.

## Newsletter signup

The signup form (`scripts/page_newsletter.py`, PHP in `scripts/templates/newsletter_*.php`)
runs on the web host with no outside service. A signup is stored as pending and gets a
confirmation email (double opt-in). Only after the reader clicks the link is the address added
to the list. The list lives in `newsletter-data/` beside `public_html`, which the web server
does not serve; `subscribers.csv` there can be downloaded from cPanel's File Manager. The
sender address is `NEWSLETTER_FROM` in `scripts/build_site.py`. Unsubscribe links are made by
`nl_unsub_link()` in `newsletter/lib.php`. Sending the newsletter itself is not built yet.

## Search engines and Google Analytics

`scripts/seo.py` adds link preview tags and schema.org markup (Dataset on indicator pages) to
every page, and after the build writes `sitemap.xml` and `robots.txt`.

Google Analytics is off until `GA_MEASUREMENT_ID` is set, either in `scripts/build_site.py` or
as a repository variable (Settings > Secrets and variables > Actions > Variables). When it is set,
every page shows a cookie banner and nothing from Google loads before a reader accepts. In the
Google Analytics admin, keep Google signals off and set data retention to 14 months or less, as
the privacy page says. `GOOGLE_SITE_VERIFICATION` works the same way for the Search Console
HTML tag; it is not needed if the domain was verified with a DNS record.

`site_static/google3ae8fc2304a2c6dd.html` is the Search Console ownership file for
https://bulgariainnumbers.eu/. Keep it: Google checks it again from time to time.

## Release watch

`.github/workflows/releases.yml` runs once a day (scheduled early, since GitHub starts scheduled runs late, so the list lands around 09:00 Sofia; a later catch-up run follows).
`scripts/watch_releases.py` checks Eurostat (news and euro indicators), NSI press releases,
BNB statistics, the ECB, the European Commission press corner, the Employment Agency's
monthly bulletins and the energy regulator KEVR's news. It keeps new items that concern
Bulgaria and opens a GitHub issue titled "Releases about Bulgaria, <date>", so GitHub sends
it by email. Each Eurostat and NSI item says whether the site already picks that data up by
itself or is not on the site yet. `data/releases/seen.json` remembers what was reported, so
nothing is listed twice; a source that fails is named in the list and tried again the next
day. Nothing on the site changes from this workflow.
