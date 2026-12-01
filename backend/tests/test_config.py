import pytest
from pydantic import ValidationError

from app import config
from app.config import settings


def test_warp_settings_defaults():
    assert settings.warp_router_host == "warp-router"
    assert settings.warp_router_port == 1080
    assert settings.warp_domains_file.endswith("warp-domains.txt")


def test_panel_prefix():
    assert config.AppSettings(panel_path="").panel_prefix == "admin"
    assert config.AppSettings(panel_path="a" * 20).panel_prefix == "a" * 20


@pytest.mark.parametrize("path", ["short", "has/slash" + "x" * 20])
def test_panel_path_invalid_rejected(path):
    with pytest.raises(ValidationError):
        config.AppSettings(panel_path=path)


def test_instance_id_stable_and_secret_dependent(monkeypatch):
    identifier = config.instance_id()
    assert len(identifier) == 32
    assert config.instance_id() == identifier
    monkeypatch.setattr(config.settings, "jwt_secret", "another-secret")
    assert config.instance_id() != identifier
