import urllib.request
from typing import Protocol


class Reloader(Protocol):
    def reload(self, config_text: str) -> None: ...


class AdminApiReloader:
    def __init__(self, admin_url: str | None = None):
        from app.config import settings

        base = (admin_url or settings.caddy_admin_url).rstrip("/")
        self._url = f"{base}/load"

    def reload(self, config_text: str) -> None:
        req = urllib.request.Request(
            self._url,
            data=config_text.encode(),
            headers={"Content-Type": "text/caddyfile"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10)
