import json

from app.generators import caddyfile, subscription, subscription_outbounds


def test_caddyfile_contains_domain_and_routes():
    text = caddyfile("vpn.example.com", [{"username": "u", "password": "p"}])
    assert "\tdebug\n" not in text
    assert "protocols h1 h2" in text
    # ":443," catch-all (no host matcher) is required so naive CONNECT requests
    # — whose Host is the *destination*, not our domain — reach forward_proxy.
    assert ":443, vpn.example.com {" in text
    assert "forward_proxy {" in text
    assert "hide_ip" in text
    # probe_resistance lets non-proxy requests fall through to the web routes
    # instead of getting a 407 (otherwise /admin and the masking site break).
    assert "probe_resistance" in text
    assert "handle @api {" in text
    assert "handle @sub {" in text
    assert "handle @panel {" in text
    assert "reverse_proxy fastapi:8000" in text
    assert "reverse_proxy frontend:80" in text
    assert "/srv/fallback" in text
    assert "file_server" in text


def test_caddyfile_embeds_user_basic_auth():
    users = [
        {"username": "alice", "password": "pw1"},
        {"username": "bob", "password": "pw2"},
    ]
    text = caddyfile("vpn.example.com", users)
    assert "basic_auth alice pw1" in text
    assert "basic_auth bob pw2" in text


def test_caddyfile_output_stable_regardless_of_user_order():
    # The maintenance loop reloads Caddy only when the generated text changes.
    # The DB query has no guaranteed order, so the same set of users arriving in
    # a different order must still produce byte-identical output — otherwise the
    # loop hot-reloads every tick and interrupts active proxy tunnels.
    users = [
        {"username": "alice", "password": "pw1"},
        {"username": "bob", "password": "pw2"},
        {"username": "carol", "password": "pw3"},
    ]
    text = caddyfile("vpn.example.com", users)
    for perm in (
        list(reversed(users)),
        [users[1], users[2], users[0]],
        [users[2], users[0], users[1]],
    ):
        assert caddyfile("vpn.example.com", perm) == text


def test_caddyfile_no_users_omits_forward_proxy():
    # forward_proxy with probe_resistance requires auth; with no users Caddy
    # refuses to start, so the whole proxy block must be omitted.
    text = caddyfile("vpn.example.com", [])
    assert "basic_auth" not in text
    assert "forward_proxy {" not in text
    assert "probe_resistance" not in text
    # the web routes must still be present so the panel/site keeps working
    assert "handle @api {" in text
    assert "/srv/fallback" in text


def test_caddyfile_enables_admin_and_traffic_log():
    text = caddyfile("vpn.example.com", [{"username": "u", "password": "p"}])
    assert "admin :2019" in text
    assert "log traffic {" in text
    assert "output file /var/log/caddy/traffic.log" in text
    assert "format json" in text
    assert "include http.handlers.forward_proxy" in text
    # explicit rotation so the traffic log cannot grow unbounded on disk
    assert "roll_size 10MiB" in text
    assert "roll_keep 5" in text
    assert "roll_keep_for 168h" in text


def test_subscription_full_profile():
    prof = json.loads(subscription("vpn.example.com", "alice", "pw1"))
    assert prof["log"]["level"] == "info"

    inb = prof["inbounds"][0]
    assert inb["type"] == "mixed"
    assert inb["tag"] == "mixed-in"
    assert inb["listen"] == "127.0.0.1"
    assert inb["listen_port"] == 2082

    out = prof["outbounds"][0]
    assert out["type"] == "naive"
    assert out["tag"] == "proxy"
    assert out["server"] == "vpn.example.com"
    assert out["server_port"] == 443
    assert out["username"] == "alice"
    assert out["password"] == "pw1"
    assert out["tls"] == {"enabled": True, "server_name": "vpn.example.com"}

    assert prof["route"]["final"] == "proxy"


def test_subscription_outbounds_only():
    # managed clients (Hiddify/Happ) inject their own inbound+route; an embedded
    # inbound breaks them, so this variant must contain ONLY outbounds.
    frag = json.loads(subscription_outbounds("vpn.example.com", "alice", "pw1"))
    assert set(frag.keys()) == {"outbounds"}
    assert "inbounds" not in frag
    assert "route" not in frag
    out = frag["outbounds"][0]
    assert out["type"] == "naive"
    assert out["server"] == "vpn.example.com"
    assert out["username"] == "alice"
    assert out["password"] == "pw1"


def test_caddyfile_warp_upstream_added_when_enabled():
    text = caddyfile("vpn.example.com", [{"username": "u", "password": "p"}], warp_upstream=True)
    assert "upstream socks5://warp-router:1080" in text
    assert "disable_insecure_upstreams_check" in text


def test_caddyfile_no_warp_upstream_by_default():
    text = caddyfile("vpn.example.com", [{"username": "u", "password": "p"}])
    assert "upstream socks5://warp-router:1080" not in text


def test_relay_routes_and_panel_guards():
    users = [{"username": "u", "password": "p"}]
    relays = [{"domain": "b.net", "ping_secret": "B"}, {"domain": "a.net", "ping_secret": "A"}]
    text = caddyfile("vpn.example.com", users, relays=relays, panel_prefix="p" * 20, instance_id="identity")
    assert ":443, vpn.example.com, a.net, b.net {" in text
    assert text.split("route {", 1)[1].lstrip().startswith("forward_proxy {")
    assert 'server_name} == "vpn.example.com" && {http.request.host} == "vpn.example.com"' in text
    assert 'server_name} == "a.net" && {path} == "/A/ping"' in text
    assert 'respond "identity" 200' in text
    # /sub, /i and the public /s assets: every upstream 404 must look like
    # the masking site's own 404, not FastAPI JSON or nginx's error page.
    assert text.count("handle_response @nf") == 3
    assets_block = text.split("handle @assets {", 1)[1].split("\n\t\t}\n", 1)[0]
    assert "error 404" in assets_block
    assert "/admin" not in text
    assert "strict_sni_host" not in text
    assert "cert_issuer acme" in text


def test_public_backend_routes_only_dispatch_get_with_single_segment():
    text = caddyfile("vpn.example.com", [], panel_prefix="p" * 20)
    matchers = {line.strip().split()[0]: line for line in text.splitlines() if " expression " in line}
    for route, path in (("@sub", "/sub"), ("@install", "/i")):
        assert "method('GET')" in matchers[route]
        assert f"!path('{path}/*/*')" in matchers[route]


def test_subscription_relays_auto_and_direct():
    relays = [{"name": "СПб-1", "domain": "spb.example.net"},
              {"name": "Москва-1", "domain": "msk.example.net"}]
    profile = json.loads(subscription("vpn.example.com", "u", "p", relays))
    out = {entry["tag"]: entry for entry in profile["outbounds"]}
    assert out["proxy"]["outbounds"] == ["Авто", "Через Москва-1", "Через СПб-1", "Напрямую"]
    assert out["Авто"]["outbounds"] == ["Через Москва-1", "Через СПб-1"]
    assert out["Через Москва-1"]["tls"]["server_name"] == "msk.example.net"
    fallback = json.loads(subscription("vpn.example.com", "u", "p", relays, any_relay_ok=False))
    auto = next(entry for entry in fallback["outbounds"] if entry["tag"] == "Авто")
    assert auto["outbounds"][-1] == "Напрямую"
    fragment = json.loads(subscription_outbounds("vpn.example.com", "u", "p", relays))
    assert [entry["type"] for entry in fragment["outbounds"]] == ["naive"] * 3
