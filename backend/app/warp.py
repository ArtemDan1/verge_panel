import os
import socket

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


def _socks5_connect(
    proxy_host: str, proxy_port: int, dst_host: str, dst_port: int, timeout: float
) -> None:
    """SOCKS5 no-auth handshake + CONNECT to dst through the proxy.
    Returns on success; raises OSError on any protocol/socket failure."""
    with socket.create_connection((proxy_host, proxy_port), timeout=timeout) as s:
        s.settimeout(timeout)
        # greeting: VER=5, 1 method, 0x00 = no auth
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            raise OSError("socks5: no-auth not accepted")
        host_bytes = dst_host.encode("idna")
        # CONNECT: VER, CMD=1, RSV, ATYP=3 (domain), len, host, port
        req = (
            b"\x05\x01\x00\x03"
            + bytes([len(host_bytes)])
            + host_bytes
            + dst_port.to_bytes(2, "big")
        )
        s.sendall(req)
        reply = s.recv(4)
        if len(reply) < 2 or reply[0] != 0x05 or reply[1] != 0x00:
            raise OSError(f"socks5: connect rejected ({reply!r})")


def router_healthy() -> bool:
    """True iff a SOCKS5 CONNECT to the WARP canary succeeds through the
    router within the timeout. Fail-safe: any error returns False so Caddy
    falls back to direct."""
    try:
        _socks5_connect(
            settings.warp_router_host,
            settings.warp_router_port,
            settings.warp_health_canary_host,
            settings.warp_health_canary_port,
            timeout=3.0,
        )
        return True
    except OSError:
        return False
