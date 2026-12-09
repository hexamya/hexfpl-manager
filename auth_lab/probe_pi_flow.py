"""Check whether the documented PingOne pi.flow mode is accepted.

By default inspect one authorization response; optional explicit standard-form login. No challenge bypass.
Does not imply authorization to build a third-party OAuth client.
"""
import argparse
import getpass
import re
import base64
import hashlib
import secrets
import sys
from urllib.parse import urlparse
from lab import guarded_session, read_only_probe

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
    print("Response summarized; no secret values shown.")

def form_details(body):
    form = body.get("form")
    fields = (form.get("components") or {}).get("fields") if isinstance(form, dict) else None
    if not isinstance(fields, list):
        print("Standard form fields: not present")
        return None
    safe_types = {"TEXT", "EMAIL", "PASSWORD", "SUBMIT_BUTTON", "FLOW_BUTTON",
                  "CHECKBOX", "OTP", "CAPTCHA", "HIDDEN"}
    safe_keys = {"username", "email", "password", "SIGNON", "REGISTER", "TROUBLE",
                 "NEXT", "CONTINUE", "otp", "passcode", "captcha"}
    typed = []
    print("Form category:", form.get("category") if form.get("category") in ("CUSTOM_HTML", "CUSTOM_FORM", "FORM") else "other")
    for f in fields:
        if not isinstance(f, dict):
            return None
        typ, key = f.get("type"), f.get("key")
        print("  Field:", typ if isinstance(typ, str) and typ in safe_types else "other",
              "/", key if isinstance(key, str) and key in safe_keys else "other")
        # Field names are schema metadata; never print values, labels or scripts.
        if isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}", key):
            print("  Schema key:", key)
        else:
            print("  Schema key: absent or redacted")
        security_words = ("challenge", "captcha", "recaptcha", "arkose", "turnstile",
                          "fingerprint", "device", "risk", "otp", "mfa", "verification")
        metadata = " ".join(str(f.get(k, "")) for k in ("key", "type", "label")).lower()
        if any(word in metadata for word in security_words):
            print("  Security-related field indicator: yes")
        typed.append((typ, key))
    users = [k for t,k in typed if t in ("TEXT", "EMAIL") and k in ("username", "email")]
    passwords = [k for t,k in typed if t == "PASSWORD" and k == "password"]
    submits = [k for t,k in typed if t == "SUBMIT_BUTTON" and k == "SIGNON"]
    other = [(t,k) for t,k in typed if not
             ((t in ("TEXT", "EMAIL") and k in ("username", "email"))
              or (t == "PASSWORD" and k == "password")
              or (t == "SUBMIT_BUTTON" and k == "SIGNON")
              or (t == "FLOW_BUTTON" and k in ("REGISTER", "TROUBLE")))]
    if len(users) == len(passwords) == len(submits) == 1 and not other:
        return users[0]
    return None

def next_target(body):
    links = body.get("_links")
    next_link = links.get("next") if isinstance(links, dict) else None
    href = next_link.get("href") if isinstance(next_link, dict) else None
    if not isinstance(href, str):
        return None
    p = urlparse(href)
    print("Next target: same account host:", p.hostname == "account.premierleague.com")
    capability = p.path.rsplit("/", 1)[-1]
    allowed = {"customHTMLTemplate", "customForm", "returnSuccessResponseRedirect",
               "customErrorMessage"}
    print("Next capability:", capability if capability in allowed else "other")
    if (p.scheme != "https" or p.netloc != "account.premierleague.com"
            or "/davinci/connections/" not in p.path or "/capabilities/" not in p.path
            or capability not in {"customHTMLTemplate", "customForm"}):
        return None
    return href

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--login", action="store_true", help="Submit only a recognized standard login form")
    args = parser.parse_args()
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with guarded_session() as session:
        response = session.post(AUTHORIZE, data={
            "client_id": CLIENT_ID,
            "redirect_uri": "https://fantasy.premierleague.com/",
            "response_type": "code",
            "response_mode": "pi.flow",
            "scope": "openid profile email offline_access",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }, headers={"X-Requested-With": "ping-sdk", "Accept": "application/json"},
           allow_redirects=False)
        summarize(response)
        if response.status_code != 200:
            return
        try:
            body = response.json()
        except ValueError:
            return
        if not isinstance(body, dict):
            return
        target = next_target(body)
        username_key = form_details(body)
        if not target or not username_key:
            print("Standard login form not confirmed; stop without credentials.")
            return
        if not args.login:
            print("Standard login form confirmed; --login enables one interactive submission.")
            return
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive terminal required")
        if any(k in body for k in ("challenge", "challengeStatus", "error")):
            print("Additional security or error indicator; stop.")
            return
        if not isinstance(body.get("id"), str) or not isinstance(body.get("interactionId"), str):
            raise RuntimeError("Missing flow identifier")
        email = getpass.getpass("Your FPL email (hidden): ")
        password = getpass.getpass("Your FPL password (hidden): ")
        if not email or not password:
            raise RuntimeError("Empty credentials")
        headers = {"X-Requested-With": "ping-sdk", "Accept": "application/json",
                   "interactionId": body["interactionId"]}
        if isinstance(body.get("interactionToken"), str):
            headers["interactionToken"] = body["interactionToken"]
        result = session.post(target, headers=headers, json={
            "id": body["id"], "interactionId": body["interactionId"],
            "eventName": "continue", "parameters": {"eventType": "submit",
            "data": {"actionKey": "SIGNON", "formData": {username_key: email, "password": password}}},
        }, allow_redirects=False)
        del email, password
        print("Login submission:")
        summarize(result)
        if result.status_code != 200:
            return
        try:
            completed = result.json()
        except ValueError:
            return
        if not isinstance(completed, dict):
            return
        auth = completed.get("authorizeResponse")
        if not isinstance(auth, dict) or completed.get("status") != "COMPLETED":
            print("Authorization not completed; stop without further actions.")
            return
        if auth.get("state") != state:
            print("OAuth state not verified; stop.")
            return
        code = auth.get("code")
        if not isinstance(code, str) or not code:
            print("No authorization code returned; stop.")
            return
        token_result = session.post("https://account.premierleague.com/as/token",
            data={"grant_type": "authorization_code", "client_id": CLIENT_ID,
                  "redirect_uri": "https://fantasy.premierleague.com/",
                  "code": code, "code_verifier": verifier}, allow_redirects=False)
        print("Token exchange HTTP:", token_result.status_code)
        if token_result.status_code != 200:
            return
        token = token_result.json().get("access_token")
        if not isinstance(token, str) or not token:
            print("No access token returned; stop.")
            return
        read_only_probe(session, token)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
