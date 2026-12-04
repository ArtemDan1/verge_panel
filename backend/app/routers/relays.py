from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.caa import caa_record, current_account_uri
from app.config import settings
from app.db import get_db
from app.deps import get_current_admin, get_reloader
from app.models import Relay
from app.relay_install import issue_install_token, render_install_script
from app.reloader import Reloader
from app.schemas import PanelMeta, RelayCreate, RelayCreated, RelayInstallCommand, RelayOut, RelayUpdate
from app.services import apply_proxy

router = APIRouter(tags=["relays"], dependencies=[Depends(get_current_admin)])


def _get_relay(db: Session, relay_id: int) -> Relay:
    relay = db.get(Relay, relay_id)
    if relay is None:
        raise HTTPException(404, "Relay not found")
    return relay


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Relay name or domain already exists") from exc


def _new_install(relay: Relay) -> RelayInstallCommand:
    script = render_install_script(settings.domain, relay.name, relay.domain)
    token = issue_install_token(relay, datetime.now(timezone.utc))
    return RelayInstallCommand(
        install_command=f"curl -fsSL https://{settings.domain}/i/{token} | bash",
        install_script=script,
    )


@router.get("/relays", response_model=list[RelayOut])
def list_relays(db: Session = Depends(get_db)):
    return db.query(Relay).order_by(Relay.name).all()


@router.post("/relays", response_model=RelayCreated, status_code=201)
def create_relay(payload: RelayCreate, db: Session = Depends(get_db)):
    relay = Relay(**payload.model_dump())
    install = _new_install(relay)
    db.add(relay)
    _commit(db)
    return RelayCreated(**RelayOut.model_validate(relay).model_dump(), **install.model_dump())


@router.get("/relays/caa", response_model=dict[str, str | None])
def relay_caa():
    uri = current_account_uri()
    return {"account_uri": uri, "record": caa_record(uri) if uri else None}


@router.patch("/relays/{relay_id}", response_model=RelayOut)
def update_relay(relay_id: int, payload: RelayUpdate, db: Session = Depends(get_db)):
    relay = _get_relay(db, relay_id)
    for name, value in payload.model_dump(exclude_none=True).items():
        setattr(relay, name, value)
    _commit(db)
    return relay


@router.delete("/relays/{relay_id}", status_code=204)
def delete_relay(
    relay_id: int,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    db.delete(_get_relay(db, relay_id))
    db.commit()
    apply_proxy(db, reloader)
    return Response(status_code=204)


@router.post("/relays/{relay_id}/install-token", response_model=RelayInstallCommand)
def new_install_token(relay_id: int, db: Session = Depends(get_db)):
    install = _new_install(_get_relay(db, relay_id))
    _commit(db)
    return install


@router.get("/panel/meta", response_model=PanelMeta)
def panel_meta():
    return PanelMeta(panel_path_set=bool(settings.panel_path))
