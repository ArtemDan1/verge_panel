import base64
import json
import os
from types import SimpleNamespace

import josepy
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

URI = "https://acme.example/acct/42"


def test_find_newest_account_key(tmp_path):
    from app.caa import find_account_key

    directory = tmp_path / "acme-v02.api.letsencrypt.org-directory" / "users"
    assert find_account_key(str(tmp_path)) is None
    for name, age in [("older", 10), ("newer", 20)]:
        path = directory / name / f"{name}.key"
        path.parent.mkdir(parents=True)
        path.write_text(name)
        os.utime(path, (age, age))
    assert find_account_key(str(tmp_path)) == str(directory / "newer" / "newer.key")


@pytest.mark.parametrize("records, expected", [
    ({}, "missing"),
    ({"example.net": [f"letsencrypt.org; accounturi={URI}"]}, "ok"),
    ({"example.net": [f"letsencrypt.org; accounturi={URI}"], "relay.example.net": ["letsencrypt.org; accounturi=other"]}, "mismatch"),
    ({"relay.example.net": ["letsencrypt.org"]}, "mismatch"),
])
def test_check_caa(records, expected):
    from app.caa import caa_record, check_caa

    def lookup(domain):
        return [SimpleNamespace(tag=b"issue", value=value.encode()) for value in records.get(domain, [])]

    assert caa_record(URI) == f'0 issue "letsencrypt.org; accounturi={URI}"'
    assert check_caa("relay.example.net", URI, lookup=lookup) == expected


def test_fetch_account_uri_signs_acme_request(monkeypatch):
    from app import caa

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    account_url = "https://acme.example/new-account"
    nonce_url = "https://acme.example/new-nonce"

    def decode(value):
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    class Reply:
        def __init__(self, headers=None, value=None):
            self.headers = headers or {}
            self.value = value

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, *_):
            return json.dumps(self.value).encode()

    def urlopen(request, timeout):
        if request.get_method() == "GET":
            return Reply(value={"newAccount": account_url, "newNonce": nonce_url})
        if request.get_method() == "HEAD":
            assert request.full_url == nonce_url
            return Reply({"Replay-Nonce": "nonce"})
        data = json.loads(request.data)
        protected = json.loads(decode(data["protected"]))
        assert protected["nonce"] == "nonce"
        assert protected["url"] == account_url == request.full_url
        assert protected["alg"] == "ES256"
        assert json.loads(decode(data["payload"])) == {"onlyReturnExisting": True}
        signed = f'{data["protected"]}.{data["payload"]}'.encode()
        assert josepy.ES256.verify(key.public_key(), signed, decode(data["signature"]))
        return Reply({"Location": URI})

    monkeypatch.setattr(caa, "urlopen", urlopen)
    assert caa.fetch_account_uri(pem, "https://acme.example/directory") == URI
