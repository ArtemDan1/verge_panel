import base64
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.config import settings
from app.models import Client, Relay
from app.policy import expires_at, remaining_bytes
from app.generators import subscription as gen_subscription
from app.generators import subscription_outbounds as gen_outbounds
from app.subpage import is_browser, detect_platform, render_sub_page

router = APIRouter(tags=["subscription"])
SINGLE_OUTBOUND_UAS: tuple[str, ...] = ()

def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    return cleaned or "profile"


def _negotiate(
    ua: str, domain: str, username: str, password: str, relays: list[Relay]
) -> tuple[str, str]:
    """Pick the subscription body + media type for the requesting client.

    - Hiddify injects its own tun inbound + route, so an embedded inbound
      breaks it — it gets an outbounds-only fragment.
    - Everything else (sing-box CLI/app, Karing, curl) gets the full profile.
    """
    healthy = next((relay for relay in relays if relay.status == "ok"), None)
    if any(agent in ua for agent in SINGLE_OUTBOUND_UAS):
        domain = healthy.domain if healthy else domain
        relays = []
    render = gen_outbounds if "hiddify" in ua else gen_subscription
    endpoints = [{"name": relay.name, "domain": relay.domain} for relay in relays]
    return render(domain, username, password, endpoints, healthy is not None), "application/json"


@router.get("/sub/{sub_uuid}")
def get_subscription(sub_uuid: str, request: Request, db: Session = Depends(get_db)):
    ua = request.headers.get("user-agent", "")
    c = db.query(Client).filter_by(sub_uuid=sub_uuid, enabled=True).first()

    if c is None:
        return Response(status_code=404)

    # Only relays Caddy already serves (DNS seen → in the Caddyfile → cert):
    # a just-added relay would otherwise reach clients as a dead route.
    relays = sorted(
        db.query(Relay).filter(Relay.enabled.is_(True), Relay.dns_ready_at.is_not(None)).all(),
        key=lambda relay: relay.name,
    )
    domain = settings.domain
    if is_browser(ua):
        healthy = next((relay for relay in relays if relay.status == "ok"), None)
        alt_sub_url = f"https://{healthy.domain}/sub/{c.sub_uuid}" if healthy else None
        sub_url = f"https://{domain}/sub/{c.sub_uuid}"
        usage = {
            "used_bytes": c.used_bytes,
            "traffic_limit_bytes": c.traffic_limit_bytes,
            "remaining_bytes": remaining_bytes(c),
            "expires_at": expires_at(c).isoformat(),
        }
        html = render_sub_page(
            label=c.label, sub_url=sub_url, platform=detect_platform(ua), usage=usage,
            alt_sub_url=alt_sub_url,
        )
        return Response(content=html, media_type="text/html")

    body, media_type = _negotiate(ua.lower(), domain, c.username, c.password, relays)

    title = base64.b64encode(c.label.encode()).decode()
    total = c.traffic_limit_bytes or 0
    expire_ts = int(expires_at(c).timestamp())
    headers = {
        "profile-title": f"base64:{title}",
        "profile-update-interval": "24",
        "content-disposition": f'attachment; filename="{_safe_filename(c.label)}.json"',
        "subscription-userinfo": (
            f"upload=0; download={c.used_bytes}; total={total}; expire={expire_ts}"
        ),
    }
    return Response(content=body, media_type=media_type, headers=headers)
