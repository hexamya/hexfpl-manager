"""Isolated PR #135 reproduction. No credentials or tokens persisted."""
import argparse
import ast
import asyncio
import base64
import getpass
import hashlib
import json
import re
import secrets
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urljoin, urlparse
from urllib.request import urlopen

SHA = "b1a4d17573f480841b50e6b35169bf6008aee114"
RAW = "https://raw.githubusercontent.com/Tonio101/fpl/" + SHA + "/"
FILES = ("fpl/fpl.py", "fpl/utils.py", "fpl/constants.py", "fpl/models/user.py", "setup.py")
CACHE = Path.home() / ".cache" / "fpl-auth-pr135" / SHA
API = "https://fantasy.premierleague.com/api/"
HOSTS = {"account.premierleague.com", "fantasy.premierleague.com"}

def prepare():
    for name in FILES:
        dest = CACHE / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(RAW + name, timeout=25) as response:
            dest.write_bytes(response.read())
    print("Pinned PR source downloaded:", SHA)

def source(name):
    return ast.parse((CACHE / name).read_text(encoding="utf-8"), filename=name)

def extracted(session_factory):
    tree = source("fpl/fpl.py")
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "FPL")
    names = {"_generate_code_verifier", "_generate_code_challenge", "login_v2"}
    cls.body = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    scope = dict(base64=base64, hashlib=hashlib, re=re, secrets=secrets, uuid=uuid,
                 requests=SimpleNamespace(Session=session_factory))
    # Constants are plain URL definitions in the pinned source.
    constants = source("fpl/constants.py")
    safe = [n for n in constants.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in {"API_BASE_URL", "API_AUTH_BASE_URL", "API_URLS"} for t in n.targets)]
    exec(compile(ast.Module(body=safe, type_ignores=[]), "constants", "exec"), scope)
    exec(compile(ast.Module(body=[cls], type_ignores=[]), "pr135", "exec"), scope)
    return scope["FPL"](), scope["API_URLS"]

def audit():
    for file in ("fpl/fpl.py", "fpl/models/user.py", "fpl/utils.py"):
        calls = [n.lineno for n in ast.walk(source(file)) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id == "fetch"
                 and len(n.args) < 3 and not any(k.arg == "access_token" for k in n.keywords)]
        print(f"{file}: fetch calls missing required token: {sorted(calls)}")
    tree = source("fpl/fpl.py")
    old = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "login")
    print("Legacy login decorated with DeprecationWarning:",
          any(isinstance(d, ast.Name) and d.id == "DeprecationWarning" for d in old.decorator_list))
    util = source("fpl/utils.py")
    for n in util.body:
        if isinstance(n, ast.AsyncFunctionDef) and n.name in {"post", "post_transfer"}:
            print(f"{n.name}: async context manager with synchronous requests session:",
                  any(isinstance(x, ast.AsyncWith) for x in ast.walk(n)))
    print("requests listed in setup.py:", '"requests"' in (CACHE / "setup.py").read_text())

class FakeResponse:
    def __init__(self, body=None, text="", headers=None):
        self.body = body
        self.text = text
        self.headers = headers or {}
    def json(self):
        return self.body

class FakeSession:
    def __init__(self):
        self.calls = []
        self.initial = None
        self.posts = iter([
            FakeResponse({"id": "start", "interactionId": "id", "interactionToken": "interaction"}),
            FakeResponse({"id": "continue"}),
            FakeResponse({"dvResponse": "mock-dv"}),
            FakeResponse(headers={"Location": "https://fantasy.premierleague.com/?code=mock-code"}),
            FakeResponse({"access_token": "mock-token", "refresh_token": "mock-refresh"}),
        ])
    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        if url.endswith("/as/authorize"):
            self.initial = kwargs["params"]
            return FakeResponse(text='<input name="state" value="mock-state"> {"accessToken":"mock-start"}')
        return FakeResponse({"player": {"entry": 123}})
    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return next(self.posts)

def mock_test():
    session = FakeSession()
    client, _ = extracted(lambda: session)
    asyncio.run(client.login_v2("example@example.invalid", "fake-password"))
    assert client.access_token == "mock-token"
    assert client.session is session
    assert len(session.calls) == 7
    token_request = session.calls[-2][2]["data"]
    verifier = token_request["code_verifier"]
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert session.initial["code_challenge"] == expected
    assert session.calls[-1][2]["headers"]["X-API-Authorization"] == "Bearer mock-token"
    print("PASS: actual PR login_v2 executed against seven mocked requests; PKCE and API header verified.")
    print("NOTE: mock success does not validate current Premier League server behavior.")

def guarded_session(trace=False):
    import requests
    class GuardedSession(requests.Session):
        @staticmethod
        def check(url):
            p = urlparse(url)
            if p.scheme != "https" or p.hostname not in HOSTS or p.username or p.password:
                raise RuntimeError("Unexpected destination")
        def request(self, method, url, **kwargs):
            self.check(url)
            kwargs.setdefault("timeout", 25)
            response = super().request(method, url, **kwargs)
            if trace:
                path = urlparse(url).path
                if path == "/as/authorize":
                    phase = "authorize"
                elif path.endswith("/start"):
                    phase = "davinci-start"
                elif path.endswith("/customHTMLTemplate"):
                    phase = "davinci-interaction"
                elif path == "/as/resume":
                    phase = "resume"
                elif path == "/as/token":
                    phase = "token-exchange"
                elif path == "/api/me/":
                    phase = "me"
                elif path.startswith("/api/my-team/"):
                    phase = "my-team"
                else:
                    phase = "other"
                print(f"TRACE {phase}: HTTP {response.status_code}", flush=True)
                try:
                    body = response.json()
                except ValueError:
                    body = None
                known = ("id", "interactionId", "interactionToken", "dvResponse",
                         "access_token", "refresh_token", "expires_in", "error",
                         "error_description", "message", "code", "nextEvent",
                         "challenge", "challengeStatus", "screen", "status")
                if isinstance(body, dict):
                    present = ", ".join(key for key in known if key in body)
                    print("  Known fields:", present or "(none)", flush=True)
                    if any(key in body for key in ("challenge", "challengeStatus")):
                        print("  Challenge indicator present; stop.", flush=True)
                        raise RuntimeError("Challenge indicator")
                    if "error" in body:
                        allowed = {"invalid_grant", "invalid_client", "invalid_request",
                                   "access_denied", "login_required", "interaction_required",
                                   "unauthorized_client", "temporarily_unavailable"}
                        error = body["error"]
                        if isinstance(error, str) and error in allowed:
                            print("  OAuth error:", error, flush=True)
                else:
                    print("  Response: non-object JSON or non-JSON", flush=True)
                if phase == "resume":
                    target = response.headers.get("Location")
                    print("  Redirect header:", "present" if target else "absent", flush=True)
                if response.status_code >= 400:
                    raise RuntimeError("HTTP error; stop")
            return response
        def get_redirect_target(self, response):
            target = super().get_redirect_target(response)
            if target:
                self.check(urljoin(response.url, target))
            return target
    return GuardedSession()

def read_only_probe(session, token):
    headers = {"X-API-Authorization": "Bearer " + token}
    me = session.get(API + "me/", headers=headers, allow_redirects=False)
    print("GET /me/: HTTP", me.status_code)
    me.raise_for_status()
    if me.status_code != 200:
        raise RuntimeError("Unexpected /me/ response")
    player = me.json().get("player") or {}
    entry = player.get("entry")
    if not isinstance(entry, int) or entry <= 0:
        raise RuntimeError("No authenticated entry in /me/")
    print("Authenticated entry: present")
    team = session.get(API + f"my-team/{entry}/", headers=headers, allow_redirects=False)
    print("GET /my-team/: HTTP", team.status_code)
    team.raise_for_status()
    if team.status_code != 200:
        raise RuntimeError("Unexpected /my-team/ response")
    picks = team.json().get("picks")
    if not isinstance(picks, list):
        raise RuntimeError("No picks in response")
    print("Squad picks count:", len(picks))
    print("PASS: authenticated read-only API probe")

def live_login():
    if not sys.stdin.isatty():
        raise RuntimeError("Interactive terminal required")
    print("Experimental: own account only. No password or token saved. Stop on MFA/challenge/failure.")
    email = getpass.getpass("Your FPL email (hidden): ")
    password = getpass.getpass("Your FPL password (hidden): ")
    if not email or not password:
        raise RuntimeError("Empty credentials")
    with guarded_session(trace=True) as session:
        client, _ = extracted(lambda: session)
        try:
            asyncio.run(client.login_v2(email, password))
        except KeyError as exc:
            allowed = {"id", "interactionId", "interactionToken", "dvResponse", "Location", "access_token"}
            key = exc.args[0] if exc.args else None
            if isinstance(key, str) and key in allowed:
                print("Missing expected field:", key, flush=True)
            raise
        read_only_probe(session, client.access_token)

def live_token():
    if not sys.stdin.isatty():
        raise RuntimeError("Interactive terminal required")
    token = getpass.getpass("Your authorized FPL access token (hidden): ")
    if not token:
        raise RuntimeError("Empty token")
    with guarded_session(trace=True) as session:
        read_only_probe(session, token)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "audit", "mock", "live-login", "live-token"])
    args = parser.parse_args()
    try:
        {"prepare": prepare, "audit": audit, "mock": mock_test,
         "live-login": live_login, "live-token": live_token}[args.command]()
    except Exception as exc:
        # Never print response bodies, exception messages, or tracebacks containing secrets.
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
