from datetime import datetime, timedelta, timezone


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


ONLINE_WINDOW = timedelta(minutes=5)


def is_online(client, now: datetime | None = None) -> bool:
    if client.last_seen_at is None:
        return False
    return (now or _now()) - _aware(client.last_seen_at) < ONLINE_WINDOW


def expires_at(client) -> datetime:
    return _aware(client.period_started_at) + timedelta(days=client.period_days)


def is_expired(client, now: datetime | None = None) -> bool:
    return (now or _now()) >= expires_at(client)


def over_limit(client) -> bool:
    return (
        client.traffic_limit_bytes is not None
        and client.used_bytes >= client.traffic_limit_bytes
    )


def effective_active(client, now: datetime | None = None) -> bool:
    now = now or _now()
    return bool(client.enabled) and not over_limit(client) and not is_expired(client, now)


def remaining_bytes(client) -> int | None:
    if client.traffic_limit_bytes is None:
        return None
    return max(0, client.traffic_limit_bytes - client.used_bytes)


def maybe_roll_period(client, now: datetime | None = None) -> bool:
    now = now or _now()
    if is_expired(client, now) and client.auto_renew:
        client.used_bytes = 0
        client.period_started_at = now
        return True
    return False
