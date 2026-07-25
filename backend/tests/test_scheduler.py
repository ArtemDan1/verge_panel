from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app import scheduler
from app.models import Client, Settings


def test_run_maintenance_renews_expired_auto_client(db_session):
    db_session.add(Settings(domain="vpn.example.com"))
    old_start = datetime.now(timezone.utc) - timedelta(days=40)
    db_session.add(Client(
        label="a", username="alice", password="p", sub_uuid="s",
        period_days=30, period_started_at=old_start, auto_renew=True, used_bytes=500,
    ))
    db_session.commit()

    with patch("app.scheduler.apply_proxy") as ap:
        scheduler.run_maintenance(db_session, MagicMock())

    c = db_session.query(Client).filter_by(username="alice").first()
    assert c.used_bytes == 0
    ap.assert_called_once()


def test_run_maintenance_leaves_non_auto_expired(db_session):
    db_session.add(Settings(domain="vpn.example.com"))
    old_start = datetime.now(timezone.utc) - timedelta(days=40)
    db_session.add(Client(
        label="b", username="bob", password="p", sub_uuid="s2",
        period_days=30, period_started_at=old_start, auto_renew=False, used_bytes=500,
    ))
    db_session.commit()

    with patch("app.scheduler.apply_proxy") as ap:
        scheduler.run_maintenance(db_session, MagicMock())

    c = db_session.query(Client).filter_by(username="bob").first()
    assert c.used_bytes == 500
    ap.assert_called_once()
