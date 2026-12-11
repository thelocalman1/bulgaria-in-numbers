# Bulgaria in Numbers

Source code for [bulgariainnumbers.eu](https://bulgariainnumbers.eu), a site that explains
Bulgaria through official statistics in plain English.

Every figure on the site is fetched by code from the official source named next to it.
No number is typed in by hand.

## How it works

A GitHub Actions workflow (`.github/workflows/daily.yml`) runs once a day:

1. `scripts/fetch_inflation.py` downloads HICP annual inflation for Bulgaria, the euro area
   and the EU from the Eurostat API (dataset `prc_hicp_minr`), validates it and stores the
   history in `data/inflation/`. If the fetch fails or a value looks wrong (a jump of more
   than 3 points in a month, a revision of more than 1 point to a final figure, a missing
   country or stale data), the script stops, nothing is published and an issue is opened.
2. `scripts/build_site.py` builds static HTML pages with an SVG chart into `site/`.
3. `scripts/deploy_ftps.py` uploads changed files to the host over FTPS (main branch only).

Only the Python standard library is used.

## Deploy secrets

Add these under Settings > Secrets and variables > Actions:

- `FTP_HOST` (for example ftp.bulgariainnumbers.eu)
- `FTP_USER`
- `FTP_PASSWORD`
- `FTP_DIR` (optional, defaults to `public_html`)

## Run locally

    python scripts/fetch_inflation.py
    python scripts/build_site.py
    python -m http.server -d site

## License

Text and charts are published under CC BY 4.0. Data is © European Union, Eurostat.
