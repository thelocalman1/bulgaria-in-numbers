#!/usr/bin/env bash
# Check after an upload that https:// works and http:// is sent to it.
#
# Right after an upload the server sometimes answers one http:// request without the redirect
# (Dec 15, 23, 27 and 28, 2026), so every check gets several tries. Only a broken https:// site
# sets broken=true, which makes the workflow take the HTTPS rules out again. A missing redirect
# fails the step, so it is reported, but the rules stay: removing them would only make sure that
# the redirect is off.
SITE=https://bulgariainnumbers.eu
TRIES=${TRIES:-6}
WAIT=${WAIT:-10}

check() {  # url, expected status, expected Location (or empty)
  local i out
  for ((i = 1; i <= TRIES; i++)); do
    out=$(curl -sS --max-time 20 -o /dev/null -w '%{http_code} %{redirect_url}' "$1")
    echo "$1 -> $out (try $i)"
    if [ "${out%% *}" = "$2" ] && { [ -z "$3" ] || [ "${out#* }" = "$3" ]; }; then return 0; fi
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
check http://www.bulgariainnumbers.eu/ 301 "$SITE/" || echo "::warning::www over http did not redirect as expected"
curl -sSI --max-time 20 "$SITE/" | grep -qi '^strict-transport-security' || echo "::warning::No HSTS header"
if ! check http://bulgariainnumbers.eu/inflation/ 301 "$SITE/inflation/"; then
  echo "::error::http:// is not redirected to https://"
  exit 1
fi
