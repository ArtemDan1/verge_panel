import os
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.generators import caddyfile
from app.models import Client, WarpDomain
from app.policy import effective_active
from app.reloader import Reloader
from app import warp


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def apply_proxy(db: Session, reloader: Reloader) -> None:
    """Regenerate the Caddyfile from effectively-active clients and hot-reload
    Caddy via the Admin API. No-op when content is unchanged."""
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
    text = caddyfile(domain, users, warp_upstream=warp.router_healthy())
    try:
        with open(settings.caddyfile_path) as f:
            existing = f.read()
    except FileNotFoundError:
        existing = None
    if text == existing:
        return
    _write(settings.caddyfile_path, text)
    reloader.reload(text)


def sync_warp_domains(db: Session) -> None:
    """Write the DB's WARP list to the file the router watches. Needed on boot
    and after a restore: otherwise the router keeps a stale (or no) list until
    someone presses "save" in the panel."""
    warp.write_domains_file([d.suffix for d in db.query(WarpDomain).all()])
