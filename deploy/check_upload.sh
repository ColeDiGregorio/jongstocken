#!/usr/bin/env bash
# Tests the Kalshi upload token (context/DEPLOY.md, section 8): asks for the Client ID and
# secret and sends an empty list, which saves nothing. "ok" means Cloudflare let the token in
# and the site found Jon's Client ID in Cloudflare's signed token (context/KALSHI_PLAN.md KX-D4).
#
# The secret isn't shown, saved, or passed as an argument, so it stays out of the shell
# history and the process list.
#
# Usage: deploy/check_upload.sh jongstocken.com

set -euo pipefail
host="${1:?usage: deploy/check_upload.sh HOSTNAME}"
read -rp "Client ID: " id
read -rsp "Client Secret (not shown): " secret
echo
for v in "$id" "$secret"; do
  [[ "$v" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "NOT OK  that doesn't look like a Client ID and secret"; exit 1; }
done

body=$(mktemp)
trap 'rm -f "$body"' EXIT
code=$(printf 'header = "CF-Access-Client-Id: %s"\nheader = "CF-Access-Client-Secret: %s"\n' "$id" "$secret" |
  curl -sS -m 15 -K - -o "$body" -w '%{http_code}' \
    -H 'Content-Type: application/json' -d '{"picks":[]}' \
    "https://$host/api/v1/kalshi/uploads") || { echo "NOT OK  no answer from $host"; exit 1; }

if [[ "$code" != 200 ]] || ! grep -q '"saved":0' "$body"; then
  echo "NOT OK  HTTP $code"
  if grep -q '"code":' "$body"; then
    head -c 300 "$body"; echo   # the api's own answer
  else
    echo "        Cloudflare refused it: wrong ID or secret, or the token isn't in the application's policy"
  fi
  exit 1
fi
echo "ok      the token works and is linked to a player (HTTP 200, nothing saved)"
