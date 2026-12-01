import subprocess
from datetime import datetime, timedelta, timezone

from app.models import Relay


def test_install_script(tmp_path):
    from app.relay_install import render_haproxy_cfg, render_install_script

    cfg = render_haproxy_cfg("vpn.example.com")
    for value in ("vpn.example.com:443", "vpn.example.com:80", "init-addr last,libc,none",
                  "parse-resolv-conf", "hold valid 30s", "timeout tunnel 24h",
                  "timeout client-fin 30s", "maxconn 20000", "conn_rate(10s)", "gt 200"):
        assert value in cfg
    script = render_install_script("vpn.example.com", "relay '\u0410'")
    path = tmp_path / "install.sh"
    path.write_text(script)
    subprocess.run(["bash", "-n", path], check=True)
    assert script.index('ufw allow "$port/tcp"') < script.index("ufw --force enable")
    assert "JWT_SECRET" not in script
    assert "ping_secret" not in script


def test_haproxy_binds_privileged_ports_as_root_then_drops():
    # The image runs as uid 99; with network_mode: host it cannot bind 80/443
    # (host ip_unprivileged_port_start=1024). Start as root, drop in haproxy.
    from app.relay_install import render_compose, render_haproxy_cfg

    assert "user: root" in render_compose()
    cfg = render_haproxy_cfg("vpn.example.com")
    assert "    user haproxy\n" in cfg and "    group haproxy\n" in cfg


def test_install_script_drops_ipv6_binds_without_ipv6():
    from app.relay_install import render_install_script

    script = render_install_script("vpn.example.com", "r1", "r1.example.net")
    guard = script.index("/proc/net/if_inet6")
    assert script.index("cat > haproxy.cfg") < guard < script.index("docker compose up")
    assert r"sed -i '/bind \[::\]/d' haproxy.cfg" in script


def test_install_script_runs_only_after_full_download():
    # Piped into bash, a command that reads stdin would swallow the rest of the
    # script; a truncated download must not run half a script either.
    from app.relay_install import render_install_script

    script = render_install_script("vpn.example.com", "r1", "r1.example.net").rstrip()
    assert script.splitlines()[-1] == 'main "$@" < /dev/null'
    assert "main() {" in script


def test_install_token_one_time(client, db_session):
    from app.relay_install import issue_install_token

    relay = Relay(name="Relay", domain="relay.example.net", ping_secret="secret-only-for-ping")
    token = issue_install_token(relay, datetime.now(timezone.utc))
    db_session.add(relay)
    db_session.commit()
    response = client.get(f"/i/{token}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/x-shellscript")
    assert relay.ping_secret not in response.text
    db_session.refresh(relay)
    assert relay.installed_at is not None
    assert relay.install_token is None
    assert client.get(f"/i/{token}").content == b""
    assert client.get(f"/i/{token}").status_code == 404


def test_expired_and_unknown_token(client, db_session):
    from app.relay_install import issue_install_token

    relay = Relay(name="Relay", domain="relay.example.net")
    expired = issue_install_token(relay, datetime.now(timezone.utc) - timedelta(days=2))
    db_session.add(relay)
    db_session.commit()
    for token in (expired, "unknown"):
        response = client.get(f"/i/{token}")
        assert response.status_code == 404
        assert response.content == b""
