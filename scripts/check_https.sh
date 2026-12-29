#!/usr/bin/env bash
# Check after an upload that https:// works and http:// is sent to it.
#
# Right after an upload the server sometimes answers one http:// request without the redirect
# (Dec 15, 23, 27 and 28, 2026), so every check gets several tries. Only a broken https:// site
# sets broken=true, which makes the workflow take the HTTPS rules out again. A missing redirect
# fails the step, so it is reported, but the rules stay: removing them would only make sure that
# the redirect is off.
#
# On Dec 29, 2026 the 200 turned out to be the host's bot check, a "One moment, please..." page
# that it shows to automated visitors for some minutes. That page says nothing about our rules, so
# it only gives a warning, and the steps after this one (live-page check, ready-made X posts) run.
SITE=https://bulgariainnumbers.eu
TRIES=${TRIES:-6}
WAIT=${WAIT:-10}

BODY=$(mktemp)
trap 'rm -f "$BODY"' EXIT

check() {  # url, expected status, expected Location (or empty); returns 2 on the host's bot check
  local i out
  for ((i = 1; i <= TRIES; i++)); do
    : > "$BODY"
    out=$(curl -sS --max-time 20 -o "$BODY" -w '%{http_code} %{redirect_url}' "$1")
    echo "$1 -> $out (try $i)"
    if [ "${out%% *}" = "$2" ] && { [ -z "$3" ] || [ "${out#* }" = "$3" ]; }; then return 0; fi
    if [ "${out%% *}" = 200 ] && grep -q '<title>One moment, please' "$BODY"; then
      echo "::warning::$1 shows the host's bot check, so its redirect could not be checked this time"
      return 2
    fi
    [ "$i" = "$TRIES" ] || sleep "$WAIT"
  done
  return 1
}

sleep "${FIRST_WAIT:-3}"
if ! check "$SITE/inflation/" 200 "" || ! check "$SITE/google3ae8fc2304a2c6dd.html" 200 ""; then
  echo "::error::https:// does not work after the upload"
  echo "broken=true" >> "${GITHUB_OUTPUT:-/dev/null}"
  exit 1
fi
check http://www.bulgariainnumbers.eu/ 301 "$SITE/"
[ $? != 1 ] || echo "::warning::www over http did not redirect as expected"
curl -sSI --max-time 20 "$SITE/" | grep -qi '^strict-transport-security' || echo "::warning::No HSTS header"
check http://bulgariainnumbers.eu/inflation/ 301 "$SITE/inflation/"
if [ $? = 1 ]; then
  echo "::error::http:// is not redirected to https://"
  exit 1
fi
