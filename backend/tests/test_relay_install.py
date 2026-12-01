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


def test_sysctl_tuning_for_relay():
    from app.relay_install import render_sysctl

    conf = render_sysctl()
    for line in (
        "net.core.default_qdisc = fq",
        "net.ipv4.tcp_congestion_control = bbr",
        # every client connection opens one outbound to the same upstream:443
        "net.ipv4.ip_local_port_range = 10240 65535",
        "net.ipv4.tcp_tw_reuse = 1",
        "net.ipv4.tcp_mtu_probing = 1",
        "net.core.somaxconn = 8192",
        "net.netfilter.nf_conntrack_max = 262144",
        "fs.file-max = 1048576",
    ):
        assert line in conf


def test_install_script_does_base_server_setup():
    from app.relay_install import render_compose, render_install_script

    script = render_install_script("vpn.example.com", "r1", "r1.example.net")
    assert "full-upgrade" in script and "--force-confold" in script
    assert "/etc/sysctl.d/99-verge-relay.conf" in script
    # unknown keys (no conntrack/bbr module) must not abort the install
    assert "sysctl -e -p /etc/sysctl.d/99-verge-relay.conf" in script
    assert "/etc/modules-load.d/verge-relay.conf" in script
    assert "/swapfile" in script and "MemTotal" in script
    assert "timedatectl set-ntp true" in script
    assert "SystemMaxUse=200M" in script
    assert "/var/run/reboot-required" in script
    # fail2ban for sshd is on by default; only key-only SSH needs --harden
    harden_block = script.split('if "$harden"; then', 2)[2]
    assert "fail2ban" not in harden_block
    assert script.index("jail.d/verge-relay.local") < script.index("PasswordAuthentication no")
    # sysctl applied after ufw so nf_conntrack is loaded
    assert script.index("ufw --force enable") < script.index("sysctl -e -p")

    compose = render_compose()
    assert "nofile: 65535" in compose
    assert 'max-size: "10m"' in compose


def test_install_script_never_pipes_into_grep_q():
    # Under `set -o pipefail`, `grep -q` exits on the first match and the
    # writer (e.g. the long `sshd -T` output) dies of SIGPIPE: the pipeline
    # reports failure although the match was found. This aborted --harden
    # on a stock Debian 12.
    import re

    from app.relay_install import render_install_script

    script = render_install_script("vpn.example.com", "r1", "r1.example.net")
    assert "set -euo pipefail" in script
    assert not re.search(r"\|\s*grep\s+-\w*q", script)


def test_harden_check_accepts_long_sshd_output(tmp_path):
    # Run the script's own SSH verification against a fake sshd whose -T
    # output is long enough to trigger SIGPIPE in a `| grep -q` pipeline.
    from app.relay_install import render_install_script

    script = render_install_script("vpn.example.com", "r1", "r1.example.net")
    start = script.index("        sshd_effective=")
    end = script.index("        systemctl reload ssh")
    check = "\n".join(line[8:] for line in script[start:end].splitlines())
    fake = tmp_path / "sshd"
    fake.write_text(
        "#!/usr/bin/env bash\n"
        '[[ "$1" == -t ]] && exit 0\n'
        "echo 'passwordauthentication no'; echo 'kbdinteractiveauthentication no'; seq 1 200000\n"
    )
    fake.chmod(0o755)
    harness = tmp_path / "check.sh"
    harness.write_text(
        "set -euo pipefail\n"
        f'PATH="{tmp_path}:$PATH"\n'
        'ssh_config="$(mktemp)"\n'
        + check
        + "\necho VERIFIED\n"
    )
    result = subprocess.run(["bash", str(harness)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "VERIFIED" in result.stdout
