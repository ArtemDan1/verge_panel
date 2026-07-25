from datetime import datetime, timezone

from app.usage import LogTailer


def test_tailer_reads_only_new_complete_lines(tmp_path):
    log = tmp_path / "traffic.log"
    state = tmp_path / "cursor.json"
    log.write_text("line1\nline2\n")
    t = LogTailer(str(log), str(state))
    assert t.read_new() == ["line1", "line2"]
    # nothing new
    assert t.read_new() == []
    # append a partial line: not returned until newline arrives
    with open(log, "a") as f:
        f.write("line3")
    assert t.read_new() == []
    with open(log, "a") as f:
        f.write("\n")
    assert t.read_new() == ["line3"]


def test_tailer_resets_on_truncation(tmp_path):
    log = tmp_path / "traffic.log"
    state = tmp_path / "cursor.json"
    log.write_text("a\nb\n")
    t = LogTailer(str(log), str(state))
    t.read_new()
    log.write_text("c\n")  # truncated + rewritten
    assert t.read_new() == ["c"]


def test_tailer_missing_file_returns_empty(tmp_path):
    t = LogTailer(str(tmp_path / "nope.log"), str(tmp_path / "cursor.json"))
    assert t.read_new() == []


from app import usage
from app.models import Client


def test_parse_valid_traffic_line():
    r = usage.parse_log_line('{"level":"info","msg":"traffic","user":"alice","up":10,"down":20}')
    assert r.user == "alice"
    assert r.total == 30


def test_parse_ignores_non_traffic_lines():
    assert usage.parse_log_line('{"level":"debug","msg":"handled request"}') is None
    assert usage.parse_log_line("not json") is None
    assert usage.parse_log_line("") is None


def test_apply_usage_increments_client(db_session):
    db_session.add(Client(label="a", username="alice", password="p", sub_uuid="s"))
    db_session.commit()
    usage.apply_usage(db_session, [
        usage.UsageRecord("alice", 10, 20),
        usage.UsageRecord("alice", 1, 2),
        usage.UsageRecord("ghost", 5, 5),  # unknown user ignored
    ])
    c = db_session.query(Client).filter_by(username="alice").first()
    assert c.used_bytes == 33
    assert c.total_bytes == 33


def test_apply_usage_sets_last_seen_for_active_clients(db_session):
    db_session.add(Client(label="a", username="alice", password="p", sub_uuid="s1"))
    db_session.add(Client(label="b", username="bob", password="p", sub_uuid="s2"))
    db_session.commit()

    now = datetime(2026, 7, 25, 10, 0, tzinfo=timezone.utc)
    usage.apply_usage(db_session, [usage.UsageRecord("alice", 10, 20)], now=now)

    alice = db_session.query(Client).filter_by(username="alice").first()
    bob = db_session.query(Client).filter_by(username="bob").first()
    # SQLite drops tzinfo on round-trip, so compare naive-normalized values.
    assert alice.last_seen_at.replace(tzinfo=timezone.utc) == now
    assert bob.last_seen_at is None


def test_apply_usage_defaults_last_seen_to_current_time(db_session):
    db_session.add(Client(label="a", username="alice", password="p", sub_uuid="s1"))
    db_session.commit()

    before = datetime.now(timezone.utc)
    usage.apply_usage(db_session, [usage.UsageRecord("alice", 1, 1)])
    after = datetime.now(timezone.utc)

    alice = db_session.query(Client).filter_by(username="alice").first()
    seen = alice.last_seen_at
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    assert before <= seen <= after
