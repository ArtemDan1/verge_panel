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
    caddyfile_path: str = "/data/caddy/Caddyfile"
    caddy_admin_url: str = "http://caddy:2019"
    traffic_log_path: str = "/var/log/caddy/traffic.log"
    usage_state_path: str = "/var/log/caddy/.usage_cursor.json"
    warp_domains_file: str = "/warp/warp-domains.txt"
    warp_router_host: str = "warp-router"
    warp_router_port: int = 1080
    warp_health_canary_host: str = "cloudflare.com"
    warp_health_canary_port: int = 443


settings = AppSettings()
