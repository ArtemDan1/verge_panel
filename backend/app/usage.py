import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable


@dataclass
class UsageRecord:
    user: str
    up: int
    down: int

    @property
    def total(self) -> int:
        return self.up + self.down


def parse_log_line(line: str) -> UsageRecord | None:
    line = line.strip()
    if not line:
        return None
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    user, up, down = obj.get("user"), obj.get("up"), obj.get("down")
    if user is None or up is None or down is None:
        return None
    return UsageRecord(user=str(user), up=int(up), down=int(down))


def apply_usage(db, records: Iterable[UsageRecord], now: datetime | None = None) -> None:
    from app.models import Client

    totals: dict[str, int] = {}
    for r in records:
        totals[r.user] = totals.get(r.user, 0) + r.total
    if not totals:
        return
    seen_at = now or datetime.now(timezone.utc)
    for username, delta in totals.items():
        c = db.query(Client).filter_by(username=username).first()
        if c is None:
            continue
        c.used_bytes = (c.used_bytes or 0) + delta
        c.total_bytes = (c.total_bytes or 0) + delta
        c.last_seen_at = seen_at
    db.commit()


import os


class LogTailer:
    def __init__(self, path: str, state_path: str):
        self.path = path
        self.state_path = state_path

    def _load(self) -> tuple[int | None, int]:
        try:
            with open(self.state_path) as f:
                s = json.load(f)
            return s.get("inode"), int(s.get("offset", 0))
        except (FileNotFoundError, json.JSONDecodeError):
            return None, 0

    def _save(self, inode: int, offset: int) -> None:
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"inode": inode, "offset": offset}, f)
        os.replace(tmp, self.state_path)

    def read_new(self) -> list[str]:
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return []
        saved_inode, offset = self._load()
        if saved_inode != st.st_ino or st.st_size < offset:
            offset = 0
        with open(self.path, "rb") as f:
            f.seek(offset)
            data = f.read()
        nl = data.rfind(b"\n")
        if nl == -1:
            self._save(st.st_ino, offset)
            return []
        consumed = data[: nl + 1]
        self._save(st.st_ino, offset + len(consumed))
        return consumed.decode("utf-8", "replace").splitlines()
