import hashlib
import re

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://naive:naive@postgres:5432/naive"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    admin_username: str = "admin"
    admin_password: str = "admin"
    domain: str = ""
    panel_path: str = ""
    caddy_acme_dir: str = "/caddy-acme"
    caddyfile_path: str = "/data/caddy/Caddyfile"
    caddy_admin_url: str = "http://caddy:2019"
    traffic_log_path: str = "/var/log/caddy/traffic.log"
    usage_state_path: str = "/var/log/caddy/.usage_cursor.json"
    warp_domains_file: str = "/warp/warp-domains.txt"
    warp_router_host: str = "warp-router"
    warp_router_port: int = 1080
    warp_health_canary_host: str = "cloudflare.com"
    warp_health_canary_port: int = 443

    @field_validator("panel_path")
    @classmethod
    def validate_panel_path(cls, value: str) -> str:
        if value and not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", value):
            raise ValueError("PANEL_PATH must contain 16–64 letters, digits, underscores or hyphens")
        return value

    @property
    def panel_prefix(self) -> str:
        return self.panel_path or "admin"


settings = AppSettings()


def instance_id() -> str:
    return hashlib.sha256(f"verge-instance:{settings.jwt_secret}".encode()).hexdigest()[:32]
