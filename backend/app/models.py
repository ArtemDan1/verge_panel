import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Boolean, DateTime, BigInteger, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Client(Base):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    password: Mapped[str] = mapped_column(String)
    sub_uuid: Mapped[str] = mapped_column(
        String, unique=True, index=True, default=lambda: uuid.uuid4().hex
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    traffic_limit_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    used_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    period_days: Mapped[int] = mapped_column(Integer, default=30)
    period_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class WarpDomain(Base):
    __tablename__ = "warp_domains"
    id: Mapped[int] = mapped_column(primary_key=True)
    suffix: Mapped[str] = mapped_column(String, unique=True, index=True)


class Relay(Base):
    __tablename__ = "relays"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    domain: Mapped[str] = mapped_column(String(253), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    ping_secret: Mapped[str] = mapped_column(String, default=lambda: secrets.token_urlsafe(24))
    install_token: Mapped[str | None] = mapped_column(String, unique=True)
    install_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    installed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dns_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String, default="pending")
    resolved_ips: Mapped[str] = mapped_column(String, default="")
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String)
    caa_status: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    @property
    def has_pending_install(self) -> bool:
        if not self.install_token or not self.install_token_expires_at:
            return False
        expires = self.install_token_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return expires > _now()
