from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app import policy


def _client(**kw):
    base = dict(
        enabled=True, traffic_limit_bytes=None, used_bytes=0, total_bytes=0,
        period_days=30, period_started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        auto_renew=False,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_expires_at_is_start_plus_period():
    c = _client()
    assert policy.expires_at(c) == datetime(2026, 1, 31, tzinfo=timezone.utc)


def test_effective_active_true_when_within_limits():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    assert policy.effective_active(_client(), now) is True


def test_effective_active_false_over_limit():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    c = _client(traffic_limit_bytes=100, used_bytes=100)
    assert policy.effective_active(c, now) is False


def test_effective_active_false_when_expired():
    now = datetime(2026, 2, 10, tzinfo=timezone.utc)
    assert policy.effective_active(_client(), now) is False


def test_effective_active_false_when_disabled():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    assert policy.effective_active(_client(enabled=False), now) is False


def test_remaining_bytes_none_when_unlimited():
    assert policy.remaining_bytes(_client()) is None


def test_remaining_bytes_clamped_at_zero():
    c = _client(traffic_limit_bytes=100, used_bytes=150)
    assert policy.remaining_bytes(c) == 0


def test_maybe_roll_renews_when_expired_and_auto():
    now = datetime(2026, 2, 10, tzinfo=timezone.utc)
    c = _client(auto_renew=True, used_bytes=999)
    assert policy.maybe_roll_period(c, now) is True
    assert c.used_bytes == 0
    assert c.period_started_at == now


def test_maybe_roll_noop_when_not_auto():
    now = datetime(2026, 2, 10, tzinfo=timezone.utc)
    c = _client(auto_renew=False, used_bytes=999)
    assert policy.maybe_roll_period(c, now) is False
    assert c.used_bytes == 999


def test_is_online_false_when_never_seen():
    assert policy.is_online(_client(last_seen_at=None)) is False


def test_is_online_true_within_window():
    now = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
    c = _client(last_seen_at=now - timedelta(minutes=1))
    assert policy.is_online(c, now) is True


def test_is_online_false_outside_window():
    now = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
    c = _client(last_seen_at=now - timedelta(minutes=10))
    assert policy.is_online(c, now) is False


def test_is_online_false_exactly_at_window_boundary():
    now = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
    c = _client(last_seen_at=now - policy.ONLINE_WINDOW)
    assert policy.is_online(c, now) is False


def test_is_online_handles_naive_timestamp():
    now = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
    c = _client(last_seen_at=datetime(2026, 7, 25, 11, 59))  # naive, трактуется как UTC
    assert policy.is_online(c, now) is True


def test_is_online_ignores_enabled_and_limits():
    now = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
    c = _client(
        enabled=False, traffic_limit_bytes=100, used_bytes=100,
        last_seen_at=now - timedelta(seconds=30),
    )
    assert policy.is_online(c, now) is True
