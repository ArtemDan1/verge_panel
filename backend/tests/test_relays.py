from datetime import datetime, timezone

import pytest

from app.config import instance_id
from app.models import Relay

NOW = datetime.now(timezone.utc)


@pytest.mark.parametrize(
    "ready,ips,answer,expected,became_ready",
    [
        (False, [], (None, None, None), "pending", False),
        (False, ["192.0.2.1"], (None, None, None), "dns_mismatch", False),
        (False, ["192.0.2.2"], (None, None, None), "pending", True),
        (True, [], (None, None, None), "dns_mismatch", False),
        (True, ["192.0.2.2"], (instance_id, 12, None), "ok", False),
        (True, ["192.0.2.2"], ("other", 12, None), "dns_mismatch", False),
        (True, ["192.0.2.2"], (None, None, "timeout"), "unreachable", False),
    ],
)
def test_check_relay(ready, ips, answer, expected, became_ready):
    from app.relays import check_relay

    relay = Relay(name="Relay", domain="relay.example.net", status="pending", ping_secret="secret")
    if ready:
        relay.dns_ready_at = NOW

    def ping(*_):
        assert ready and ips
        body, latency, error = answer
        return body() if callable(body) else body, latency, error

    assert check_relay(relay, ["192.0.2.1"], NOW, resolve=lambda _: ips, ping=ping) == became_ready
    assert relay.status == expected
    assert relay.last_check_at == NOW
    assert relay.dns_ready_at == (NOW if ready or became_ready else None)
    assert relay.latency_ms == (12 if expected == "ok" else None)


def test_check_all_batches_reload_and_keeps_dns_ready_relays(db_session, reloader, monkeypatch, tmp_path):
    from app import relays
    from app.services import apply_proxy

    path = tmp_path / "Caddyfile"
    monkeypatch.setattr("app.services.settings.caddyfile_path", str(path))
    domains = {"vpn.example.com": ["192.0.2.1"], "a.example.net": ["192.0.2.2"],
               "b.example.net": ["192.0.2.3"]}
    monkeypatch.setattr(relays, "resolve_ips", lambda name: domains[name])
    db_session.add_all([Relay(name="A", domain="a.example.net"), Relay(name="B", domain="b.example.net")])
    db_session.commit()
    relays.check_all(db_session, reloader, NOW)
    reloader.reload.assert_called_once()
    domains["a.example.net"] = []
    domains["b.example.net"] = []
    relays.check_all(db_session, reloader, NOW)
    apply_proxy(db_session, reloader)
    reloader.reload.assert_called_once()
    assert ":443, vpn.example.com, a.example.net, b.example.net {" in path.read_text()
