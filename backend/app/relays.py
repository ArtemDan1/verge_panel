import http.client
import socket
import time
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import instance_id, settings
from app.models import Relay
from app.reloader import Reloader
from app.runtime import restore_lock
from app.services import apply_proxy


def resolve_ips(host: str) -> list[str]:
    try:
        addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({address[4][0] for address in addresses})


def ping_relay(domain: str, secret: str, timeout: float = 5.0) -> tuple[str | None, int | None, str | None]:
    start = time.monotonic()
    connection = http.client.HTTPSConnection(domain, timeout=timeout)
    try:
        connection.request("GET", f"/{secret}/ping")
        response = connection.getresponse()
        if response.status != 200:
            return "", None, None
        body = response.read(33).decode("ascii", errors="replace")
        return body, round((time.monotonic() - start) * 1000), None
    except (OSError, http.client.HTTPException) as exc:
        return None, None, type(exc).__name__
    finally:
        connection.close()


def check_relay(
    relay: Relay, main_ips: list[str], now: datetime, *, resolve=resolve_ips, ping=ping_relay
) -> bool:
    ips = resolve(relay.domain)
    relay.resolved_ips = ",".join(ips)
    relay.last_check_at = now
    relay.latency_ms = None
    relay.last_error = None

    if not ips:
        relay.status = "pending"
        if relay.installed_at is not None or relay.dns_ready_at is not None:
            relay.status = "dns_mismatch"
            relay.last_error = "Домен не разрешается"
    elif set(ips).intersection(main_ips):
        relay.status = "dns_mismatch"
        relay.last_error = "Домен указывает на основной сервер"
    elif relay.dns_ready_at is None:
        relay.dns_ready_at = now
        relay.status = "pending"
        return True
    else:
        body, latency, error = ping(relay.domain, relay.ping_secret)
        if error is not None:
            relay.status, relay.last_error = "unreachable", error
        elif body == instance_id():
            relay.status, relay.latency_ms = "ok", latency
        else:
            relay.status, relay.last_error = "dns_mismatch", "Ответил чужой сервер"
    return False


def check_all(db: Session, reloader: Reloader, now: datetime) -> None:
    if restore_lock.is_set() or not settings.domain:
        return
    main_ips = resolve_ips(settings.domain)
    changed = False
    for relay in db.query(Relay).all():
        if restore_lock.is_set():
            db.rollback()
            return
        if check_relay(relay, main_ips, now, resolve=resolve_ips, ping=ping_relay):
            changed = True
    if restore_lock.is_set():
        db.rollback()
        return
    db.commit()
    if changed:
        apply_proxy(db, reloader)
