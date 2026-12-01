import base64
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

import dns.exception
import dns.resolver
import josepy

from app.config import settings
from app.models import Relay
from app.runtime import restore_lock

_DIRECTORY = "https://acme-v02.api.letsencrypt.org/directory"
_account_uris: dict[tuple[bytes, str], str] = {}


def find_account_key(acme_dir: str) -> str | None:
    directory = Path(acme_dir) / "acme-v02.api.letsencrypt.org-directory" / "users"
    try:
        paths = directory.glob("*/*.key")
        key = max(paths, key=lambda path: (path.stat().st_mtime_ns, path), default=None)
    except OSError:
        return None
    return str(key) if key else None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def fetch_account_uri(key_pem: bytes, directory_url: str = _DIRECTORY) -> str | None:
    cache_key = (hashlib.sha256(key_pem).digest(), directory_url)
    if cached := _account_uris.get(cache_key):
        return cached

    try:
        key = josepy.JWK.load(key_pem)
        if isinstance(key, josepy.JWKRSA):
            algorithm = josepy.RS256
        elif isinstance(key, josepy.JWKEC) and key.key.curve.name == "secp256r1":
            algorithm = josepy.ES256
        else:
            return None

        with urlopen(Request(directory_url), timeout=5) as response:
            directory = json.loads(response.read(65536))
        account_url = directory["newAccount"]
        with urlopen(Request(directory["newNonce"], method="HEAD"), timeout=5) as response:
            nonce = response.headers["Replay-Nonce"]
        if not nonce:
            return None

        protected = _b64(json.dumps({
            "alg": algorithm.name,
            "jwk": key.public_key().to_json(),
            "nonce": nonce,
            "url": account_url,
        }).encode())
        payload = _b64(b'{"onlyReturnExisting":true}')
        signature = algorithm.sign(key.key, f"{protected}.{payload}".encode())
        request = Request(account_url, data=json.dumps({
            "protected": protected, "payload": payload, "signature": _b64(signature),
        }).encode(), headers={"Content-Type": "application/jose+json"})
        with urlopen(request, timeout=5) as response:
            uri = response.headers.get("Location")
    except (OSError, ValueError, KeyError, josepy.Error):
        return None

    if uri:
        _account_uris[cache_key] = uri
    return uri


def current_account_uri() -> str | None:
    key = find_account_key(settings.caddy_acme_dir)
    if key is None:
        return None
    try:
        return fetch_account_uri(Path(key).read_bytes())
    except OSError:
        return None


def caa_record(account_uri: str) -> str:
    return f'0 issue "letsencrypt.org; accounturi={account_uri}"'


def _lookup(domain: str):
    try:
        return list(dns.resolver.resolve(domain, "CAA", lifetime=5, search=False))
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []


def check_caa(domain: str, account_uri: str, *, lookup=_lookup) -> str:
    labels = domain.rstrip(".").split(".")
    for start in range(len(labels)):
        records = list(lookup(".".join(labels[start:])))
        if not records:
            continue
        for record in records:
            if record.tag.lower() != b"issue":
                continue
            issuer, *parameters = record.value.decode("ascii", errors="replace").split(";")
            if issuer.strip().lower() == "letsencrypt.org" and any(
                parameter.partition("=")[0].strip().lower() == "accounturi"
                and parameter.partition("=")[2].strip() == account_uri
                for parameter in parameters
            ):
                return "ok"
        return "mismatch"
    return "missing"


def check_all_caa(db) -> None:
    if restore_lock.is_set():
        return
    account_uri = current_account_uri()
    for relay in db.query(Relay).all():
        if restore_lock.is_set():
            db.rollback()
            return
        try:
            relay.caa_status = check_caa(relay.domain, account_uri) if account_uri else None
        except dns.exception.DNSException:
            continue
    if restore_lock.is_set():
        db.rollback()
    else:
        db.commit()
