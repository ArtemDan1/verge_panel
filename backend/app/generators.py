import json


def caddyfile(
    domain: str,
    users: list[dict],
    warp_upstream: bool = False,
    relays: list[dict] = (),
    panel_prefix: str = "admin",
    instance_id: str = "",
) -> str:
    """Keep CONNECT ahead of the SNI and Host checks for web routes."""
    domain = domain.lower()
    relays = sorted(relays, key=lambda relay: relay["domain"])
    domains = [domain, *(relay["domain"] for relay in relays)]
    addresses = ", ".join([":443", *domains])
    sni = "{http.request.tls.server_name}"
    main = f'{sni} == "{domain}" && {{http.request.host}} == "{domain}"'
    ours = f"{sni} in {json.dumps(domains)}"
    panel = f"/{panel_prefix}"
    matchers = [
        f"@sub expression `({ours}) && method('GET') && path('/sub/*') && !path('/sub/*/*')`",
        f"@assets expression `({ours}) && path('/s/assets/*', '/s/branding/*')`",
        f"@install expression `({main}) && method('GET') && path('/i/*') && !path('/i/*/*')`",
        f"@api expression `({main}) && path('{panel}/api/*')`",
        f"@panel_root expression `({main}) && path('{panel}')`",
        f"@panel expression `({main}) && path('{panel}/*')`",
    ]
    extra_routes = []
    for index, relay in enumerate(relays):
        matchers.append(
            f'@ping_{index} expression `{sni} == "{relay["domain"]}" '
            f'&& {{path}} == "/{relay["ping_secret"]}/ping"`'
        )
        extra_routes.append(
            f'handle @ping_{index} {{\n\t\t\trespond "{instance_id}" 200\n\t\t}}'
        )
    if panel_prefix == "admin":
        matchers.append(f"@legacy_api expression `({main}) && path('/api/*')`")
        extra_routes.append(
            "handle @legacy_api {\n\t\t\treverse_proxy fastapi:8000 {\n"
            "\t\t\t\theader_down -Server\n\t\t\t}\n\t\t}"
        )
    guarded_routes = "".join(f"\t\t{line}\n" for line in [*matchers, *extra_routes])
    # Public upstreams: any 404 is rewritten into Caddy's own error 404 so it is
    # byte-identical to the masking site's 404 (no FastAPI JSON, no nginx page).
    masked = """ {
				header_down -Server
				@nf status 404
				handle_response @nf {
					error 404
				}
			}"""
    public_backend = "reverse_proxy fastapi:8000" + masked
    public_frontend = "reverse_proxy frontend:80" + masked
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
\tadmin :2019
\tcert_issuer acme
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

{addresses} {{
\troute {{
{forward_proxy_block}{guarded_routes}\t\thandle @sub {{
\t\t\t{public_backend}
\t\t}}
\t\thandle @assets {{
\t\t\t{public_frontend}
\t\t}}
\t\thandle @install {{
\t\t\t{public_backend}
\t\t}}
\t\thandle @api {{
\t\t\turi strip_prefix {panel}
\t\t\treverse_proxy fastapi:8000 {{
\t\t\t\theader_down -Server
\t\t\t}}
\t\t}}
\t\tredir @panel_root {panel}/
\t\thandle @panel {{
\t\t\turi strip_prefix {panel}
\t\t\treverse_proxy frontend:80 {{
\t\t\t\theader_down -Server
\t\t\t}}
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


def build_outbounds(domain, username, password, relays: list[dict], any_relay_ok: bool) -> list[dict]:
    direct = _naive_outbound(domain, username, password)
    if not relays:
        return [direct]

    direct["tag"] = "Напрямую"
    relay_outbounds = [
        {**_naive_outbound(relay["domain"], username, password), "tag": relay["name"]}
        for relay in sorted(relays, key=lambda relay: relay["name"])
    ]
    tags = [outbound["tag"] for outbound in relay_outbounds]
    auto = {
        "type": "urltest",
        "tag": "Авто",
        "outbounds": tags if any_relay_ok else [*tags, direct["tag"]],
        "url": "https://www.gstatic.com/generate_204",
        "interval": "3m",
        "tolerance": 50,
    }
    selector = {
        "type": "selector",
        "tag": "proxy",
        "outbounds": [auto["tag"], *tags, direct["tag"]],
        "default": auto["tag"],
    }
    return [direct, *relay_outbounds, auto, selector]


def subscription(
    domain: str, username: str, password: str, relays=(), any_relay_ok: bool = True
) -> str:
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
        "outbounds": build_outbounds(domain, username, password, relays, any_relay_ok),
        "route": {"final": "proxy"},
    }
    return json.dumps(cfg, indent=2)


def subscription_outbounds(
    domain: str, username: str, password: str, relays=(), any_relay_ok: bool = True
) -> str:
    """Outbounds-only fragment for "managed" clients (Hiddify, Happ) that inject
    their own tun inbound + route/dns. An embedded inbound bound to a specific
    IP breaks them (Happ: "Listen on specific ip"; Hiddify: route conflict)."""
    return json.dumps({"outbounds": build_outbounds(domain, username, password, relays, any_relay_ok)}, indent=2)
