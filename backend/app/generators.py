import json


def caddyfile(domain: str, users: list[dict], warp_upstream: bool = False) -> str:
    """Caddyfile for a NaiveProxy server based on caddy-forwardproxy.

    Caddy itself is the naive endpoint: forward_proxy handles authenticated
    CONNECT (proxy) traffic, while non-proxy requests fall through to the
    reverse_proxy routes (/api, /sub, /admin) and finally the masking site.
    """
    # Sort users deterministically: the DB query has no ORDER BY, so row order
    # can drift (e.g. after usage-counter updates rewrite the heap). Any drift
    # would change this text and make the maintenance loop hot-reload Caddy on
    # every tick, which tears down in-flight proxy tunnels. Stable output means
    # a reload happens only on a real config change.
    ordered = sorted(users, key=lambda u: (u["username"], u["password"]))
    auth_lines = "".join(
        f"\n\t\t\tbasic_auth {u['username']} {u['password']}" for u in ordered
    )
    # Caddy's forward_proxy requires authentication when probe_resistance is on,
    # so the proxy block is only emitted when there is at least one user.
    # Without users the site still serves the panel and masking fallback.
    upstream_lines = (
        "\n\t\t\tupstream socks5://warp-router:1080"
        "\n\t\t\tdisable_insecure_upstreams_check"
        if warp_upstream
        else ""
    )
    forward_proxy_block = (
        f"""\t\tforward_proxy {{{auth_lines}
\t\t\thide_ip
\t\t\thide_via
\t\t\tprobe_resistance{upstream_lines}
\t\t}}
"""
        if users
        else ""
    )
    return f"""{{
\tdebug
\tadmin :2019
\tservers {{
\t\tprotocols h1 h2
\t}}
\tlog traffic {{
\t\toutput file /var/log/caddy/traffic.log {{
\t\t\troll_size 10MiB
\t\t\troll_keep 5
\t\t\troll_keep_for 168h
\t\t}}
\t\tformat json
\t\tinclude http.handlers.forward_proxy
\t}}
}}

:443, {domain} {{
\troute {{
{forward_proxy_block}\t\thandle /api/* {{
\t\t\treverse_proxy fastapi:8000
\t\t}}
\t\thandle /sub/* {{
\t\t\treverse_proxy fastapi:8000
\t\t}}
\t\thandle_path /admin/* {{
\t\t\treverse_proxy frontend:80
\t\t}}
\t\thandle {{
\t\t\troot * /srv/fallback
\t\t\tfile_server
\t\t}}
\t}}
}}
"""


def _naive_outbound(domain: str, username: str, password: str) -> dict:
    return {
        "type": "naive",
        "tag": "proxy",
        "server": domain,
        "server_port": 443,
        "username": username,
        "password": password,
        "tls": {"enabled": True, "server_name": domain},
    }


def subscription(domain: str, username: str, password: str) -> str:
    """Full standalone sing-box profile (log + mixed inbound + naive outbound +
    route). For "bare" clients (sing-box CLI/app, Karing) that run the config
    verbatim and need an inbound to listen on."""
    cfg = {
        "log": {"level": "info"},
        "inbounds": [{
            "type": "mixed",
            "tag": "mixed-in",
            "listen": "127.0.0.1",
            "listen_port": 2082,
        }],
        "outbounds": [_naive_outbound(domain, username, password)],
        "route": {"final": "proxy"},
    }
    return json.dumps(cfg, indent=2)


def subscription_outbounds(domain: str, username: str, password: str) -> str:
    """Outbounds-only fragment for "managed" clients (Hiddify, Happ) that inject
    their own tun inbound + route/dns. An embedded inbound bound to a specific
    IP breaks them (Happ: "Listen on specific ip"; Hiddify: route conflict)."""
    return json.dumps({"outbounds": [_naive_outbound(domain, username, password)]}, indent=2)
