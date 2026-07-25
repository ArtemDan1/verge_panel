#!/usr/bin/env sh
set -e
PROFILE=/var/lib/wgcf/wgcf-profile.conf
DOMAINS_FILE=/warp/warp-domains.txt

if [ ! -f "$PROFILE" ]; then
  cd /var/lib/wgcf
  wgcf register --accept-tos
  wgcf generate
fi

/render-config.sh
/render-rules.sh
sing-box run -c /etc/sing-box/config.json &
SB_PID=$!

last=$(stat -c %Y "$DOMAINS_FILE" 2>/dev/null || echo 0)
while true; do
  sleep 3
  cur=$(stat -c %Y "$DOMAINS_FILE" 2>/dev/null || echo 0)
  if [ "$cur" != "$last" ]; then
    last=$cur
    sleep 1              # debounce a burst of edits
    /render-rules.sh     # sing-box auto-reloads the local rule-set; no restart
  fi
  if ! kill -0 "$SB_PID" 2>/dev/null; then
    exit 1               # let the container restart if sing-box died
  fi
done
