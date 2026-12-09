"""Browser reachability and registered-client OAuth PKCE experiment.

The reachability probe never submits credentials. The optional login uses
an explicitly authorized client and a registered loopback callback only.
No secrets, callback URLs, tokens, or personal data are printed or saved.
"""
import argparse
import base64
import hashlib
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from lab import guarded_session, read_only_probe

ISSUER = "https://account.premierleague.com/as"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"

def pkce():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge

def metadata(session):
    response = session.get(DISCOVERY, allow_redirects=False)
    print("Discovery HTTP:", response.status_code)
    if response.status_code != 200:
        raise RuntimeError("Discovery failed")
    data = response.json()
    if (data.get("issuer") != ISSUER or data.get("authorization_endpoint") != ISSUER + "/authorize"
            or data.get("token_endpoint") != ISSUER + "/token"):
        raise RuntimeError("Unexpected provider metadata")
    print("PKCE S256 advertised:", "S256" in data.get("code_challenge_methods_supported", []))
    return data

def callback_code(path, expected_state):
    parsed = urlsplit(path)
    if parsed.path != "/callback" or parsed.fragment:
        return None
    query = parse_qs(parsed.query, keep_blank_values=True)
    if query.get("state") != [expected_state]:
        return None
    if "error" in query:
        raise RuntimeError("Provider rejected authorization")
    codes = query.get("code", [])
    return codes[0] if len(codes) == 1 and codes[0] else None

def probe():
    with guarded_session() as session:
        metadata(session)
        for name, url in (("Account", "https://account.premierleague.com/"),
                          ("FPL public API", "https://fantasy.premierleague.com/api/bootstrap-static/")):
            try:
                response = session.get(url, allow_redirects=False)
                print(name + " HTTP:", response.status_code)
            except Exception as exc:
                print(name + ":", type(exc).__name__)
    print("No sign-in performed.")

def login(client_id, port):
    if not sys.stdin.isatty():
        raise RuntimeError("Interactive terminal required")
    if not client_id or not (1024 <= port <= 65535):
        raise ValueError("Invalid client or port")
    print("Use only a client ID and callback explicitly approved for your application.")
    redirect = f"http://127.0.0.1:{port}/callback"
    print("Registered callback required:", redirect)
    state = secrets.token_urlsafe(32)
    verifier, challenge = pkce()
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            try:
                code = callback_code(self.path, state)
            except RuntimeError:
                result["error"] = True
                code = None
            if code:
                result["code"] = code
            self.send_response(200 if code else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Authorization received. Return to the terminal." if code
                             else b"Authorization not completed.")

    with guarded_session() as session:
        metadata(session)
        with HTTPServer(("127.0.0.1", port), Handler) as server:
            url = ISSUER + "/authorize?" + urlencode({
                "client_id": client_id, "redirect_uri": redirect,
                "response_type": "code", "scope": "openid profile email offline_access",
                "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            })
            if not webbrowser.open(url):
                raise RuntimeError("No graphical browser available; run on local desktop")
            from time import monotonic
            deadline = monotonic() + 300
            server.timeout = 1
            while not result and monotonic() < deadline:
                server.handle_request()
        if not result.get("code"):
            raise RuntimeError("Authorization not completed")
        response = session.post(ISSUER + "/token", data={
            "grant_type": "authorization_code", "client_id": client_id,
            "redirect_uri": redirect, "code": result["code"], "code_verifier": verifier,
        }, allow_redirects=False)
        print("Token exchange HTTP:", response.status_code)
        if response.status_code != 200:
            raise RuntimeError("Token exchange failed")
        token = response.json().get("access_token")
        if not isinstance(token, str) or not token:
            raise RuntimeError("No access token")
        read_only_probe(session, token)

def mock():
    verifier, challenge = pkce()
    assert 43 <= len(verifier) <= 128 and len(challenge) == 43
    assert callback_code("/callback?state=test&code=example", "test") == "example"
    assert callback_code("/callback?state=wrong&code=example", "test") is None
    assert callback_code("/other?state=test&code=example", "test") is None
    assert callback_code("/callback?state=test&code=a&code=b", "test") is None
    try:
        callback_code("/callback?state=test&error=access_denied", "test")
    except RuntimeError:
        pass
    else:
        raise AssertionError("OAuth error accepted")
    print("PASS: PKCE generation and callback validation")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["probe", "mock", "login"])
    parser.add_argument("--client-id")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        if args.command == "probe":
            probe()
        elif args.command == "mock":
            mock()
        else:
            login(args.client_id, args.port)
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
