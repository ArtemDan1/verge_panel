import os
import tempfile
from threading import Lock
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import instance_id, settings
from app.generators import caddyfile
from app.models import Client, Relay, WarpDomain
from app.policy import effective_active
from app.reloader import Reloader
from app import warp


_proxy_lock = Lock()
_pending_reload: set[str] = set()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _write(path: str, content: str) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as file:
        temporary = file.name
        try:
            file.write(content)
            file.close()
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def apply_proxy(db: Session, reloader: Reloader) -> None:
    """Regenerate the Caddyfile from effectively-active clients and hot-reload
    Caddy via the Admin API. No-op when content is unchanged."""
    with _proxy_lock:
        _apply_proxy(db, reloader)


def _apply_proxy(db: Session, reloader: Reloader) -> None:
    domain = settings.domain
    if not domain:
        return
    now = _now()
    clients = db.query(Client).all()
    users = [
        {"username": c.username, "password": c.password}
        for c in clients
        if effective_active(c, now)
    ]
    relays = db.query(Relay).filter(Relay.dns_ready_at.is_not(None)).all()
    text = caddyfile(
        domain,
        users,
        warp_upstream=warp.router_healthy(),
        relays=[{"domain": r.domain, "ping_secret": r.ping_secret} for r in relays],
        panel_prefix=settings.panel_prefix,
        instance_id=instance_id(),
    )
    path = settings.caddyfile_path
    try:
        with open(path) as f:
            existing = f.read()
    except FileNotFoundError:
        existing = None
    if text != existing:
        _write(path, text)
        _pending_reload.add(path)
    if path in _pending_reload:
        reloader.reload(text)
        _pending_reload.remove(path)


def sync_warp_domains(db: Session) -> None:
    """Write the DB's WARP list to the file the router watches. Needed on boot
    and after a restore: otherwise the router keeps a stale (or no) list until
    someone presses "save" in the panel."""
    warp.write_domains_file([d.suffix for d in db.query(WarpDomain).all()])
