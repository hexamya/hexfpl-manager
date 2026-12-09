# HexFPL web MVP (private; preview by default)

Close any existing session prompt with quit before starting. In the same Codespace:

    python -m pip install -r auth_lab/requirements-web.txt
    npm --prefix web install
    npm --prefix web run build
    python auth_lab/web_server.py --mock
    python auth_lab/web_server.py

Node.js/npm must be available. The server asks for the existing encrypted vault passphrase in the terminal, refreshes once, and prints a temporary dashboard access key. Open port 8000 in VS Code Ports with visibility **Private**. Open the forwarded page and enter only the temporary dashboard key there. Never share the key or enter the FPL password or vault passphrase in the web form.

The single process holds the existing vault lock, serves the compiled React app and serializes read-only requests to avoid concurrent refresh. All API routes require the temporary key. No external image or JavaScript CDN; no credentials in browser storage. Stop with Ctrl+C. Do not make the port public or run multiple workers. This is not production-grade authentication or a multi-user service. Lineup, transfer and chip writes require explicit opt-in. No public deployment is supported.

The squad dashboard succeeded in the user's real terminal. History and transfers are still unverified live. The user confirmed the web dashboard worked through the private noVNC desktop and loopback address. Direct forwarding of port 8000 failed.

## Pick Team preview

Run `python auth_lab/lineup.py`, `python auth_lab/web_server.py --mock`, rebuild with `npm --prefix web run build`, and restart the server. Open Pick Team, select two players to swap, use bench arrows and choose captain and vice. Review lineup rereads the current squad and validates formation, stale draft, bench and captaincy. Preview mode does not save the team or change chips. Rules: https://fantasy.premierleague.com/help/faqs. User confirmed the preview worked.

## Optional Save Team

Run `python auth_lab/lineup_save.py` and `python auth_lab/web_server.py --mock`, rebuild the frontend, then start `python auth_lab/web_server.py --enable-lineup-save`. Review a changed lineup, check the explicit confirmation checkbox, and click Save Team. The review ticket expires after 120 seconds and is single-use. A fresh account/squad/deadline/chip check runs before the single POST. Saves are blocked for unknown or active chip states and within 60 seconds of deadline. A fresh GET checks starters, captaincy, bench priority and chip state before reporting success. If uncertain, refresh/check the official site, not a blind retry. The unofficial write contract is based on https://github.com/anubabajide/fpl-mcp/blob/main/fpl_mcp/client.py; live write compatibility and permission to use the endpoint are not independently verified. No actual write has been attempted by the assistant. Use only your own account and only if permitted by provider terms. Normal startup remains preview-only.

## Transfer Manager preview

Run `python auth_lab/transfer_plan.py`, `python auth_lab/web_server.py --mock`, rebuild with `npm --prefix web run build`, and restart. Open Transfers (past moves are now Transfer History). Select outgoing players and replacements, filter by club, name and price, sort by points, price or form. Review validates current squad and bank, incoming prices, positions, club cap and duplicates; hits are additional estimates for ordinary chip state only. Deadline is informational in preview. No actual transfer POST or activation of chips. The prior lineup save was confirmed by the user; detailed live logs were not supplied. Transfer preview tests and live validation are pending.

## Optional real transfers

User confirmed transfer preview. Run `python auth_lab/transfer_save.py` and `python auth_lab/web_server.py --mock`, rebuild, and restart with `python auth_lab/web_server.py --enable-lineup-save --enable-transfer-save`. Review again, confirm the exact quote and press Confirm Transfers only if actually wanted. By default only zero-estimated-hit ordinary transfers with status `cost` and no active/unknown chips are enabled. The separate flag `--enable-paid-transfers` permits paid transfers, with exact estimated extra-hit acknowledgement and fresh preflight. Ordinary transfer flow does not change chips. A single-use ticket expires after 120 seconds. Fresh preflight rechecks the account, deadline, chip state, squad, prices and budget; submit once using the community contract described at https://github.com/anubabajide/fpl-mcp/blob/main/fpl_mcp/client.py and server.py. Fresh read-back verifies squad IDs, bank and transfer count. No automatic retry; ambiguous outcomes require checking the official team. There is no atomic upstream compare-and-set or guaranteed maximum cost, so do not edit the same team concurrently and avoid deadlines. Live transfer compatibility and authorization under provider terms remain unverified. No real transfer performed by the assistant.

## Paid transfers and deadline

Start with `python auth_lab/web_server.py --enable-lineup-save --enable-transfer-save --enable-paid-transfers` only if you want paid transfers enabled. Review shows existing, additional and total estimated gameweek hit. The confirmation is tied to the reviewed hit and one-use ticket; changed state or prices block submission. The official service has no verified atomic maximum-hit guard, so cost remains an estimate, not a guarantee. Verify squad, bank and transfer metadata after submission. The countdown is shown in Squad, Pick Team and Transfers using the next-event UTC deadline; refresh when it passes. Paid transfers and deadline UI require live validation; do not spend points just to test.

## Experimental chip activation

Run `python auth_lab/chip_save.py`, then the web mock and rebuild. Add `--enable-chip-save` to the server command. Pick Team offers available Triple Captain and Bench Boost; Transfers offers available Wildcard and Free Hit. Reviews are bound to the exact chip instance and gameweek, and a separate confirmation is required. Transfer chips are restricted to gameweeks without previous transfers, and the current available budget; more complex rebudgeting, further changes while active, and cancellation are not supported. Verify the current chip and squad after one submission. No retry on ambiguity. Community write contract: https://github.com/anubabajide/fpl-mcp/blob/main/fpl_mcp/server.py ; rules: https://fantasy.premierleague.com/help/faqs . No chip has been activated in a real account by the assistant. Synthetic tests and live compatibility still need validation. Do not spend a real chip merely to test.

Ordinary transfer hit estimates use four points per additional non-free transfer according to the 2026/27 official guide (https://www.premierleague.com/en/news/2174907). The raw my-team transfers.cost is retained separately because community schemas disagree on its interpretation. No estimate for unknown/non-ordinary status.

## Active team-chip editing and cancellation

With `--enable-lineup-save --enable-chip-save`, Pick Team preserves an explicitly identified active Triple Captain or Bench Boost by passing that chip code on the lineup write. An explicit cancellation checkbox sends null instead, only after review. A fresh GET must show the exact chip instance returned to available and no chip active. Evidence: https://github.com/MoayadAbbara/FPL-MCP/blob/main/docs/FINDINGS.md reports a real TC activation and cancellation; BB uses the same team-chip path but is not independently live verified. Preserving an active chip via the same code is an inference, also unverified live. Wildcard and Free Hit active-state lineup and transfers remain blocked pending contract evidence. No real account mutation in these development steps.

## Experimental active Wildcard / Free Hit editing

`--enable-active-transfer-chips` (requires `--enable-chip-save`, plus ordinary lineup/transfer write flags) allows lineup changes and further transfers only when the private API reports exactly one active, non-pending transfer chip for the next gameweek and `transfers.status=unlimited`. The exact code, instance and live quote are checked before and after submission. Further transfers send `chip:null` rather than reactivating the chip, and lineup updates send `chip:null` because the transfer chip is not a team chip. This is an inferred contract, not a verified live request. See https://github.com/DanielTomaro13/sportsdata-mcp/blob/main/documentation/FPL.md and https://fantasy.premierleague.com/help/faqs . Confirmed WC/FH cannot be cancelled. Ambiguous, pending, unsupported or merely played statuses remain blocked; use the official site. No concurrent editing; no retries after an uncertain write. Free Hit budget reconstruction and activation after earlier transfers remain unsupported. Mock tests added, live testing pending.

## Release candidate regression checks

Run `python auth_lab/run_checks.py` (offline) and `npm --prefix web run build`. Only one outstanding review is permitted across all write features. A write consumes outstanding reviews, and an uncertain write latches the server into read-only mode until restart. Check the official team before restarting. The integration suite uses synthetic data, not the real FPL API. GitHub Actions runs these checks on pushes and pull requests. A green CI is not proof of live chip compatibility.
