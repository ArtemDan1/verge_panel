import socket as _socket
import threading

from app import warp


def _fake_socks5_server(reply_code: bytes) -> tuple[str, int, threading.Thread]:
    """Minimal SOCKS5 server: greets no-auth, then answers a CONNECT with
    reply_code (0x00 success, else failure). Serves exactly one connection."""
    srv = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    srv.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    host, port = srv.getsockname()

    def serve():
        conn, _ = srv.accept()
        with conn:
            conn.recv(262)                       # client greeting
            conn.sendall(b"\x05\x00")            # no-auth chosen
            conn.recv(512)                       # CONNECT request
            conn.sendall(b"\x05" + reply_code + b"\x00\x01\x00\x00\x00\x00\x00\x00")
        srv.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return host, port, t


def test_render_domains_file_sorted_deduped():
    out = warp.render_domains_file(["b.com", "a.com", "b.com"])
    assert out == "a.com\nb.com\n"


def test_render_domains_file_empty():
    assert warp.render_domains_file([]) == ""


def test_write_domains_file(tmp_path, monkeypatch):
    target = tmp_path / "sub" / "warp-domains.txt"
    monkeypatch.setattr(warp.settings, "warp_domains_file", str(target))
    warp.write_domains_file(["x.com"])
    assert target.read_text() == "x.com\n"


def test_socks5_connect_success():
    host, port, t = _fake_socks5_server(b"\x00")
    warp._socks5_connect(host, port, "cloudflare.com", 443, timeout=2.0)
    t.join(2)


def test_socks5_connect_failure_raises():
    host, port, t = _fake_socks5_server(b"\x01")  # general failure
    try:
        raised = False
        try:
            warp._socks5_connect(host, port, "cloudflare.com", 443, timeout=2.0)
        except OSError:
            raised = True
        assert raised
    finally:
        t.join(2)


TRACE = "fl=1\nh=cloudflare.com\nip=104.28.1.2\nts=1\nloc=NL\ncolo=AMS\nwarp=on\n"


def _fake_socks5_http(reply_code: bytes, body: str):
    """SOCKS5 server that, after a successful CONNECT, answers one plain HTTP
    request with `body` (TLS is stubbed out via _wrap_tls in the tests)."""
    srv = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    srv.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    host, port = srv.getsockname()

    def serve():
        conn, _ = srv.accept()
        with conn:
            conn.recv(262)
            conn.sendall(b"\x05\x00")
            conn.recv(512)
            conn.sendall(b"\x05" + reply_code + b"\x00\x01\x00\x00\x00\x00\x00\x00")
            if reply_code == b"\x00":
                conn.recv(4096)
                conn.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n" + body.encode()
                )
        srv.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return host, port, t


def _point_at(monkeypatch, host, port):
    monkeypatch.setattr(warp.settings, "warp_router_host", host)
    monkeypatch.setattr(warp.settings, "warp_router_port", port)
    monkeypatch.setattr(warp, "_wrap_tls", lambda sock, host: sock)


def test_parse_trace():
    t = warp.parse_trace(TRACE)
    assert t["ip"] == "104.28.1.2" and t["loc"] == "NL" and t["warp"] == "on"


def test_warp_trace_returns_egress(monkeypatch):
    host, port, t = _fake_socks5_http(b"\x00", TRACE)
    _point_at(monkeypatch, host, port)
    trace = warp.warp_trace(timeout=2.0)
    t.join(2)
    assert trace["loc"] == "NL" and trace["ip"] == "104.28.1.2"


def test_router_healthy_true_when_warp_on(monkeypatch):
    host, port, t = _fake_socks5_http(b"\x00", TRACE)
    _point_at(monkeypatch, host, port)
    assert warp.router_healthy() is True
    t.join(2)


def test_router_unhealthy_when_egress_not_warp(monkeypatch):
    # SOCKS works but traffic leaves directly (warp=off): must NOT count as up.
    host, port, t = _fake_socks5_http(b"\x00", TRACE.replace("warp=on", "warp=off"))
    _point_at(monkeypatch, host, port)
    assert warp.router_healthy() is False
    t.join(2)


def test_router_healthy_false_on_socks_failure(monkeypatch):
    host, port, t = _fake_socks5_http(b"\x01", "")
    _point_at(monkeypatch, host, port)
    assert warp.router_healthy() is False
    t.join(2)


def test_router_healthy_false_when_unreachable(monkeypatch):
    # Nothing listening on this port -> connection refused -> False.
    monkeypatch.setattr(warp.settings, "warp_router_host", "127.0.0.1")
    monkeypatch.setattr(warp.settings, "warp_router_port", 1)
    assert warp.router_healthy() is False
