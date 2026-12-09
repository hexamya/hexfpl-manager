# Standard browser login experiment

Reference: [Lewis King, auth.py](https://github.com/lewis-king/fpl-mcp-server/blob/de0094f6a30feb5efb2a1c6ae32653d016d57d4b/src/fpl_server/auth.py).
This is an independent minimal reproduction of the ordinary browser-login architecture, not a copy of its source. It does not skip Protect, spoof browser identity, disable security checks or intercept the registered callback.

In Codespaces:
```sh
python -m pip install -r auth_lab/requirements-browser.txt
python -m playwright install --with-deps chromium
python auth_lab/browser_login.py mock
python auth_lab/browser_login.py login
```

Use your own authorized account. The credentials prompt appears only after the official account page has presented a standard login form. No passwords or tokens are logged or written to disk. One submission only. If a security prompt appears or login is rejected, stop; don't retry repeatedly or attempt to bypass the check. Prefer a trusted local environment for secrets. On a graphical desktop, add `--headed` to open a visible browser.

If the official app cannot load in the Codespace, or cannot complete the callback, this experiment can fail. It does not establish a fully independent auth integration or a registered third-party client. It only tests read-only authenticated access after an ordinary official login. No live result has been obtained yet.
