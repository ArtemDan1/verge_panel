from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Client, Relay


def test_client_has_accounting_fields_with_defaults():
    c = Client(label="a", username="u", password="p")
    # defaults are applied on flush; check column defaults exist by constructing
    assert Client.traffic_limit_bytes.nullable is True
    # explicit values round-trip
    c2 = Client(
        label="b", username="u2", password="p2",
        traffic_limit_bytes=1000, used_bytes=10, total_bytes=20,
        period_days=30, period_started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        auto_renew=True,
    )
    assert c2.traffic_limit_bytes == 1000
    assert c2.used_bytes == 10
    assert c2.total_bytes == 20
    assert c2.period_days == 30
    assert c2.auto_renew is True


def test_client_last_seen_at_is_nullable_and_defaults_to_none():
    assert Client.last_seen_at.nullable is True
    c = Client(label="c", username="u3", password="p3")
    assert c.last_seen_at is None
    c2 = Client(
        label="d", username="u4", password="p4",
        last_seen_at=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
    )
    assert c2.last_seen_at == datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)


def test_warp_domain_model():
    from app.models import WarpDomain
    d = WarpDomain(suffix="gemini.google.com")
    assert d.suffix == "gemini.google.com"
    assert WarpDomain.__tablename__ == "warp_domains"


def test_relay_defaults(db_session):
    relay = Relay(name="Москва-1", domain="ru.example.net")
    db_session.add(relay)
    db_session.commit()
    assert relay.enabled is True
    assert relay.status == "pending"
    assert len(relay.ping_secret) >= 24
    assert relay.dns_ready_at is None


def test_relay_domain_unique(db_session):
    db_session.add_all([
        Relay(name="Первый", domain="ru.example.net"),
        Relay(name="Второй", domain="ru.example.net"),
    ])
    with pytest.raises(IntegrityError):
        db_session.commit()
