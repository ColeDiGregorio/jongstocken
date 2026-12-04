#!/usr/bin/env bash
# From any machine that is NOT signed in to Access: checks that the site turns strangers
# away. Every path must answer with a redirect to the Access login (or 401/403), never
# with the api's own JSON.
#
# Usage: deploy/check_access.sh jongstocken.com

set -uo pipefail
host="${1:?usage: deploy/check_access.sh HOSTNAME}"
fail=0
for path in /health /docs /openapi.json /api/v1/participants /api/v1/weeks/current; do
  read -r code location < <(curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://$host$path")
  if [[ "$code" =~ ^30[1278]$ && "$location" == *cloudflareaccess.com* ]] || [[ "$code" == 401 || "$code" == 403 ]]; then
    echo "ok      $path -> $code ${location%%\?*}"
  else
    echo "EXPOSED $path -> $code $location"
    fail=1
  fi
done
exit $fail
