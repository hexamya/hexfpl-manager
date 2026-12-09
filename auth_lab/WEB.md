# HexFPL web MVP (private, read only)

Close any existing session prompt with quit before starting. In the same Codespace:

    python -m pip install -r auth_lab/requirements-web.txt
    npm --prefix web install
    npm --prefix web run build
    python auth_lab/web_server.py --mock
    python auth_lab/web_server.py

Node.js/npm must be available. The server asks for the existing encrypted vault passphrase in the terminal, refreshes once, and prints a temporary dashboard access key. Open port 8000 in VS Code Ports with visibility **Private**. Open the forwarded page and enter only the temporary dashboard key there. Never share the key or enter the FPL password or vault passphrase in the web form.

The single process holds the existing vault lock, serves the compiled React app and serializes read-only requests to avoid concurrent refresh. All API routes require the temporary key. No external image or JavaScript CDN; no credentials in browser storage. Stop with Ctrl+C. Do not make the port public or run multiple workers. This is not production-grade authentication or a multi-user service. No transfers, lineup or chip changes. No public deployment is supported.

The squad dashboard succeeded in the user's real terminal. History and transfers are still unverified live. The user confirmed the web dashboard worked through the private noVNC desktop and loopback address. Direct forwarding of port 8000 failed.

## Pick Team preview

Run `python auth_lab/lineup.py`, `python auth_lab/web_server.py --mock`, rebuild with `npm --prefix web run build`, and restart the server. Open Pick Team, select two players to swap, use bench arrows and choose captain and vice. Review lineup rereads the current squad and validates formation, stale draft, bench and captaincy. No real team save or chip change. Rules: https://fantasy.premierleague.com/help/faqs. Test execution and live preview pending.
