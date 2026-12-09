import json

from app.models import Client


def test_subscription_returns_full_profile_by_default(client, db_session):
    db_session.add(
        Client(label="My Phone", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    r = client.get("/sub/abc")
    assert r.status_code == 200
    prof = json.loads(r.text)
    assert prof["inbounds"][0]["type"] == "mixed"
    out = prof["outbounds"][0]
    assert out["type"] == "naive"
    assert out["server"] == "vpn.example.com"
    assert out["username"] == "alice"
    assert prof["route"]["final"] == "proxy"


def test_subscription_outbounds_only_for_hiddify(client, db_session):
    # Hiddify injects its own inbound+route; an embedded inbound breaks it, so
    # it must receive an outbounds-only fragment (matched by UA).
    db_session.add(
        Client(label="My Phone", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    frag = json.loads(client.get("/sub/abc", headers={"user-agent": "HiddifyNext/2.0.0"}).text)
    assert "inbounds" not in frag
    assert "route" not in frag
    assert frag["outbounds"][0]["type"] == "naive"


def test_subscription_headers(client, db_session):
    import base64
    db_session.add(
        Client(label="My Phone", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    r = client.get("/sub/abc")
    assert r.headers["profile-title"] == "base64:" + base64.b64encode("My Phone".encode()).decode()
    assert r.headers["profile-update-interval"] == "24"
    assert r.headers["content-disposition"] == 'attachment; filename="My_Phone.json"'


def test_subscription_filename_sanitized(client, db_session):
    db_session.add(
        Client(label="My/Phone v2!", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    r = client.get("/sub/abc")
    assert r.headers["content-disposition"] == 'attachment; filename="My_Phone_v2.json"'


def test_subscription_userinfo_header(client, db_session):
    from datetime import datetime, timezone
    from app.models import Client
    db_session.add(Client(
        label="a", username="alice", password="pw1", sub_uuid="subid", enabled=True,
        traffic_limit_bytes=1000, used_bytes=250,
        period_started_at=datetime(2026, 1, 1, tzinfo=timezone.utc), period_days=30,
    ))
    db_session.commit()

    resp = client.get("/sub/subid", headers={"user-agent": "sing-box"})
    info = resp.headers["subscription-userinfo"]
    assert "download=250" in info
    assert "total=1000" in info
    expire = int(datetime(2026, 1, 31, tzinfo=timezone.utc).timestamp())
    assert f"expire={expire}" in info


def test_subscription_unknown_uuid_404(client, db_session):
    assert client.get("/sub/nope").status_code == 404


def test_subscription_disabled_404(client, db_session):
    db_session.add(
        Client(label="a", username="alice", password="pw1", sub_uuid="abc", enabled=False)
    )
    db_session.commit()
    assert client.get("/sub/abc").status_code == 404


_BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15"


def test_subscription_browser_gets_html_page(client, db_session):
    db_session.add(
        Client(label="My Phone", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    r = client.get("/sub/abc", headers={"user-agent": _BROWSER_UA})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "window.__SUB__" in r.text
    assert "My Phone" in r.text
    assert "vpn.example.com/sub/abc" in r.text
    assert '"platform": "desktop"' in r.text


def test_subscription_client_still_gets_json(client, db_session):
    # Regression: non-browser UA must keep returning the JSON profile.
    db_session.add(
        Client(label="My Phone", username="alice", password="pw1", sub_uuid="abc", enabled=True)
    )
    db_session.commit()
    r = client.get("/sub/abc", headers={"user-agent": "sing-box/1.8.0"})
    assert r.headers["content-type"].startswith("application/json")
    json.loads(r.text)  # parses


def test_unknown_sub_no_custom_page(client, db_session):
    from app import subpage

    response = client.get("/sub/nope", headers={"user-agent": _BROWSER_UA})
    assert response.status_code == 404
    assert response.content == b""
    assert not hasattr(subpage, "render_sub_404")


def test_browser_sub_page_includes_usage(client, db_session):
    from datetime import datetime, timezone
    from app.models import Client

    db_session.add(
        Client(
            label="vip",
            username="u",
            password="p",
            sub_uuid="webid",
            enabled=True,
            traffic_limit_bytes=1000,
            used_bytes=250,
            period_started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            period_days=30,
        )
    )
    db_session.commit()
    resp = client.get("/sub/webid", headers={"user-agent": "Mozilla/5.0"})
    assert resp.status_code == 200
    assert "used_bytes" in resp.text
    assert "250" in resp.text


def test_subscription_lists_every_relay_direct_and_auto(client, db_session):
    from datetime import datetime, timezone
    from app.models import Relay

    ready = datetime.now(timezone.utc)
    db_session.add_all([
        Client(label="Phone", username="alice", password="p", sub_uuid="relayprofile"),
        Relay(name="A", domain="unreachable.example.net", status="unreachable", dns_ready_at=ready),
        Relay(name="B", domain="working.example.net", status="ok", dns_ready_at=ready),
        Relay(name="C", domain="disabled.example.net", enabled=False, status="ok", dns_ready_at=ready),
        # Added in the panel but no DNS yet: Caddy has no cert for it.
        Relay(name="0", domain="pending.example.net", status="ok"),
    ])
    db_session.commit()
    path = "/sub/relayprofile"

    body = client.get(path, headers={"user-agent": "sing-box 1.12"}).json()
    out = {entry["tag"]: entry for entry in body["outbounds"]}
    assert set(out) == {"proxy", "Авто", "Через A", "Через B", "Напрямую"}
    assert out["proxy"]["type"] == "selector"
    assert out["proxy"]["default"] == "Авто"
    assert out["proxy"]["outbounds"] == ["Авто", "Через A", "Через B", "Напрямую"]
    assert out["Авто"]["type"] == "urltest"
    # A relay is healthy, so the direct route stays out of auto.
    assert out["Авто"]["outbounds"] == ["Через A", "Через B"]
    assert out["Через B"]["server"] == "working.example.net"
    assert out["Через B"]["tls"]["server_name"] == "working.example.net"
    assert out["Напрямую"]["server"] == "vpn.example.com"
    assert body["route"]["final"] == "proxy"

    frag = client.get(path, headers={"user-agent": "HiddifyNext/2.0"}).json()
    assert set(frag) == {"outbounds"}
    assert [o["tag"] for o in frag["outbounds"]] == ["Через A", "Через B", "Напрямую"]
    assert {o["type"] for o in frag["outbounds"]} == {"naive"}

    browser = client.get(path, headers={"user-agent": _BROWSER_UA})
    assert '"alt_sub_url": "https://working.example.net/sub/relayprofile"' in browser.text


def test_subscription_auto_includes_direct_without_healthy_relay(client, db_session):
    from datetime import datetime, timezone
    from app.models import Relay

    db_session.add_all([
        Client(label="Phone", username="alice", password="p", sub_uuid="relayprofile"),
        Relay(name="A", domain="down.example.net", status="unreachable",
              dns_ready_at=datetime.now(timezone.utc)),
    ])
    db_session.commit()
    body = client.get("/sub/relayprofile", headers={"user-agent": "sing-box"}).json()
    auto = next(o for o in body["outbounds"] if o["tag"] == "Авто")
    assert auto["outbounds"] == ["Через A", "Напрямую"]
    browser = client.get("/sub/relayprofile", headers={"user-agent": _BROWSER_UA})
    assert '"alt_sub_url":' not in browser.text


def test_relay_named_like_a_group_does_not_collide(client, db_session):
    from datetime import datetime, timezone
    from app.models import Relay

    db_session.add_all([
        Client(label="Phone", username="alice", password="p", sub_uuid="relayprofile"),
        Relay(name="proxy", domain="p.example.net", status="ok",
              dns_ready_at=datetime.now(timezone.utc)),
    ])
    db_session.commit()
    body = client.get("/sub/relayprofile", headers={"user-agent": "sing-box"}).json()
    tags = [o["tag"] for o in body["outbounds"]]
    assert len(tags) == len(set(tags))
    assert "Через proxy" in tags
