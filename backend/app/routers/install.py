import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Relay
from app.relay_install import render_install_script

router = APIRouter(tags=["relay installation"])


@router.get("/i/{token}")
def install(token: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return Response(status_code=404)
    now = datetime.now(timezone.utc)
    relay = db.execute(
        update(Relay)
        .where(Relay.install_token == token, Relay.install_token_expires_at > now)
        .values(installed_at=now, install_token=None, install_token_expires_at=None)
        .returning(Relay.name, Relay.domain)
    ).one_or_none()
    if relay is None:
        db.rollback()
        return Response(status_code=404)

    script = render_install_script(settings.domain, relay.name, relay.domain)
    db.commit()
    return Response(script, media_type="text/x-shellscript", headers={"Cache-Control": "no-store"})
