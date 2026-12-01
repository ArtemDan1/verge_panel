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


def render_compose() -> str:
    return """services:
  haproxy:
    image: haproxy:lts-alpine
    network_mode: host
    # The image's default uid 99 cannot bind ports < 1024 in the host network
    # namespace; haproxy.cfg drops privileges after binding.
    user: root
    restart: always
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
            if [[ "$user" == root ]] || id -nG "$user" | tr ' ' '\\n' | grep -Fxq sudo; then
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
    apt-get install -y curl ca-certificates ufw unattended-upgrades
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

    printf '%s\\n' 'APT::Periodic::Update-Package-Lists "1";' \\
        'APT::Periodic::Unattended-Upgrade "1";' > /etc/apt/apt.conf.d/20auto-upgrades
    systemctl enable --now apt-daily-upgrade.timer

    if "$harden"; then
        apt-get install -y fail2ban python3-systemd
        install -d /etc/fail2ban/jail.d
        printf '%s\\n' '[sshd]' 'enabled = true' 'backend = systemd' > /etc/fail2ban/jail.d/verge-relay.local
        install -d /etc/ssh/sshd_config.d
        ssh_config=/etc/ssh/sshd_config.d/00-verge-relay.conf
        printf '%s\\n' 'PasswordAuthentication no' 'KbdInteractiveAuthentication no' > "$ssh_config"
        if ! sshd -t || ! sshd -T | grep -Fxq 'passwordauthentication no' ||
           ! sshd -T | grep -Fxq 'kbdinteractiveauthentication no'; then
            rm -f "$ssh_config"
            echo "Не удалось применить SSH-настройки" >&2
            exit 1
        fi
        systemctl reload ssh
        systemctl enable fail2ban
        systemctl restart fail2ban
    fi

    ip=$(curl -4fsS --max-time 10 https://api.ipify.org || true)
    printf 'Релей %s установлен. Поставьте A-запись %s → %s\\n' \\
        "$relay_name" "$relay_domain" "${{ip:-публичный IPv4 этого VPS}}"
}}

main "$@" < /dev/null
"""


def issue_install_token(relay: Relay, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    relay.install_token = token
    relay.install_token_expires_at = now + timedelta(hours=24)
    return token
