"""Experimental read-only OIDC refresh grant, inspired by fantasy-pl-mcp.

No secrets persisted. The provider may rotate the supplied refresh token,
invalidating the browser's old copy. Never use someone else's token.
"""
import argparse
import getpass
import sys
from dataclasses import dataclass, field
from time import monotonic
from lab import guarded_session, read_only_probe, FakeResponse

TOKEN_URL = "https://account.premierleague.com/as/token"
CLIENT_ID = "1f243d70-a140-4035-8c41-341f5af5aa12"

@dataclass(frozen=True)
class Tokens:
    access: str = field(repr=False)
    refresh: str = field(repr=False)
    expires_at: float
    rotated: bool

def refresh(session, refresh_token, client_id=CLIENT_ID, clock=monotonic):
    if not refresh_token or not client_id:
        raise ValueError("Missing token or client ID")
    response = session.post(
        TOKEN_URL,
        data={"grant_type": "refresh_token", "client_id": client_id,
              "refresh_token": refresh_token},
        headers={"accept-language": "en",
                 "content-type": "application/x-www-form-urlencoded"},
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Token endpoint HTTP {response.status_code}")
    body = response.json()
    access = body.get("access_token")
    if not isinstance(access, str) or not access:
        raise RuntimeError("Missing access token")
    replacement = body.get("refresh_token") or refresh_token
    if not isinstance(replacement, str):
        raise RuntimeError("Invalid refresh token")
    expires = int(body["expires_in"])
    if expires <= 0:
        raise RuntimeError("Invalid token lifetime")
    return Tokens(access, replacement, clock() + expires, replacement != refresh_token)

def mock():
    class Session:
        def post(self, url, **kwargs):
            assert url == TOKEN_URL
            assert kwargs["data"]["grant_type"] == "refresh_token"
            assert kwargs["data"]["refresh_token"] == "mock-original"
            assert "scope" not in kwargs["data"]
            assert kwargs["allow_redirects"] is False
            result = FakeResponse({"access_token": "mock-access",
                                   "refresh_token": "mock-rotated", "expires_in": 300})
            result.status_code = 200
            return result
    tokens = refresh(Session(), "mock-original", clock=lambda: 100)
    assert tokens.access == "mock-access"
    assert tokens.refresh == "mock-rotated"
    assert tokens.expires_at == 400 and tokens.rotated
    assert "mock-access" not in repr(tokens) and "mock-rotated" not in repr(tokens)
    class Failure:
        def post(self, url, **kwargs):
            result = FakeResponse({"error": "invalid_grant"})
            result.status_code = 400
            return result
    try:
        refresh(Failure(), "mock-original")
    except RuntimeError:
        pass
    else:
        raise AssertionError("Rejected token was accepted")
    print("PASS: mocked refresh, rotation, expiration and rejected grant")

def live(client_id):
    if not sys.stdin.isatty():
        raise RuntimeError("Interactive terminal required")
    print("WARNING: refresh may rotate your token; the new token is discarded when this lab exits.")
    print("Use only your own authorized account, preferably in a local/private environment.")
    if input("Type ROTATE to acknowledge: ") != "ROTATE":
        print("Cancelled")
        return
    token = getpass.getpass("Authorized refresh token (hidden): ")
    with guarded_session(trace=True) as session:
        tokens = refresh(session, token, client_id)
        print("Token exchange: successful; rotated:", tokens.rotated)
        read_only_probe(session, tokens.access)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["mock", "live"])
    parser.add_argument("--client-id", default=CLIENT_ID)
    args = parser.parse_args()
    try:
        if args.command == "mock":
            mock()
        else:
            live(args.client_id)
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
