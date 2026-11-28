from app import backup
from unittest.mock import patch, MagicMock
import io


def test_libpq_url_strips_driver():
    assert backup.libpq_url("postgresql+psycopg://naive:naive@postgres:5432/naive") \
        == "postgresql://naive:naive@postgres:5432/naive"


def test_libpq_url_without_driver_unchanged():
    assert backup.libpq_url("postgresql://u:p@h:5432/db") == "postgresql://u:p@h:5432/db"


def test_import_requires_confirm(client, auth_headers):
    with patch("app.backup.subprocess.run") as run:
        resp = client.post(
            "/api/backup/import",
            headers=auth_headers,
            files={"dump": ("b.dump", io.BytesIO(b"data"), "application/octet-stream")},
            data={"confirm": "false"},
        )
    assert resp.status_code == 400
    run.assert_not_called()


def test_import_runs_pg_restore_and_reapplies(client, auth_headers, reloader):
    with patch("app.backup.subprocess.run") as run, \
         patch("app.backup.apply_proxy") as ap:
        run.return_value = MagicMock(returncode=0, stderr=b"")
        resp = client.post(
            "/api/backup/import",
            headers=auth_headers,
            files={"dump": ("b.dump", io.BytesIO(b"data"), "application/octet-stream")},
            data={"confirm": "true"},
        )
    assert resp.status_code == 200
    cmds = [c[0][0][0] for c in run.call_args_list]
    assert cmds == ["pg_restore", "alembic"]
    ap.assert_called_once()


def test_import_resets_admin_from_env(client, auth_headers, db_session, monkeypatch):
    from app.models import Admin
    from app.security import hash_password, verify_password

    def fake_restore(cmd, **kw):
        if cmd[0] == "pg_restore":
            # the dump brings the old server's admin with its old password
            db_session.query(Admin).delete()
            db_session.add(Admin(username="admin", password_hash=hash_password("old")))
            db_session.add(Admin(username="olduser", password_hash=hash_password("x")))
            db_session.commit()
        return MagicMock(returncode=0, stderr=b"")

    monkeypatch.setattr("app.config.settings.admin_username", "admin")
    monkeypatch.setattr("app.config.settings.admin_password", "admin")
    with patch("app.backup.subprocess.run", side_effect=fake_restore), \
         patch("app.backup.apply_proxy"):
        resp = client.post(
            "/api/backup/import",
            headers=auth_headers,
            files={"dump": ("b.dump", io.BytesIO(b"data"), "application/octet-stream")},
            data={"confirm": "true"},
        )
    assert resp.status_code == 200
    admins = db_session.query(Admin).all()
    assert [a.username for a in admins] == ["admin"]
    assert verify_password("admin", admins[0].password_hash)


def test_export_streams_pg_dump(client, auth_headers):
    with patch("app.backup.subprocess.Popen") as Popen:
        proc = MagicMock()
        proc.stdout = io.BytesIO(b"DUMPBYTES")
        proc.wait.return_value = 0
        Popen.return_value = proc
        resp = client.get("/api/backup/export", headers=auth_headers)
    assert resp.status_code == 200
    assert Popen.call_args[0][0][0] == "pg_dump"
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.content == b"DUMPBYTES"
