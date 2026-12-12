"""Sign-in mode, checked against a stand-in sign-in service that runs inside the test.

The harness holds no passwords. It only checks tokens issued by the service named in
OAUTH_ISSUER, and tells chat apps where that service is.
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from mcp import Client

REPO = Path(__file__).resolve().parent.parent
ISSUER_PORT = 8791
HARNESS_PORT = 8792
ISSUER = f"http://127.0.0.1:{ISSUER_PORT}"
BASE = f"http://127.0.0.1:{HARNESS_PORT}"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())), "kid": "test-key", "use": "sig", "alg": "RS256"}


class Issuer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/.well-known/oauth-authorization-server":
            body = {"issuer": ISSUER, "jwks_uri": f"{ISSUER}/jwks", "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token", "code_challenge_methods_supported": ["S256"]}
        elif self.path == "/jwks":
            body = {"keys": [JWK]}
        else:
            self.send_error(404)
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def token(**overrides):
    claims = {"iss": ISSUER, "sub": "author-42", "aud": f"{BASE}/mcp", "exp": int(time.time()) + 600,
              "scope": "documents", "client_id": "chat-app"}
    claims.update(overrides)
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": "test-key"})


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    except urllib.error.URLError:
        return 0, {}, b""


@pytest.fixture(scope="module")
def signed_in_harness(tmp_path_factory):
    issuer = HTTPServer(("127.0.0.1", ISSUER_PORT), Issuer)
    threading.Thread(target=issuer.serve_forever, daemon=True).start()
    env = {**os.environ, "AUTH_MODE": "oauth", "OAUTH_ISSUER": ISSUER, "OAUTH_AUDIENCE": f"{BASE}/mcp",
           "PUBLIC_URL": BASE, "DATA_DIR": str(tmp_path_factory.mktemp("data"))}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "harness.main:app", "--port", str(HARNESS_PORT), "--log-level", "warning"], cwd=REPO, env=env)
    try:
        for _ in range(60):
            if get(f"{BASE}/healthz")[0] == 200:
                break
            time.sleep(0.25)
        yield BASE
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        issuer.shutdown()


def post_mcp(headers=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()
    req = urllib.request.Request(f"{BASE}/mcp", data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers)


def test_a_call_without_a_token_is_refused_and_told_where_to_sign_in(signed_in_harness):
    status, headers = post_mcp()
    assert status == 401
    challenge = headers.get("www-authenticate") or headers.get("WWW-Authenticate")
    assert challenge.startswith("Bearer") and "resource_metadata=" in challenge
    metadata_url = challenge.split('resource_metadata="')[1].split('"')[0]
    status, _, body = get(metadata_url)
    metadata = json.loads(body)
    assert status == 200
    assert metadata["resource"] == f"{BASE}/mcp"  # must equal the address typed into the chat app
    assert metadata["authorization_servers"] == [ISSUER]


@pytest.mark.parametrize("bad", [
    {"exp": int(time.time()) - 600},          # expired
    {"iss": "http://someone-else.example"},  # wrong sign-in service
    {"aud": "http://another-server.example/mcp"},  # issued for a different server
])
def test_bad_tokens_are_refused(signed_in_harness, bad):
    status, _ = post_mcp({"Authorization": f"Bearer {token(**bad)}"})
    assert status == 401


def test_a_token_signed_by_someone_else_is_refused(signed_in_harness):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode({"iss": ISSUER, "sub": "x", "aud": f"{BASE}/mcp", "exp": int(time.time()) + 600}, other,
                        algorithm="RS256", headers={"kid": "test-key"})
    assert post_mcp({"Authorization": f"Bearer {forged}"})[0] == 401


@pytest.mark.anyio
async def test_a_valid_token_connects_and_identifies_the_account(signed_in_harness):
    import httpx2

    from mcp.client.streamable_http import streamable_http_client

    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token()}"}) as http:
        async with Client(streamable_http_client(f"{BASE}/mcp", http_client=http)) as client:
            who = (await client.call_tool("whoami", {})).structured_content
            assert who == {**who, "auth_mode": "oauth", "signed_in": True, "subject": "author-42", "client_id": "chat-app"}
            doc = await client.call_tool("read_document", {"document_id": "lighthouse"})
            assert not doc.is_error


def test_the_website_itself_stays_open_in_the_harness(signed_in_harness):
    # Documented limitation: the harness website has no login, because it holds sample text only.
    assert get(f"{BASE}/api/documents")[0] == 200
