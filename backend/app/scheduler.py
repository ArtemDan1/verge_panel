from sqlalchemy.orm import Session

from app.models import Client
from app.policy import maybe_roll_period
from app.reloader import Reloader
from app.services import apply_proxy


def run_maintenance(db: Session, reloader: Reloader) -> None:
    changed = False
    for c in db.query(Client).all():
        if maybe_roll_period(c):
            changed = True
    if changed:
        db.commit()
    apply_proxy(db, reloader)
