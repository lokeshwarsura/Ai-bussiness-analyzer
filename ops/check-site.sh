#!/usr/bin/env bash
# Checks from the outside that a running site is up and closed where it should
# be. It changes nothing, so it can also run against the live address:
#
#     bash ops/check-site.sh https://your-address
#
# When the pages and the API are on two hosts, give the address of the API too:
#
#     bash ops/check-site.sh https://your-pages https://your-api
set -uo pipefail

site="${1:?Give the address of the site}"
api="${2:-$site}"
bad=0

expect() { # name, wanted, found
    if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "BAD  $1: wanted $2, found $3"; bad=1; fi
}
answer() { curl --silent --output /dev/null --max-time 60 --write-out '%{http_code}' "$@"; }
header() { curl --silent --head --max-time 60 "$site/" | tr -d '\r' | grep -i "^$1:" | cut -d' ' -f2-; }
allowed() { # which site may call the API from a browser, when this one asks
    curl --silent --head --max-time 60 --header "Origin: $1" "$api/api/v1/health" \
        | tr -d '\r' | grep -i '^access-control-allow-origin:' | cut -d' ' -f2-
}

expect "the API answers" 200 "$(answer "$api/api/v1/health")"
expect "the worker works" 200 "$(answer "$api/api/v1/status")"
expect "the start page is served" 200 "$(answer "$site/")"
expect "search engines are told to stay out" "Disallow: /" \
    "$(curl --silent --max-time 60 "$site/robots.txt" | tr -d '\r' | grep Disallow)"

for path in .env .git/config assets/.env api/.env; do
    expect "$path is not there" 404 "$(answer "$site/$path")"
    [ "$api" = "$site" ] || expect "$path is not at the API" 404 "$(answer "$api/$path")"
done
expect "another site may not call the API" "" "$(allowed https://another.test)"
if [ "$api" != "$site" ]; then
    expect "the pages may call the API" "$site" "$(allowed "$site")"
    expect "the API's own address leads to the pages" "$site/sign-in" \
        "$(curl --silent --output /dev/null --max-time 60 --write-out '%{redirect_url}' "$api/sign-in")"
fi

expect "figures need a sign-in" 401 \
    "$(answer "$api/api/v1/organisations/00000000-0000-0000-0000-000000000000/metrics/summary")"
expect "a made-up sign-in is refused" 401 \
    "$(answer -H 'Authorization: Bearer eyJhbGciOiJub25lIn0.e30.' "$api/api/v1/me")"

# Only the address for files takes a large body, and it asks for a sign-in.
cd "$(mktemp -d)" || exit 1
head -c 2000000 /dev/zero >large.csv
expect "a large body is refused" 413 "$(answer --data-binary @large.csv "$api/api/v1/organisations")"
expect "a file needs a sign-in" 401 "$(answer --form file=@large.csv \
    "$api/api/v1/organisations/00000000-0000-0000-0000-000000000000/uploads")"
rm -f large.csv

expect "the page cannot be framed" 1 "$(header content-security-policy | grep -c "frame-ancestors 'none'")"
expect "only the site's own scripts run" 1 "$(header content-security-policy | grep -c "default-src 'self'")"
expect "file types are not guessed" nosniff "$(header x-content-type-options)"
expect "the server does not tell its version" 0 "$(header server | grep -c '[0-9]')"
case "$site" in
https://*)
    expect "browsers must use HTTPS" 1 "$(header strict-transport-security | grep -c max-age)"
    expect "plain HTTP is sent on to HTTPS" 1 "$(answer "http://${site#https://}/" | grep -c '^30')"
    ;;
esac
exit "$bad"
