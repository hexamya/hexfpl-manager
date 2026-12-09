"""Check whether the documented PingOne pi.flow mode is accepted.

One authorization request, no credentials, no redirects, no challenge handling.
Does not imply authorization to build a third-party OAuth client.
"""
import base64
import hashlib
import secrets
import sys
from urllib.parse import urlparse
from lab import guarded_session

AUTHORIZE = "https://account.premierleague.com/as/authorize"
CLIENT_ID = "bfcbaf69-aade-4c1b-8f00-c1cb8a193030"
SAFE_ERRORS = {"invalid_request", "unsupported_response_mode", "unsupported_response_type",
               "invalid_client", "unauthorized_client", "access_denied", "invalid_scope",
               "interaction_required", "login_required", "server_error", "temporarily_unavailable"}

def summarize(response):
    print("HTTP:", response.status_code)
    print("Redirect offered:", bool(response.headers.get("Location")))
    try:
        body = response.json()
    except ValueError:
        print("JSON object: False")
        print("Result: documented JSON mode not confirmed; use official browser login.")
        return
    if not isinstance(body, dict):
        print("JSON object: False")
        return
    print("JSON object: True")
    known = {"id", "interactionId", "interactionToken", "screen", "_links", "status",
             "error", "error_description", "code", "authorizeResponse", "flowResponse"}
    print("Known fields:", ", ".join(sorted(known.intersection(body))) or "(none)")
    error = body.get("error")
    if isinstance(error, str) and error in SAFE_ERRORS:
        print("OAuth error:", error)
    links = body.get("_links")
    print("Next link present:", isinstance(links, dict) and bool(links.get("next")))
    if response.status_code == 200 and any(k in body for k in ("interactionId", "screen", "flowResponse")):
        print("Result: flow response observed; credential submission is not validated.")
    else:
        print("Result: pi.flow support not confirmed.")
    print("Stopped before any credential submission or challenge interaction.")

def main():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with guarded_session() as session:
        response = session.post(AUTHORIZE, data={
            "client_id": CLIENT_ID,
            "redirect_uri": "https://fantasy.premierleague.com/",
            "response_type": "code",
            "response_mode": "pi.flow",
            "scope": "openid profile email offline_access",
            "state": secrets.token_urlsafe(32),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }, headers={"X-Requested-With": "ping-sdk", "Accept": "application/json"},
           allow_redirects=False)
        summarize(response)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
