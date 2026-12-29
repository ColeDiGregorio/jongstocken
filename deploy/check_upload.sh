#!/usr/bin/env bash
# Tests the Kalshi upload token (context/DEPLOY.md, section 8): asks for the Client ID and
# secret, sends an empty list (which saves nothing), and shows which claim of Cloudflare's
# signed token holds the client ID (context/KALSHI_PLAN.md KX-D4).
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

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
code=$(printf 'header = "CF-Access-Client-Id: %s"\nheader = "CF-Access-Client-Secret: %s"\n' "$id" "$secret" |
  curl -sS -m 15 -K - -c "$tmp/jar" -o "$tmp/body" -w '%{http_code}' \
    -H 'Content-Type: application/json' -d '{"picks":[]}' \
    "https://$host/api/v1/kalshi/uploads") || { echo "NOT OK  no answer from $host"; exit 1; }

if [[ "$code" != 200 ]] || ! grep -q '"saved":0' "$tmp/body"; then
  echo "NOT OK  HTTP $code"
  if grep -q '"code":' "$tmp/body"; then
    head -c 300 "$tmp/body"; echo   # the api's own answer
  else
    echo "        Cloudflare refused the token: check the upload application's policy"
  fi
  exit 1
fi
echo "ok      the token works (HTTP 200, nothing saved)"

python3 -I - "$tmp/jar" "$id" <<'PY'
import base64
import json
import sys

rows = [line.rstrip("\n").split("\t") for line in open(sys.argv[1])]
tokens = [r[6] for r in rows if len(r) == 7 and r[5] == "CF_Authorization"]
if not tokens:
    sys.exit("        Cloudflare sent no token back, so the claim (KX-D4) can't be shown")
part = tokens[-1].split(".")[1]
claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
for name in ("common_name", "service_token_id"):
    v = claims.get(name)
    print(f"        {name}:", "missing" if not v else "the Client ID" if v == sys.argv[2] else "another value")
PY
