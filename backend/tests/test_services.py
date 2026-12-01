from datetime import datetime, timezone
from unittest.mock import MagicMock

from app import services
from app.models import Client


def _db_with(clients):
    db = MagicMock()
    db.query.return_value.all.return_value = clients
    return db


def _active_client(**kw):
    base = dict(
        label="a", username="alice", password="pw1", sub_uuid="x", enabled=True,
        traffic_limit_bytes=None, used_bytes=0, period_days=30,
        period_started_at=datetime(2026, 1, 1, tzinfo=timezone.utc), auto_renew=False,
    )
    base.update(kw)
    return Client(**base)


def test_apply_proxy_includes_only_effective_active(tmp_path, monkeypatch):
    cf = tmp_path / "Caddyfile"
    monkeypatch.setattr(services.settings, "caddyfile_path", str(cf))
    monkeypatch.setattr(services, "_now", lambda: datetime(2026, 1, 10, tzinfo=timezone.utc))

    over = _active_client(username="bob", password="pw2", sub_uuid="y",
                          traffic_limit_bytes=100, used_bytes=100)
    db = _db_with([_active_client(), over])
    reloader = MagicMock()

    services.apply_proxy(db, reloader)

    text = cf.read_text()
    assert "basic_auth alice pw1" in text
    assert "basic_auth bob pw2" not in text
    reloader.reload.assert_called_once_with(text)


def test_apply_proxy_skips_reload_when_unchanged(tmp_path, monkeypatch):
    cf = tmp_path / "Caddyfile"
    monkeypatch.setattr(services.settings, "caddyfile_path", str(cf))
    monkeypatch.setattr(services, "_now", lambda: datetime(2026, 1, 10, tzinfo=timezone.utc))
    db = _db_with([_active_client()])
    reloader = MagicMock()

    services.apply_proxy(db, reloader)
    services.apply_proxy(db, reloader)  # second call: content identical

    assert reloader.reload.call_count == 1


def test_apply_proxy_skips_when_no_domain(tmp_path, monkeypatch):
    cf = tmp_path / "Caddyfile"
    monkeypatch.setattr(services.settings, "caddyfile_path", str(cf))
    monkeypatch.setattr(services.settings, "domain", "")
    db = MagicMock()
    reloader = MagicMock()

    services.apply_proxy(db, reloader)

    assert not cf.exists()
    reloader.reload.assert_not_called()


def test_apply_proxy_adds_upstream_when_router_healthy(tmp_path, monkeypatch):
    cf = tmp_path / "Caddyfile"
    monkeypatch.setattr(services.settings, "caddyfile_path", str(cf))
    monkeypatch.setattr(services, "_now", lambda: datetime(2026, 1, 10, tzinfo=timezone.utc))
    monkeypatch.setattr(services.warp, "router_healthy", lambda: True)
    db = _db_with([_active_client()])
    services.apply_proxy(db, MagicMock())
    assert "upstream socks5://warp-router:1080" in cf.read_text()


def test_apply_proxy_no_upstream_when_router_down(tmp_path, monkeypatch):
    cf = tmp_path / "Caddyfile"
    monkeypatch.setattr(services.settings, "caddyfile_path", str(cf))
    monkeypatch.setattr(services, "_now", lambda: datetime(2026, 1, 10, tzinfo=timezone.utc))
    monkeypatch.setattr(services.warp, "router_healthy", lambda: False)
    db = _db_with([_active_client()])
    services.apply_proxy(db, MagicMock())
    assert "upstream socks5://warp-router:1080" not in cf.read_text()


def test_apply_proxy_includes_only_dns_ready_relays(db_session, reloader, tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from app.models import Relay
    from app.services import apply_proxy

    path = tmp_path / "Caddyfile"
    monkeypatch.setattr("app.services.settings.caddyfile_path", str(path))
    db_session.add_all([
        Relay(name="Ready", domain="ready.example.net", enabled=False,
              dns_ready_at=datetime.now(timezone.utc)),
        Relay(name="Waiting", domain="waiting.example.net"),
    ])
    db_session.commit()
    apply_proxy(db_session, reloader)
    assert "ready.example.net" in path.read_text()
    assert "waiting.example.net" not in path.read_text()


def test_apply_proxy_retries_failed_reload(db_session, reloader, tmp_path, monkeypatch):
    import pytest
    from app.services import apply_proxy

    monkeypatch.setattr("app.services.settings.caddyfile_path", str(tmp_path / "Caddyfile"))
    reloader.reload.side_effect = [OSError("Caddy unavailable"), None]
    with pytest.raises(OSError):
        apply_proxy(db_session, reloader)
    apply_proxy(db_session, reloader)
    apply_proxy(db_session, reloader)
    assert reloader.reload.call_count == 2
