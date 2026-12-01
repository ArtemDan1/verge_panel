import re
import secrets
import shlex
from datetime import datetime, timedelta

from app.models import Relay


def render_haproxy_cfg(upstream_domain: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", upstream_domain):
        raise ValueError("Invalid upstream hostname")

    # Started as root (see render_compose) to bind 80/443 on the host network;
    # haproxy drops to this unprivileged user right after binding.
    config = """global
    maxconn 20000
    user haproxy
    group haproxy
    log stderr format raw local0 warning

defaults
    mode tcp
    log global
    timeout connect 5s
    timeout client 1h
    timeout server 1h
    timeout tunnel 24h
    timeout client-fin 30s

resolvers upstream_dns
    parse-resolv-conf
    nameserver cloudflare 1.1.1.1:53
    nameserver google 8.8.8.8:53
    hold valid 30s
"""
    for port in (443, 80):
        config += f"""
frontend incoming_{port}
    bind :{port}
    bind [::]:{port} v6only
    stick-table type ipv6 size 100k expire 10s store conn_rate(10s)
    tcp-request connection track-sc0 src
    tcp-request connection reject if {{ sc_conn_rate(0) gt 200 }}
    default_backend upstream_{port}

backend upstream_{port}
    server origin {upstream_domain}:{port} resolvers upstream_dns init-addr last,libc,none
"""
    return config


def render_sysctl() -> str:
    """Kernel tuning for a TCP relay: every client connection opens one more
    outbound connection to the same upstream:443, so local ports, conntrack
    and TIME_WAIT are what run out first on a small VPS."""
    return """# verge-relay
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
net.ipv4.ip_local_port_range = 10240 65535
net.ipv4.tcp_tw_reuse = 1
net.ipv4.tcp_fin_timeout = 15
net.ipv4.tcp_keepalive_time = 300
net.ipv4.tcp_keepalive_intvl = 30
net.ipv4.tcp_keepalive_probes = 5
net.ipv4.tcp_mtu_probing = 1
net.ipv4.tcp_fastopen = 3
net.ipv4.tcp_slow_start_after_idle = 0
net.ipv4.tcp_max_syn_backlog = 8192
net.core.somaxconn = 8192
net.core.netdev_max_backlog = 16384
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
net.netfilter.nf_conntrack_max = 262144
net.netfilter.nf_conntrack_tcp_timeout_established = 7200
fs.file-max = 1048576
vm.swappiness = 10
"""


def render_compose() -> str:
    return """services:
  haproxy:
    image: haproxy:lts-alpine
    network_mode: host
    # The image's default uid 99 cannot bind ports < 1024 in the host network
    # namespace; haproxy.cfg drops privileges after binding.
    user: root
    restart: always
    ulimits:
      nofile: 65535
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
    volumes:
      - ./haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro
    healthcheck:
      test: ["CMD", "nc", "-z", "127.0.0.1", "443"]
      interval: 3s
      timeout: 2s
      retries: 10
"""


def render_install_script(
    upstream_domain: str, relay_name: str, relay_domain: str | None = None
) -> str:
    return f"""#!/usr/bin/env bash
set -euo pipefail

# Everything runs from main(), called on the last line: bash parses the whole
# script before executing anything, so a truncated download never runs, and
# commands reading stdin cannot swallow the rest of a piped script.
main() {{
    relay_name={shlex.quote(relay_name)}
    relay_domain={shlex.quote(relay_domain or relay_name)}
    harden=false
    case "${{1:-}}" in
        --harden) harden=true ;;
        '') ;;
        *) echo "Использование: bash install.sh [--harden]" >&2; exit 1 ;;
    esac
    [[ $# -le 1 && $EUID -eq 0 ]] || {{ echo "Запустите скрипт от root" >&2; exit 1; }}
    . /etc/os-release
    case "$ID" in
        debian|ubuntu) ;;
        *) echo "Требуется Debian или Ubuntu" >&2; exit 1 ;;
    esac

    if "$harden"; then
        has_key=false
        while IFS=: read -r user _ _ _ _ home _; do
            # No pipes into grep -q: under pipefail its early exit SIGPIPEs the writer.
            if [[ "$user" == root || " $(id -nG "$user") " == *" sudo "* ]]; then
                if ssh-keygen -l -f "$home/.ssh/authorized_keys" >/dev/null 2>&1; then
                    has_key=true
                    break
                fi
            fi
        done < <(getent passwd)
        "$has_key" || {{ echo "Сначала добавьте SSH-ключ root или sudo-пользователя" >&2; exit 1; }}
    fi

    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold full-upgrade
    apt-get install -y curl ca-certificates ufw unattended-upgrades fail2ban python3-systemd
    if ! command -v chronyd >/dev/null; then
        apt-get install -y systemd-timesyncd || true
    fi
    timedatectl set-ntp true || true

    # Swap on small VPSes: without it apt/docker pulls get OOM-killed.
    mem_kb=$(awk '/^MemTotal:/ {{print $2}}' /proc/meminfo)
    if (( mem_kb < 2000000 )) && [[ -z "$(swapon --show --noheadings)" ]] && [[ ! -e /swapfile ]]; then
        if {{ fallocate -l 1G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=1024; }} &&
           chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile; then
            grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
        else
            rm -f /swapfile
            echo "Swap не создан (виртуализация не позволяет) — продолжаю" >&2
        fi
    fi

    install -d /etc/systemd/journald.conf.d
    printf '%s\\n' '[Journal]' 'SystemMaxUse=200M' > /etc/systemd/journald.conf.d/verge-relay.conf
    systemctl restart systemd-journald || true
    if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
        docker_installer=$(mktemp)
        trap 'rm -f "$docker_installer"' EXIT
        curl -fsSL https://get.docker.com -o "$docker_installer"
        sh "$docker_installer"
    fi

    install -d -m 755 /opt/verge-relay
    cd /opt/verge-relay
    cat > haproxy.cfg <<'HAPROXY'
{render_haproxy_cfg(upstream_domain).rstrip()}
HAPROXY
    cat > docker-compose.yml <<'COMPOSE'
{render_compose().rstrip()}
COMPOSE
    # Kernels without IPv6 cannot bind [::]; keep IPv4 only there.
    if [[ ! -e /proc/net/if_inet6 ]]; then
        sed -i '/bind \\[::\\]/d' haproxy.cfg
    fi
    docker compose pull
    docker compose up -d --force-recreate --wait --wait-timeout 60

    ssh_ports=$(sshd -T | awk '/^port /{{print $2}}')
    [[ -n "$ssh_ports" ]] || {{ echo "Не удалось определить порт SSH" >&2; exit 1; }}
    for port in 22 $ssh_ports 80 443; do
        ufw allow "$port/tcp"
    done
    ufw --force enable

    # Kernel tuning (BBR, ports, conntrack). Modules are loaded now and on boot;
    # -e skips keys a kernel lacks (e.g. no BBR in an OpenVZ container).
    printf '%s\\n' tcp_bbr nf_conntrack > /etc/modules-load.d/verge-relay.conf
    modprobe tcp_bbr 2>/dev/null || true
    modprobe nf_conntrack 2>/dev/null || true
    cat > /etc/sysctl.d/99-verge-relay.conf <<'SYSCTL'
{render_sysctl().rstrip()}
SYSCTL
    sysctl -e -p /etc/sysctl.d/99-verge-relay.conf >/dev/null || true

    # fail2ban for sshd: bans password brute force, never locks out key logins.
    install -d /etc/fail2ban/jail.d
    printf '%s\\n' '[sshd]' 'enabled = true' 'backend = systemd' > /etc/fail2ban/jail.d/verge-relay.local
    systemctl enable fail2ban
    systemctl restart fail2ban

    printf '%s\\n' 'APT::Periodic::Update-Package-Lists "1";' \\
        'APT::Periodic::Unattended-Upgrade "1";' > /etc/apt/apt.conf.d/20auto-upgrades
    systemctl enable --now apt-daily-upgrade.timer

    if "$harden"; then
        install -d /etc/ssh/sshd_config.d
        ssh_config=/etc/ssh/sshd_config.d/00-verge-relay.conf
        printf '%s\\n' 'PasswordAuthentication no' 'KbdInteractiveAuthentication no' > "$ssh_config"
        # Capture first: piping sshd -T into grep -q fails under pipefail (SIGPIPE).
        sshd_effective=$(sshd -t && sshd -T) || sshd_effective=""
        if ! grep -Fxq 'passwordauthentication no' <<<"$sshd_effective" ||
           ! grep -Fxq 'kbdinteractiveauthentication no' <<<"$sshd_effective"; then
            rm -f "$ssh_config"
            echo "Не удалось применить SSH-настройки" >&2
            exit 1
        fi
        systemctl reload ssh
    fi

    ip=$(curl -4fsS --max-time 10 https://api.ipify.org || true)
    printf 'Релей %s установлен. Поставьте A-запись %s → %s\\n' \\
        "$relay_name" "$relay_domain" "${{ip:-публичный IPv4 этого VPS}}"
    if [[ -e /var/run/reboot-required ]]; then
        echo "Обновилось ядро: перезагрузите сервер (reboot), релей поднимется сам."
    fi
}}

main "$@" < /dev/null
"""


def issue_install_token(relay: Relay, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    relay.install_token = token
    relay.install_token_expires_at = now + timedelta(hours=24)
    return token
