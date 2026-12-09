"""In-memory session management for a successful official browser sign-in.

By default no tokens are written to disk; an optional encrypted vault stores only the refresh grant. A failed or ambiguous refresh
invalidates this local session; do not retry a potentially rotated grant.
"""
from dataclasses import dataclass, field
from time import monotonic
from urllib.parse import parse_qs

TOKEN_URL = "https://account.premierleague.com/as/token"


class LoginRequired(RuntimeError):
    pass


def observed_client(form):
    """Accept only the client identifier from the successful code grant."""
    q = parse_qs(form or "")
    if q.get("grant_type") != ["authorization_code"]:
        return None
    ids = q.get("client_id", [])
    if len(ids) != 1 or not ids[0] or len(ids[0]) > 256:
        return None
    return ids[0]


@dataclass(frozen=True)
class TokenSet:
    access: str = field(repr=False)
    refresh: str | None = field(repr=False)
    expires_at: float
    client_id: str | None = field(repr=False)

    @classmethod
    def from_response(cls, body, client_id, clock=monotonic, previous=None):
        access = body.get("access_token")
        if not isinstance(access, str) or not access:
            raise LoginRequired("Missing access token")
        refresh = body.get("refresh_token", previous)
        if refresh is not None and (not isinstance(refresh, str) or not refresh):
            raise LoginRequired("Invalid refresh token")
        expires = body.get("expires_in")
        if isinstance(expires, bool):
            raise LoginRequired("Invalid lifetime")
        try:
            ttl = int(expires)
        except (TypeError, ValueError, OverflowError):
            raise LoginRequired("Missing token lifetime") from None
        if ttl <= 0:
            raise LoginRequired("Invalid token lifetime")
        return cls(access, refresh, clock() + ttl, client_id)


class SessionManager:
    def __init__(self, http, tokens, clock=monotonic, margin=30, vault=None):
        self.http = http
        self.tokens = tokens
        self.clock = clock
        self.margin = margin
        self.vault = vault

    def clear(self):
        self.tokens = None

    def status(self):
        if self.tokens is None:
            print("Session: login required")
            return
        print("Access token lifetime remaining:", max(0, int(self.tokens.expires_at - self.clock())), "seconds")
        print("Refresh token present:", bool(self.tokens.refresh))
        print("Original client ID available:", bool(self.tokens.client_id))

    def access_token(self):
        if self.tokens is None:
            raise LoginRequired("No session")
        if self.clock() >= self.tokens.expires_at - self.margin:
            if self.tokens.refresh and self.tokens.client_id:
                self.refresh()
            elif self.clock() >= self.tokens.expires_at:
                self.clear()
                raise LoginRequired("Expired session")
        return self.tokens.access

    def refresh(self):
        old = self.tokens
        if old is None or not old.refresh or not old.client_id:
            raise LoginRequired("Refresh unavailable")
        try:
            if self.vault is not None:
                self.vault.invalidate()
            response = self.http.post(
                TOKEN_URL,
                data={"grant_type": "refresh_token", "client_id": old.client_id,
                      "refresh_token": old.refresh},
                allow_redirects=False,
            )
            print("Refresh HTTP:", response.status_code)
            if response.status_code != 200:
                raise LoginRequired("Refresh rejected")
            self.tokens = TokenSet.from_response(response.json(), old.client_id,
                                                 self.clock, previous=old.refresh)
            if self.vault is not None:
                self.vault.save(self.tokens)
        except Exception:
            self.clear()
            raise LoginRequired("Refresh failed; sign in again") from None
        print("Refresh successful; token rotated:", self.tokens.refresh != old.refresh)


def mock():
    class Response:
        status_code = 200
        def json(self):
            return {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 300}

    class HTTP:
        calls = 0
        def post(self, url, **kwargs):
            self.calls += 1
            assert url == TOKEN_URL
            assert kwargs["allow_redirects"] is False
            assert kwargs["data"]["client_id"] == "test-client"
            assert kwargs["data"]["refresh_token"] == "old-refresh"
            return Response()

    clock = [100.]
    now = lambda: clock[0]
    http = HTTP()
    tokens = TokenSet.from_response({"access_token": "old-access", "refresh_token": "old-refresh",
                                     "expires_in": 120}, "test-client", now)
    manager = SessionManager(http, tokens, now)
    assert manager.access_token() == "old-access" and http.calls == 0
    clock[0] = 195.
    assert manager.access_token() == "new-access" and http.calls == 1
    assert manager.tokens.refresh == "new-refresh"
    assert manager.access_token() == "new-access" and http.calls == 1
    assert "new-access" not in repr(manager.tokens) and "new-refresh" not in repr(manager.tokens)
    assert observed_client("grant_type=authorization_code&client_id=test-client") == "test-client"
    assert observed_client("grant_type=refresh_token&client_id=test-client") is None
    assert observed_client("grant_type=authorization_code&client_id=a&client_id=b") is None

    class Reject:
        def post(self, *args, **kwargs):
            raise TimeoutError()

    manager.http = Reject()
    try:
        manager.refresh()
    except LoginRequired:
        assert manager.tokens is None
    else:
        raise AssertionError("Ambiguous refresh did not invalidate session")
    assert TokenSet.from_response({"access_token":"a", "expires_in":60},
                                  "c", now, previous="r").refresh == "r"
    print("PASS: expiry, automatic refresh, rotation, client binding and fail-closed behavior")


def command_loop(manager, read_only_probe):
    from fpl_client import FPLClient, APIError, show_dashboard
    import json
    client = FPLClient(manager)
    manager.status()
    read_only_probe(manager.http, manager.access_token())
    print("Commands: dashboard, history, transfers, team, status, refresh, quit")
    print("Encrypted refresh grant retained on exit." if manager.vault
          else "Refresh may rotate the token. No session survives process exit.")
    while True:
        try:
            command = input("session> ").strip().lower()
        except EOFError:
            break
        if command in ("quit", "exit"):
            break
        if command == "status":
            manager.status()
        elif command == "team":
            read_only_probe(manager.http, manager.access_token())
        elif command in ("dashboard", "history", "transfers"):
            try:
                if command == "dashboard":
                    show_dashboard(client.dashboard())
                else:
                    print(json.dumps(getattr(client, command)(), indent=2, ensure_ascii=False))
            except APIError as exc:
                print(str(exc))
        elif command == "refresh":
            if not manager.tokens or not manager.tokens.refresh or not manager.tokens.client_id:
                print("Refresh unavailable.")
                continue
            if input("Refresh may rotate the token. Type YES: ") != "YES":
                print("Cancelled.")
                continue
            manager.refresh()
            read_only_probe(manager.http, manager.access_token())
        else:
            print("Commands: dashboard, history, transfers, team, status, refresh, quit")


def interactive(http, payload, client_id, read_only_probe, vault=None):
    manager = SessionManager(http, TokenSet.from_response(payload, client_id), vault=vault)
    payload.clear()
    try:
        if vault is not None:
            read_only_probe(http, manager.access_token())
            vault.save(manager.tokens)
            print("Encrypted refresh grant saved.")
        command_loop(manager, read_only_probe)
    finally:
        manager.clear()


if __name__ == "__main__":
    mock()
