from unittest.mock import MagicMock

from app import bootstrap
from app.models import Admin
from app.security import hash_password, verify_password


def _env_admin(monkeypatch, username="root", password="rootpw"):
    monkeypatch.setattr(bootstrap.settings, "admin_username", username)
    monkeypatch.setattr(bootstrap.settings, "admin_password", password)


def test_bootstrap_creates_env_admin(db_session, monkeypatch):
    _env_admin(monkeypatch)
    bootstrap.run(db_session, reloader=MagicMock())
    admins = db_session.query(Admin).all()
    assert [a.username for a in admins] == ["root"]
    assert verify_password("rootpw", admins[0].password_hash)


def test_sync_admin_replaces_restored_admin(db_session, monkeypatch):
    # Simulates a restored dump: an old admin with an old password.
    db_session.query(Admin).delete()
    db_session.add(Admin(username="oldadmin", password_hash=hash_password("oldpw")))
    db_session.commit()
    _env_admin(monkeypatch)

    bootstrap.sync_admin(db_session)

    admins = db_session.query(Admin).all()
    assert [a.username for a in admins] == ["root"]
    assert verify_password("rootpw", admins[0].password_hash)


def test_sync_admin_resets_password_from_env(db_session, monkeypatch):
    # Same username in the dump, but a different (old) password.
    _env_admin(monkeypatch, username="admin", password="newpw")
    bootstrap.sync_admin(db_session)
    admin = db_session.query(Admin).filter_by(username="admin").one()
    assert verify_password("newpw", admin.password_hash)
    assert not verify_password("admin", admin.password_hash)


def test_bootstrap_uses_reload_not_restart(db_session, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.services.settings.caddyfile_path", str(tmp_path / "Caddyfile")
    )
    reloader = MagicMock()
    bootstrap.run(db_session, reloader)
    # domain present (env) -> a reload happens
    assert reloader.reload.called


def test_bootstrap_idempotent(db_session, monkeypatch):
    monkeypatch.setattr(bootstrap.settings, "domain", "")
    bootstrap.run(db_session, reloader=MagicMock())
    bootstrap.run(db_session, reloader=MagicMock())
    assert db_session.query(Admin).count() == 1


def test_bootstrap_writes_warp_domains_file(db_session):
    from app.config import settings
    from app.models import WarpDomain
    db_session.add(WarpDomain(suffix="gemini.google.com"))
    db_session.commit()
    bootstrap.run(db_session, reloader=MagicMock())
    with open(settings.warp_domains_file) as f:
        assert f.read() == "gemini.google.com\n"
