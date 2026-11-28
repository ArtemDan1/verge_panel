#!/usr/bin/env sh
set -e
DOMAINS_FILE=/warp/warp-domains.txt
OUT=/etc/sing-box/warp-rules.json
CANARY=cloudflare.com

if [ -s "$DOMAINS_FILE" ]; then
  suffixes=$(jq -R . < "$DOMAINS_FILE" | jq -s .)
else
  suffixes='[]'
fi

# Always include the health canary so router_healthy() traverses the tunnel.
jq -n --argjson sfx "$suffixes" --arg canary "$CANARY" '
{
  version: 2,
  rules: [ { domain_suffix: ($sfx + [$canary] | unique) } ]
}' > "$OUT.tmp" && mv "$OUT.tmp" "$OUT"
