#!/usr/bin/env sh
# Supervisor for the WARP egress. Deliberately no `set -e`: every step retries
# forever instead of killing the container, and a running-but-broken tunnel is
# detected by a real request through it (not just "is port 1080 open").
WGCF_DIR=/var/lib/wgcf
CONFIG=/etc/sing-box/config.json
DOMAINS_FILE=/warp/warp-domains.txt
STATUS=/tmp/warp-status
CHECK_INTERVAL=${WARP_CHECK_INTERVAL:-20}   # seconds between tunnel checks
FAILS_RESTART=${WARP_FAILS_RESTART:-3}      # consecutive fails -> restart sing-box
FAILS_REFRESH=${WARP_FAILS_REFRESH:-9}      # consecutive fails -> re-fetch WARP config
SB_PID=""

log() { echo "[warp-router] $(date '+%F %T') $*"; }

backoff() {  # sleep $1 seconds, return the next delay (doubling, max 300)
  sleep "$1"
  n=$(( $1 * 2 )); [ "$n" -gt 300 ] && n=300
  echo "$n"
}

register() {
  cd "$WGCF_DIR" || exit 1
  delay=5
  while [ ! -s wgcf-account.toml ]; do
    log "registering WARP account"
    wgcf register --accept-tos && break
    rm -f wgcf-account.toml
    log "registration failed, retry in ${delay}s"
    delay=$(backoff "$delay")
  done
}

render_config() {  # retries until a valid sing-box config is in place
  delay=5
  until /render-config.sh; do
    if [ -s "$CONFIG" ]; then
      log "config refresh failed, keeping previous config"
      return 0
    fi
    log "config render failed, retry in ${delay}s"
    delay=$(backoff "$delay")
  done
}

start_sb() {
  sing-box run -c "$CONFIG" &
  SB_PID=$!
  log "sing-box started (pid $SB_PID)"
}

stop_sb() {
  [ -n "$SB_PID" ] || return 0
  kill "$SB_PID" 2>/dev/null
  wait "$SB_PID" 2>/dev/null
  SB_PID=""
}

restart_sb() { stop_sb; start_sb; sleep 2; }

# Real end-to-end probe: Cloudflare's trace says warp=on only when the request
# actually left through the WARP tunnel.
tunnel_ok() {
  curl -s --max-time 8 --socks5-hostname 127.0.0.1:1080 \
    https://cloudflare.com/cdn-cgi/trace | grep -Eq '^warp=(on|plus)$'
}

domains_mtime() { stat -c %Y "$DOMAINS_FILE" 2>/dev/null || echo 0; }

trap 'stop_sb; exit 0' TERM INT

register
/render-rules.sh     # first: `sing-box check` in render-config loads the rule-set
render_config
start_sb

last=$(domains_mtime)
fails=0
elapsed=$CHECK_INTERVAL   # check right after start
echo starting > "$STATUS"

while true; do
  sleep 3
  elapsed=$(( elapsed + 3 ))

  if [ -z "$SB_PID" ] || ! kill -0 "$SB_PID" 2>/dev/null; then
    log "sing-box is not running, starting it"
    start_sb
  fi

  cur=$(domains_mtime)
  if [ "$cur" != "$last" ]; then
    last=$cur
    sleep 1   # debounce a burst of edits
    /render-rules.sh
    # Restart instead of relying on rule-set hot reload: a restart is
    # sub-second and guarantees the new list is in effect.
    log "WARP domain list changed ($(grep -c . "$DOMAINS_FILE" 2>/dev/null || echo 0) entries), restarting sing-box"
    restart_sb
    elapsed=$CHECK_INTERVAL
  fi

  [ "$elapsed" -ge "$CHECK_INTERVAL" ] || continue
  elapsed=0

  if tunnel_ok; then
    [ "$fails" -gt 0 ] && log "tunnel recovered after $fails failed checks"
    fails=0
    echo ok > "$STATUS"
    continue
  fi

  fails=$(( fails + 1 ))
  echo down > "$STATUS"
  log "tunnel check failed ($fails in a row)"
  if [ $(( fails % FAILS_REFRESH )) -eq 0 ]; then
    log "re-fetching WARP config (endpoint/keys may have changed)"
    render_config
    restart_sb
  elif [ $(( fails % FAILS_RESTART )) -eq 0 ]; then
    restart_sb
  fi
done
