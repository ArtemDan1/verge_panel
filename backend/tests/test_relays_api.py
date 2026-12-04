from datetime import datetime, timezone

import pytest

from app.models import Relay


def test_relay_crud_and_token_rotation(client, auth_headers, db_session, reloader, monkeypatch, tmp_path):
    payload = {"name": " Москва-1 ", "domain": "RU.example.net"}
    response = client.post("/api/relays", json=payload, headers=auth_headers)
    assert response.status_code == 201
    relay = response.json()
    assert relay["name"] == "Москва-1"
    assert relay["domain"] == "ru.example.net"
    assert relay["has_pending_install"]
    assert "install_token" not in relay
    assert "ping_secret" not in relay
    assert relay["install_command"].startswith("curl -fsSL https://vpn.example.com/i/")

    assert client.post("/api/relays", json={**payload, "name": "Другой"}, headers=auth_headers).status_code == 409
    relay_id = relay["id"]
    path = f"/api/relays/{relay_id}"
    assert not client.patch(path, json={"enabled": False}, headers=auth_headers).json()["enabled"]
    rotation = client.post(f"{path}/install-token", headers=auth_headers)
    assert rotation.status_code == 200
    old_token = relay["install_command"].split("/i/")[1].split()[0]
    assert client.get(f"/i/{old_token}").status_code == 404
    new_install = rotation.json()
    new_token = new_install["install_command"].split("/i/")[1].split()[0]
    downloaded = client.get(f"/i/{new_token}")
    assert downloaded.status_code == 200
    assert relay["install_script"] == new_install["install_script"] == downloaded.text

    from app.services import apply_proxy

    db_session.get(Relay, relay_id).dns_ready_at = datetime.now(timezone.utc)
    db_session.commit()
    apply_proxy(db_session, reloader)
    reloader.reset_mock()
    assert client.delete(path, headers=auth_headers).status_code == 204
    reloader.reload.assert_called_once()
    assert client.get("/api/relays", headers=auth_headers).json() == []


@pytest.mark.parametrize("name,domain", [("OK", "VPN.example.com"), ("OK", "bad_domain"), ("   ", "ru.example.net")])
def test_relay_validation(client, auth_headers, name, domain):
    assert client.post("/api/relays", json={"name": name, "domain": domain}, headers=auth_headers).status_code == 422


def test_relay_api_requires_auth_and_panel_meta(client, auth_headers):
    assert client.get("/api/relays").status_code == 401
    assert client.get("/api/panel/meta", headers=auth_headers).json() == {"panel_path_set": False}
