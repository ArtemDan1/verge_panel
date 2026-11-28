import os
import socket
import ssl

from app.config import settings


def render_domains_file(suffixes: list[str]) -> str:
    uniq = sorted(set(s.strip() for s in suffixes if s.strip()))
    if not uniq:
        return ""
    return "".join(f"{s}\n" for s in uniq)


def write_domains_file(suffixes: list[str]) -> None:
    path = settings.warp_domains_file
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(render_domains_file(suffixes))
    os.replace(tmp, path)


def _recv_exact(s: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise OSError("socks5: connection closed")
        buf += chunk
    return buf


def _socks5_open(
    proxy_host: str, proxy_port: int, dst_host: str, dst_port: int, timeout: float
) -> socket.socket:
    """SOCKS5 no-auth handshake + CONNECT. Returns the tunnelled socket (the
    caller owns it); raises OSError on any protocol/socket failure."""
    s = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    try:
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")  # VER=5, 1 method, no-auth
        if _recv_exact(s, 2) != b"\x05\x00":
            raise OSError("socks5: no-auth not accepted")
        host_bytes = dst_host.encode("idna")
        # CONNECT: VER, CMD=1, RSV, ATYP=3 (domain), len, host, port
        s.sendall(
            b"\x05\x01\x00\x03"
            + bytes([len(host_bytes)])
            + host_bytes
            + dst_port.to_bytes(2, "big")
        )
        head = _recv_exact(s, 4)
        if head[0] != 0x05 or head[1] != 0x00:
            raise OSError(f"socks5: connect rejected ({head!r})")
        # Drain the bound address so the stream starts at the payload.
        atyp = head[3]
        if atyp == 0x01:
            _recv_exact(s, 4 + 2)
        elif atyp == 0x04:
            _recv_exact(s, 16 + 2)
        elif atyp == 0x03:
            _recv_exact(s, _recv_exact(s, 1)[0] + 2)
        else:
            raise OSError(f"socks5: bad atyp {atyp}")
        return s
    except BaseException:
        s.close()
        raise


def _socks5_connect(
    proxy_host: str, proxy_port: int, dst_host: str, dst_port: int, timeout: float
) -> None:
    _socks5_open(proxy_host, proxy_port, dst_host, dst_port, timeout).close()


def _wrap_tls(sock: socket.socket, host: str) -> socket.socket:
    return ssl.create_default_context().wrap_socket(sock, server_hostname=host)


def parse_trace(text: str) -> dict[str, str]:
    """Parse Cloudflare's /cdn-cgi/trace body (key=value per line)."""
    out = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep and k and " " not in k:
            out[k.strip()] = v.strip()
    return out


def warp_trace(timeout: float = 5.0) -> dict[str, str] | None:
    """Fetch https://<canary>/cdn-cgi/trace THROUGH the router. Cloudflare
    answers with the egress IP, its country (loc) and warp=on|plus|off, so this
    proves traffic really leaves via WARP — not merely that the SOCKS port is
    open. Returns None on any failure."""
    host = settings.warp_health_canary_host
    try:
        raw = _socks5_open(
            settings.warp_router_host,
            settings.warp_router_port,
            host,
            settings.warp_health_canary_port,
            timeout,
        )
        with _wrap_tls(raw, host) as s:
            s.sendall(
                f"GET /cdn-cgi/trace HTTP/1.1\r\nHost: {host}\r\n"
                "User-Agent: verge-panel\r\nConnection: close\r\n\r\n".encode()
            )
            data = b""
            while len(data) < 65536:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
    except (OSError, ssl.SSLError, ValueError):
        return None
    _, _, body = data.decode("utf-8", "replace").partition("\r\n\r\n")
    trace = parse_trace(body)
    return trace or None


def router_healthy() -> bool:
    """True iff the router's egress for the canary is actually WARP.
    Fail-safe: anything else returns False so Caddy falls back to direct."""
    trace = warp_trace()
    return bool(trace) and trace.get("warp") in ("on", "plus")
