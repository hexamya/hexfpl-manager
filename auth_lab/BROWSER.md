# Browser-assisted experiment

`python auth_lab/browser_probe.py mock` validates PKCE and callback state handling.
`python auth_lab/browser_probe.py probe` checks provider discovery, account host and public game API from Codespaces; it sends no credentials.

The experimental `login` command is intentionally only for an explicitly approved OAuth client with the registered loopback callback `http://127.0.0.1:8765/callback`. Run it on a local graphical desktop, not a remote Codespace. The FPL web client's existing redirect URI is on the FPL origin, so it is not suitable for this loopback experiment. No approved third-party client has been identified yet. No interception of the official site's callback, no Protect bypass or password collection.

Research references:
- https://github.com/lewis-king/fpl-mcp-server
- https://github.com/anubabajide/fpl-mcp
- https://www.rfc-editor.org/rfc/rfc8252.html

The browser route may reduce dependence on the game SPA, but cannot remove dependence on the account provider or its security checks.
