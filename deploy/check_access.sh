#!/usr/bin/env bash
# From any machine that is NOT signed in to Access: checks that the site turns strangers
# away. Every path must answer with a redirect to the Access login (or 401/403), never
# with the api's own JSON: that would mean the request got past Cloudflare.
#
# The Kalshi upload path is its own Access application (context/KALSHI_PLAN.md KX-D4), so it's
# checked with a POST and no token. The empty list saves nothing even if it did get through.
#
# Usage: deploy/check_access.sh jongstocken.com

set -uo pipefail
host="${1:?usage: deploy/check_access.sh HOSTNAME}"
fail=0
body=$(mktemp)
trap 'rm -f "$body"' EXIT

# check LABEL PATH [curl options...]
check() {
  local label="$1" path="$2" code location
  shift 2
  : > "$body"
  read -r code location < <(curl -s -m 15 -o "$body" -w '%{http_code} %{redirect_url}\n' "$@" "https://$host$path")
  if [[ "$code" == 000 ]]; then
    echo "ERROR   $label -> no answer from $host"
    fail=1
  elif grep -qE '^[[:space:]]*\{"code":' "$body"; then
    echo "EXPOSED $label -> $code from the api itself, past Cloudflare"
    fail=1
  elif [[ "$code" =~ ^30[1278]$ && "$location" == *cloudflareaccess.com* ]] || [[ "$code" == 401 || "$code" == 403 ]]; then
    echo "ok      $label -> $code ${location%%\?*}"
  else
    echo "EXPOSED $label -> $code $location"
    fail=1
  fi
}

for path in /health /docs /openapi.json /api/v1/participants /api/v1/weeks/current; do
  check "$path" "$path"
done
check "POST /api/v1/kalshi/uploads" /api/v1/kalshi/uploads \
  -X POST -H 'Content-Type: application/json' -d '{"picks":[]}'
exit $fail
