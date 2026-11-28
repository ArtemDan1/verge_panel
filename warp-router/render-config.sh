#!/usr/bin/env sh
set -e
ACCOUNT=/var/lib/wgcf/wgcf-account.toml
OUT=/etc/sing-box/config.json
TMP=$OUT.tmp

access_token=$(sed -n "s/^access_token = //p" "$ACCOUNT" | tr -d "\047")
device_id=$(sed -n "s/^device_id = //p" "$ACCOUNT" | tr -d "\047")
private_key=$(sed -n "s/^private_key = //p" "$ACCOUNT" | tr -d "\047")

json=$(wget -qO- -T 15 --header="Authorization: Bearer $access_token" \
  "https://api.cloudflareclient.com/v0a2158/reg/$device_id")
[ -n "$json" ] || { echo "render-config: empty response from WARP API" >&2; exit 1; }

client_id=$(echo "$json" | jq -r '.config.client_id')
reserved=$(echo "$client_id" | base64 -d | od -An -tu1 | jq -s -R 'split(" ") | map(select(. != "") | tonumber)')

pub=$(echo "$json" | jq -r '.config.peers[0].public_key')
endpoint=$(echo "$json" | jq -r '.config.peers[0].endpoint.host')
ep_host=${endpoint%:*}
ep_port=${endpoint##*:}
v4=$(echo "$json" | jq -r '.config.interface.addresses.v4')
v6=$(echo "$json" | jq -r '.config.interface.addresses.v6')

jq -n \
  --arg priv "$private_key" --arg pub "$pub" --arg host "$ep_host" \
  --argjson port "$ep_port" --arg v4 "$v4/32" --arg v6 "$v6/128" \
  --argjson reserved "$reserved" '
{
  log: { level: "warn" },
  inbounds: [ { type: "socks", tag: "in", listen: "0.0.0.0", listen_port: 1080 } ],
  endpoints: [
    { type: "wireguard", tag: "warp",
      address: [$v4, $v6],
      private_key: $priv,
      peers: [ {
        address: $host, port: $port,
        public_key: $pub,
        allowed_ips: ["0.0.0.0/0", "::/0"],
        reserved: $reserved,
        persistent_keepalive_interval: 25
      } ] }
  ],
  outbounds: [ { type: "direct", tag: "direct" } ],
  route: {
    rule_set: [ {
      type: "local", tag: "warp-rs",
      format: "source", path: "/etc/sing-box/warp-rules.json"
    } ],
    rules: [
      # Clients in TUN mode resolve DNS themselves, so CONNECTs often arrive
      # as bare IPs and a domain_suffix rule has nothing to match. Sniff the
      # real hostname from the TLS SNI / HTTP Host first.
      { action: "sniff" },
      { rule_set: "warp-rs", outbound: "warp" }
    ],
    final: "direct"
  }
}' > "$TMP"

# Only replace the live config with one sing-box accepts.
sing-box check -c "$TMP" && mv "$TMP" "$OUT"
