from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_admin
from app.models import WarpDomain
from app.schemas import WarpDomainsIn, WarpDomainsOut
from app.warp import warp_trace, write_domains_file

router = APIRouter(tags=["warp"], dependencies=[Depends(get_current_admin)])


def _all(db: Session) -> list[str]:
    return [d.suffix for d in db.query(WarpDomain).order_by(WarpDomain.suffix).all()]


@router.get("/warp/domains", response_model=WarpDomainsOut)
def get_domains(db: Session = Depends(get_db)):
    return WarpDomainsOut(suffixes=_all(db))


@router.get("/warp/status")
def warp_status():
    trace = warp_trace()
    healthy = bool(trace) and trace.get("warp") in ("on", "plus")
    return {
        "healthy": healthy,
        # Egress as Cloudflare sees it: lets the admin check which IP/country
        # sites like Gemini will see for WARP-routed domains.
        "ip": trace.get("ip") if trace else None,
        "loc": trace.get("loc") if trace else None,
        "colo": trace.get("colo") if trace else None,
    }


@router.put("/warp/domains", response_model=WarpDomainsOut)
def put_domains(body: WarpDomainsIn, db: Session = Depends(get_db)):
    db.query(WarpDomain).delete()
    seen = set()
    for s in body.suffixes:
        s = s.strip()
        if s and s not in seen:
            seen.add(s)
            db.add(WarpDomain(suffix=s))
    db.commit()
    suffixes = _all(db)
    write_domains_file(suffixes)
    return WarpDomainsOut(suffixes=suffixes)
