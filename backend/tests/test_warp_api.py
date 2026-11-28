from unittest.mock import patch


def test_put_and_get_warp_domains(client, auth_headers):
    with patch("app.routers.warp.write_domains_file") as wdf:
        resp = client.put("/api/warp/domains", headers=auth_headers,
                          json={"suffixes": ["b.com", "a.com", "a.com"]})
    assert resp.status_code == 200
    assert resp.json()["suffixes"] == ["a.com", "b.com"]  # sorted + deduped
    wdf.assert_called_once()

    got = client.get("/api/warp/domains", headers=auth_headers)
    assert got.json()["suffixes"] == ["a.com", "b.com"]


def test_put_warp_domains_requires_auth(client):
    resp = client.put("/api/warp/domains", json={"suffixes": []})
    assert resp.status_code == 401


def test_warp_status_reports_health(client, auth_headers):
    from unittest.mock import patch

    trace = {"ip": "104.28.1.2", "loc": "NL", "colo": "AMS", "warp": "on"}
    with patch("app.routers.warp.warp_trace", return_value=trace):
        resp = client.get("/api/warp/status", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == {"healthy": True, "ip": "104.28.1.2", "loc": "NL", "colo": "AMS"}


def test_warp_status_down(client, auth_headers):
    with patch("app.routers.warp.warp_trace", return_value=None):
        resp = client.get("/api/warp/status", headers=auth_headers)
    assert resp.json()["healthy"] is False


def test_warp_status_requires_auth(client):
    resp = client.get("/api/warp/status")
    assert resp.status_code == 401
