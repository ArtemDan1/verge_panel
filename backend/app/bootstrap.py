from sqlalchemy.orm import Session

from app.config import settings
from app.models import Admin
from app.security import hash_password, verify_password
from app.reloader import Reloader
from app.services import apply_proxy, sync_warp_domains


def sync_admin(db: Session) -> None:
    """Make the env credentials the single source of truth for the admin.

    Runs on every boot and after a DB restore, so an imported dump can never
    bring back the old server's admin login/password: any other admin rows are
    dropped and the env admin's password hash is reset if it no longer matches.
    """
    db.query(Admin).filter(Admin.username != settings.admin_username).delete()
    admin = db.query(Admin).filter_by(username=settings.admin_username).first()
    if admin is None:
        db.add(
            Admin(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
            )
        )
    elif not verify_password(settings.admin_password, admin.password_hash):
        admin.password_hash = hash_password(settings.admin_password)
    db.commit()


def run(db: Session, reloader: Reloader) -> None:
    sync_admin(db)
    try:
        sync_warp_domains(db)
    except OSError:
        pass
    # Generate the Caddyfile on startup. On the very first boot the caddy
    # container may not be reachable yet for the reload; that is acceptable
    # (it starts after fastapi is healthy and reads the file then).
    try:
        apply_proxy(db, reloader)
    except Exception:
        pass
