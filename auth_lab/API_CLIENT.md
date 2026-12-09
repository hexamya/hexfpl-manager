# FPL read-only client

The new facade accepts the existing SessionManager, resolves the authenticated entry through /me/, and reads only that entry. Dashboard joins my-team with public bootstrap-static and entry profile. History and transfers use public entry endpoints. Bootstrap data is cached in process for five minutes; private picks are fetched fresh. Prices use integer tenths of £1m. Missing values remain null. Remaining free transfers is an estimate from limit minus made, not a verified chip-specific rule. Transfer tariff is not committed hit cost.

Commands in the existing private terminal:

    python auth_lab/fpl_client.py
    python auth_lab/persistent_session.py resume

At session>: dashboard, history, transfers, quit. Dashboard renders text; history/transfers return selected JSON fields. No email, access or refresh tokens in the output. Team name and squad are personal data, so do not share output unless desired.

Reference for endpoint shapes (not copied code):
- https://github.com/anubabajide/fpl-mcp/blob/main/fpl_mcp/client.py
- https://github.com/lewis-king/fpl-mcp-server/blob/main/tests/test_manager_snapshot.py

Synthetic tests only at implementation time. Live profile, history, and transfer payloads have not yet been validated for this client. No changes to lineups, chips or transfers.
