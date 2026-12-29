#!/usr/bin/env bash
# Check after an upload that the live pages match the build in site/.
#
# The host sometimes shows automated visitors its own "One moment, please..." page for some
# minutes (Dec 29, 2026: also on https://). That page says nothing about the site, so if it does
# not go away after a few tries the check stops with a warning instead of an error.
LIVE=https://bulgariainnumbers.eu
SITE_DIR=${SITE_DIR:-site}
TRIES=${TRIES:-4}
WAIT=${WAIT:-20}
BODY=$(mktemp)
trap 'rm -f "$BODY"' EXIT

fail() { echo "::error::$1"; exit 1; }

fetch() {  # path; leaves the page in $BODY
  local i
  for ((i = 1; i <= TRIES; i++)); do
    : > "$BODY"
    curl -fsSL --max-time 30 -o "$BODY" "$LIVE/$1" || fail "/$1 does not load"
    grep -q '<title>One moment, please' "$BODY" || return 0
    echo "/$1 shows the host's bot check (try $i)"
    [ "$i" = "$TRIES" ] || sleep "$WAIT"
  done
  echo "::warning::The host's bot check is in the way, so the live pages could not all be compared this time"
  exit 0
}

title() { grep -o '<title>[^<]*</title>' "$1" | head -1; }

sleep "${FIRST_WAIT:-5}"
for page in inflation wages unemployment population migration gdp-per-person industrial-production trade-and-investment innovation-and-ai job-vacancies provinces government-debt-and-budget road-safety crime rail-safety farm-productivity house-prices poverty-and-inequality economic-forecasts fuel-prices shopping-basket prices-since-euro; do
  # A page whose first fetch has not succeeded yet is not built; its own step flags that.
  [ -f "$SITE_DIR/$page/index.html" ] || { echo "$page not built, skipped"; continue; }
  fetch "$page/"
  want=$(title "$SITE_DIR/$page/index.html"); got=$(title "$BODY")
  echo "built: $want"; echo "live:  $got"
  [ "$want" = "$got" ] || fail "/$page/ is not the page that was built"
done
# Search engines must find the sitemap and robots.txt.
fetch sitemap.xml
grep -q '<loc>https://bulgariainnumbers.eu/inflation/</loc>' "$BODY" || fail "sitemap.xml has no inflation page"
fetch robots.txt
grep -q '^Sitemap: ' "$BODY" || fail "robots.txt names no sitemap"
# Embedded charts must load and be allowed inside other sites' iframes.
fetch embed/inflation/
grep -q 'class="embed"' "$BODY" || fail "the inflation embed is not live"
if curl -sI "$LIVE/embed/inflation/" | grep -qi '^x-frame-options\|frame-ancestors'; then
  echo "::warning::The server sends a header that blocks embedding in iframes."
fi
curl -fsSI "$LIVE/charts/inflation.png" | grep -qi 'content-type: image/png' || echo "::warning::inflation.png is not live"
# Old addresses must still lead to the wages page.
for old in average-wage minimum-wage; do
  fetch "$old/"
  grep -q 'Wages in Bulgaria' "$BODY" || fail "/$old/ does not lead to the wages page"
done
echo "The live pages match the build."
