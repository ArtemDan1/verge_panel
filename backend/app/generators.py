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


AUTO_TAG = "Авто"
DIRECT_TAG = "Напрямую"
TEST_URL = "https://www.gstatic.com/generate_204"


def relay_tag(name: str) -> str:
    # A prefix keeps relay tags apart from "Авто", "Напрямую" and "proxy",
    # so relay names need no reserved words.
    return f"Через {name}"


def build_nodes(domain: str, username: str, password: str, relays=()) -> list[dict]:
    """One naive outbound per entry point: the main domain plus each relay."""
    direct = {**_naive_outbound(domain, username, password), "tag": DIRECT_TAG}
    via = [
        {**_naive_outbound(relay["domain"], username, password), "tag": relay_tag(relay["name"])}
        for relay in sorted(relays, key=lambda relay: relay["name"])
    ]
    return [*via, direct]


def build_outbounds(
    domain: str, username: str, password: str, relays=(), any_relay_ok: bool = True
) -> list[dict]:
    """Nodes + an urltest "Авто" + the "proxy" selector (default "Авто").

    Clients show the urltest's current pick, so "Авто" tells which path works.
    While some relay is healthy, "Напрямую" stays out of "Авто": a throttled
    direct route can still pass the tiny generate_204 probe and win on ping.
    """
    if not relays:
        return [_naive_outbound(domain, username, password)]
    nodes = build_nodes(domain, username, password, relays)
    relay_tags = [node["tag"] for node in nodes[:-1]]
    auto = {
        "type": "urltest",
        "tag": AUTO_TAG,
        "outbounds": relay_tags if any_relay_ok else [*relay_tags, DIRECT_TAG],
        "url": TEST_URL,
        "interval": "3m",
        "tolerance": 50,
    }
    selector = {
        "type": "selector",
        "tag": "proxy",
        "outbounds": [AUTO_TAG, *relay_tags, DIRECT_TAG],
        "default": AUTO_TAG,
    }
    return [selector, auto, *nodes]


def subscription(
    domain: str, username: str, password: str, relays=(), any_relay_ok: bool = True
) -> str:
    """Full standalone sing-box profile (log + mixed inbound + outbounds +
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


def subscription_outbounds(domain: str, username: str, password: str, relays=()) -> str:
    """Outbounds-only fragment for "managed" clients (Hiddify, Happ) that inject
    their own tun inbound + route/dns. An embedded inbound bound to a specific
    IP breaks them (Happ: "Listen on specific ip"; Hiddify: route conflict).

    Only plain nodes: Hiddify wraps them in its own selector and auto (urltest)
    group and shows which node auto picked; our own groups would be nested in it.
    """
    if not relays:
        return json.dumps({"outbounds": [_naive_outbound(domain, username, password)]}, indent=2)
    return json.dumps({"outbounds": build_nodes(domain, username, password, relays)}, indent=2)
