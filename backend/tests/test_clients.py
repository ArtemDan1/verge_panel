def test_create_client_with_limits_and_returns_computed(client, auth_headers):
    resp = client.post("/api/clients", headers=auth_headers, json={
        "label": "vip", "traffic_limit_bytes": 1000, "period_days": 7, "auto_renew": True,
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["traffic_limit_bytes"] == 1000
    assert body["period_days"] == 7
    assert body["auto_renew"] is True
    assert body["used_bytes"] == 0
    assert body["remaining_bytes"] == 1000
    assert body["effective_active"] is True
    assert "expires_at" in body


def test_update_client_limit(client, auth_headers):
    created = client.post("/api/clients", headers=auth_headers, json={"label": "a"}).json()
    resp = client.patch(f"/api/clients/{created['id']}", headers=auth_headers,
                        json={"traffic_limit_bytes": 500})
    assert resp.status_code == 200
    assert resp.json()["traffic_limit_bytes"] == 500


def test_requires_token(client):
    assert client.get("/api/clients").status_code == 401


def test_create_list_update_delete(client, auth_headers, reloader):
    # domain must be set for apply_proxy to (re)generate the Caddyfile
    client.put("/api/settings", json={"domain": "vpn.example.com"}, headers=auth_headers)

    # create
    r = client.post("/api/clients", json={"label": "Phone"}, headers=auth_headers)
    assert r.status_code == 201
    c = r.json()
    assert c["label"] == "Phone"
    assert c["username"] and c["sub_uuid"] and c["enabled"] is True
    cid = c["id"]
    assert reloader.reload.called  # Caddy hot-reloaded

    # list
    r = client.get("/api/clients", headers=auth_headers)
    assert r.status_code == 200 and len(r.json()) == 1

    # disable
    r = client.patch(
        f"/api/clients/{cid}", json={"enabled": False}, headers=auth_headers
    )
    assert r.status_code == 200 and r.json()["enabled"] is False

    # delete
    r = client.delete(f"/api/clients/{cid}", headers=auth_headers)
    assert r.status_code == 204
    assert client.get("/api/clients", headers=auth_headers).json() == []


def test_bulk_create_makes_one_client_per_label(client, auth_headers, reloader):
    client.put("/api/settings", json={"domain": "vpn.example.com"}, headers=auth_headers)
    reloader.reload.reset_mock()
    r = client.post("/api/clients/bulk", headers=auth_headers,
                    json={"labels": ["Alice", "Bob", "Carol"]})
    assert r.status_code == 201
    body = r.json()
    assert [c["label"] for c in body] == ["Alice", "Bob", "Carol"]
    assert all(c["traffic_limit_bytes"] is None for c in body)
    assert all(c["period_days"] == 30 for c in body)
    assert all(c["auto_renew"] is False for c in body)
    assert reloader.reload.call_count == 1  # single reload for the whole batch


def test_bulk_update_sets_fields_including_unlimited(client, auth_headers, reloader):
    client.put("/api/settings", json={"domain": "vpn.example.com"}, headers=auth_headers)
    a = client.post("/api/clients", json={"label": "a", "traffic_limit_bytes": 500}, headers=auth_headers).json()
    b = client.post("/api/clients", json={"label": "b", "traffic_limit_bytes": 500}, headers=auth_headers).json()
    reloader.reload.reset_mock()
    r = client.patch("/api/clients/bulk", headers=auth_headers,
                     json={"ids": [a["id"], b["id"]], "traffic_limit_bytes": None, "enabled": False})
    assert r.status_code == 200
    body = r.json()
    assert all(c["traffic_limit_bytes"] is None for c in body)  # explicit null applied
    assert all(c["enabled"] is False for c in body)
    assert reloader.reload.call_count == 1


def test_bulk_update_ignores_unknown_ids(client, auth_headers):
    client.put("/api/settings", json={"domain": "vpn.example.com"}, headers=auth_headers)
    a = client.post("/api/clients", json={"label": "a"}, headers=auth_headers).json()
    r = client.patch("/api/clients/bulk", headers=auth_headers,
                     json={"ids": [a["id"], 9999], "period_days": 14})
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1 and body[0]["period_days"] == 14


def test_bulk_delete(client, auth_headers, reloader):
    client.put("/api/settings", json={"domain": "vpn.example.com"}, headers=auth_headers)
    a = client.post("/api/clients", json={"label": "a"}, headers=auth_headers).json()
    b = client.post("/api/clients", json={"label": "b"}, headers=auth_headers).json()
    reloader.reload.reset_mock()
    r = client.post("/api/clients/bulk-delete", headers=auth_headers,
                    json={"ids": [a["id"], b["id"]]})
    assert r.status_code == 204
    assert client.get("/api/clients", headers=auth_headers).json() == []
    assert reloader.reload.call_count == 1


def test_client_response_exposes_last_seen_and_online(client, auth_headers):
    created = client.post("/api/clients", headers=auth_headers, json={"label": "n"}).json()
    assert created["last_seen_at"] is None
    assert created["online"] is False

    listed = client.get("/api/clients", headers=auth_headers).json()
    row = next(c for c in listed if c["id"] == created["id"])
    assert "last_seen_at" in row
    assert row["online"] is False
