from datetime import datetime

from pydantic import BaseModel, computed_field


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


class SettingsIn(BaseModel):
    domain: str


class SettingsOut(BaseModel):
    domain: str


class WarpDomainsIn(BaseModel):
    suffixes: list[str]


class WarpDomainsOut(BaseModel):
    suffixes: list[str]
