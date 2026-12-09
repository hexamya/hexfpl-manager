# Session milestone and refresh lab

The 2026-12-09 interactive run returned /me/ HTTP 200, /my-team/ HTTP 200 and 15 picks.

In the working private graphical Codespace:

    python auth_lab/session_manager.py
    python auth_lab/browser_login.py session

Complete sign-in in the official browser. The browser closes when the official token response is observed; the session stays in memory in the terminal. It checks whether the response includes a refresh token, lifetime, and the client ID of the original successful authorization-code request. No guessed client IDs or manual token copying.

At the session prompt:
- status: remaining lifetime, presence of refresh and client ID.
- team: read-only probe, automatically refreshes near expiry if available.
- refresh: one explicitly confirmed live refresh and read-only probe. Type YES to acknowledge rotation.
- quit: discards the session.

A failed or ambiguous refresh discards the local session rather than retrying a potentially rotated token. The original in-memory mode does not persist secrets; the optional persistent mode below stores an encrypted refresh grant. Use only your own authorized account and a trusted private desktop. No security verification is bypassed. The in-memory mock and live refresh passed in a user-reported run.

## Persistent session experiment (Linux/Codespaces)

    python -m pip install -r auth_lab/requirements-browser.txt
    python auth_lab/persistent_session.py mock
    python auth_lab/browser_login.py persist

Choose a strong passphrase (at least 12 characters), confirm it, and complete official sign-in. Enter `quit`, then run:

    python auth_lab/persistent_session.py resume

Enter the same passphrase. Resume decrypts the refresh grant and renews it once; no browser is required if accepted. Only the refresh token and original client ID are stored in an AES-256-GCM vault with scrypt-derived key at `~/.local/share/hexfpl-manager/session.enc`, outside the repository. The directory is private (0700), file 0600. A Linux file lock prevents concurrent use. The old vault is removed before each grant; a rejected or ambiguous refresh or crash can require a new login. No password, access token or vault passphrase persists. This protects the file at rest, not a compromised running environment. Prefer a trusted local environment. The session is not portable across new Codespaces unless separately transferred; no transfer is implemented.

`python auth_lab/persistent_session.py forget` deletes the local vault after confirmation, not the provider-side session. No token or passphrase should be shared. The user subsequently confirmed persistent recovery succeeded; detailed logs were not supplied.

The session prompt also supports `dashboard`, `history`, and `transfers`; see API_CLIENT.md.
