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

A failed or ambiguous refresh discards the local session rather than retrying a potentially rotated token. Persistent encrypted storage is intentionally deferred until the live refresh behavior is confirmed. No secrets are written to disk or printed by this lab. Use only your own authorized account and a trusted private desktop. No security verification is bypassed. The mock test and live refresh must still be run.
