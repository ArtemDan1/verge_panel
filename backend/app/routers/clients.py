import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_admin, get_reloader
from app.reloader import Reloader
from app.models import Client
from app.schemas import (
    ClientCreate, ClientUpdate, ClientOut,
    ClientBulkCreate, ClientBulkUpdate, ClientBulkDelete,
)
from app.services import apply_proxy

router = APIRouter(tags=["clients"], dependencies=[Depends(get_current_admin)])


@router.get("/clients", response_model=list[ClientOut])
def list_clients(db: Session = Depends(get_db)):
    return db.query(Client).order_by(Client.id).all()


@router.post("/clients/bulk", response_model=list[ClientOut], status_code=201)
def bulk_create_clients(
    body: ClientBulkCreate,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    created = []
    for label in body.labels:
        c = Client(
            label=label,
            username=secrets.token_hex(8),
            password=secrets.token_urlsafe(16),
        )
        db.add(c)
        created.append(c)
    db.commit()
    for c in created:
        db.refresh(c)
    apply_proxy(db, reloader)
    return created


@router.patch("/clients/bulk", response_model=list[ClientOut])
def bulk_update_clients(
    body: ClientBulkUpdate,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    fields = body.model_fields_set
    clients = db.query(Client).filter(Client.id.in_(body.ids)).all()
    for c in clients:
        if "enabled" in fields:
            c.enabled = body.enabled
        if "traffic_limit_bytes" in fields:
            c.traffic_limit_bytes = body.traffic_limit_bytes
        if "period_days" in fields:
            c.period_days = body.period_days
    db.commit()
    for c in clients:
        db.refresh(c)
    apply_proxy(db, reloader)
    return clients


@router.post("/clients/bulk-delete", status_code=204)
def bulk_delete_clients(
    body: ClientBulkDelete,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    db.query(Client).filter(Client.id.in_(body.ids)).delete(synchronize_session=False)
    db.commit()
    apply_proxy(db, reloader)


@router.post("/clients", response_model=ClientOut, status_code=201)
def create_client(
    body: ClientCreate,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    c = Client(
        label=body.label,
        username=secrets.token_hex(8),
        password=secrets.token_urlsafe(16),
        traffic_limit_bytes=body.traffic_limit_bytes,
        period_days=body.period_days,
        auto_renew=body.auto_renew,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    apply_proxy(db, reloader)
    return c


@router.patch("/clients/{client_id}", response_model=ClientOut)
def update_client(
    client_id: int,
    body: ClientUpdate,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    c = db.get(Client, client_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    if body.label is not None:
        c.label = body.label
    if body.enabled is not None:
        c.enabled = body.enabled
    if body.traffic_limit_bytes is not None:
        c.traffic_limit_bytes = body.traffic_limit_bytes
    if body.period_days is not None:
        c.period_days = body.period_days
    if body.auto_renew is not None:
        c.auto_renew = body.auto_renew
    db.commit()
    db.refresh(c)
    apply_proxy(db, reloader)
    return c


@router.delete("/clients/{client_id}", status_code=204)
def delete_client(
    client_id: int,
    db: Session = Depends(get_db),
    reloader: Reloader = Depends(get_reloader),
):
    c = db.get(Client, client_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    db.delete(c)
    db.commit()
    apply_proxy(db, reloader)
