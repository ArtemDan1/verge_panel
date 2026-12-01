import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field, field_validator


class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ClientCreate(BaseModel):
    label: str
    traffic_limit_bytes: int | None = None
    period_days: int = 30
    auto_renew: bool = False


class ClientUpdate(BaseModel):
    label: str | None = None
    enabled: bool | None = None
    traffic_limit_bytes: int | None = None
    period_days: int | None = None
    auto_renew: bool | None = None


class ClientOut(BaseModel):
    id: int
    label: str
    username: str
    sub_uuid: str
    enabled: bool
    created_at: datetime
    traffic_limit_bytes: int | None
    used_bytes: int
    total_bytes: int
    period_days: int
    period_started_at: datetime
    auto_renew: bool
    last_seen_at: datetime | None

    @computed_field
    @property
    def expires_at(self) -> datetime:
        from app.policy import expires_at
        return expires_at(self)

    @computed_field
    @property
    def remaining_bytes(self) -> int | None:
        from app.policy import remaining_bytes
        return remaining_bytes(self)

    @computed_field
    @property
    def effective_active(self) -> bool:
        from app.policy import effective_active
        return effective_active(self)

    @computed_field
    @property
    def online(self) -> bool:
        from app.policy import is_online
        return is_online(self)

    class Config:
        from_attributes = True


class ClientBulkCreate(BaseModel):
    labels: list[str]


class ClientBulkUpdate(BaseModel):
    ids: list[int]
    enabled: bool | None = None
    traffic_limit_bytes: int | None = None
    period_days: int | None = None


class ClientBulkDelete(BaseModel):
    ids: list[int]


class WarpDomainsIn(BaseModel):
    suffixes: list[str]


class WarpDomainsOut(BaseModel):
    suffixes: list[str]


def _relay_name(value: str) -> str:
    name = value.strip()
    if not 1 <= len(name) <= 32 or name.casefold() in {"авто", "напрямую", "proxy", "auto", "direct"}:
        raise ValueError("Invalid or reserved relay name")
    return name


class RelayCreate(BaseModel):
    name: str
    domain: str

    _validate_name = field_validator("name")(_relay_name)

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, value: str) -> str:
        from app.config import settings

        domain = value.strip().lower()
        labels = domain.split(".")
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if (len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit()
                or not all(re.fullmatch(label, part) for part in labels)
                or domain == settings.domain.lower().rstrip(".")):
            raise ValueError("Expected a relay FQDN different from the main domain")
        return domain


class RelayUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        return _relay_name(value) if value is not None else None


class RelayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    domain: str
    enabled: bool
    install_token_expires_at: datetime | None
    installed_at: datetime | None
    dns_ready_at: datetime | None
    status: str
    resolved_ips: str
    latency_ms: int | None
    last_check_at: datetime | None
    last_error: str | None
    caa_status: str | None
    created_at: datetime
    has_pending_install: bool


class RelayInstallCommand(BaseModel):
    install_command: str


class RelayCreated(RelayOut, RelayInstallCommand):
    pass


class PanelMeta(BaseModel):
    panel_path_set: bool
