from app.config import settings


def test_warp_settings_defaults():
    assert settings.warp_router_host == "warp-router"
    assert settings.warp_router_port == 1080
    assert settings.warp_domains_file.endswith("warp-domains.txt")
