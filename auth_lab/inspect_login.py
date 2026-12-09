"""Inspect the initial DaVinci screen without credentials or response dumps."""
import base64
import hashlib
import re
import secrets
import sys
import uuid
from html.parser import HTMLParser
from lab import extracted, guarded_session

CLIENT_ID = "bfcbaf69-aade-4c1b-8f00-c1cb8a193030"

class FormInspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.username = False
        self.password = False
        self.challenge = False
        self.polling = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "").lower() for k, v in attrs}
        if tag == "input":
            self.username |= a.get("type") == "email" or a.get("name") in {"username", "email", "login"}
            self.password |= a.get("type") == "password"
            self.challenge |= a.get("autocomplete") == "one-time-code" or a.get("name") in {"otp", "passcode", "captcha"}
        self.challenge |= any("captcha" in a.get(k, "") for k in ("id", "class", "src", "name", "data-skcomponent"))
        self.polling |= a.get("data-skcomponent") == "skpolling"

def inspect(body):
    parser = FormInspector()
    fields = set()
    declared_inputs = set()
    challenge_shapes = set()
    def walk(obj, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in {"screen", "form", "formData", "components", "fields", "userViews", "properties", "parameters", "nextEvent", "_links", "next", "html", "htmlTemplate", "pollProps", "challenge", "challengeStatus"}:
                    fields.add(k)
                if k == "challenge":
                    challenge_shapes.add(type(v).__name__)
                    if isinstance(v, dict):
                        if any(x in v for x in ("preferredControlType", "displayName", "enableParameters")):
                            challenge_shapes.add("property-definition")
                        if "value" in v:
                            challenge_shapes.add("value-present")
                if k in {"propertyName", "key", "name"} and isinstance(v, str) and v.lower() in {"username", "email", "password", "otp", "captcha", "passcode", "challenge", "customhtml", "formfieldslist", "customscript", "sktemplate"}:
                    declared_inputs.add(v.lower())
                walk(v, depth + 1)
            typ = obj.get("type")
            if isinstance(typ, str):
                parser.password |= typ.upper() == "PASSWORD"
                parser.challenge |= typ.upper() in {"OTP", "CAPTCHA", "RECAPTCHA"}
            key = obj.get("key")
            if isinstance(key, str):
                parser.username |= key.lower() in {"username", "email"}
        elif isinstance(obj, list):
            for v in obj[:100]:
                walk(v, depth + 1)
        elif isinstance(obj, str) and "<" in obj and ">" in obj:
            parser.feed(obj[:500000])
    walk(body)
    print("Known structural fields:", ", ".join(sorted(fields)) or "(none)")
    print("Username input:", parser.username)
    print("Password input:", parser.password)
    print("Challenge indicator:", parser.challenge or bool(fields & {"challenge", "challengeStatus"}))
    print("Polling indicator:", parser.polling or "pollProps" in fields)
    print("Next link present:", isinstance(body.get("_links"), dict) and "next" in body["_links"])
    print("Screen type:", type(body.get("screen")).__name__)
    screen = body.get("screen")
    if isinstance(screen, dict):
        names = {"properties", "userViews", "html", "htmlTemplate", "form", "type", "name", "components", "fields", "nextEvent", "pollProps", "challenge", "challengeStatus", "screenTemplateName"}
        print("Known screen keys:", ", ".join(sorted(names.intersection(screen))) or "(none)")
    print("Declared known fields:", ", ".join(sorted(declared_inputs)) or "(none)")
    print("Challenge structure:", ", ".join(sorted(challenge_shapes)) or "(none)")
    print("Stopped before submitting credentials.")

def main():
    with guarded_session(trace=True) as session:
        _, urls = extracted(lambda: session)
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        response = session.get(urls["auth"], params={
            "client_id": CLIENT_ID,
            "redirect_uri": "https://fantasy.premierleague.com/",
            "response_type": "code", "scope": "openid profile email offline_access",
            "state": uuid.uuid4().hex, "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        match = re.search(r'"accessToken":"([^"]+)"', response.text)
        if not match:
            raise RuntimeError("Authorization page did not return a flow token")
        started = session.post(urls["start"], headers={
            "Authorization": "Bearer " + match.group(1), "Content-Type": "application/json"
        })
        body = started.json()
        if not isinstance(body, dict):
            raise RuntimeError("Unexpected response")
        inspect(body)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
