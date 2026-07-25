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
    assert run.call_args[0][0][0] == "pg_restore"
    ap.assert_called_once()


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
