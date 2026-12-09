# HexFPL Manager

Experimental foundation for an unofficial Fantasy Premier League companion app. Phase 1 investigates authentication and read-only access to a user's squad. No production login service is implemented. Optional confirmed lineup writes are experimental.

[Open in Codespaces](https://codespaces.new/hexamya/hexfpl-manager)

## Phase 1: authentication experiments

Interactive browser login and live refresh with rotation have succeeded in user-reported Codespaces runs. Direct credential login remains unverified.

| Experiment | Reference | Purpose |
|---|---|---|
| Login and PKCE | [amosbastian/fpl #135](https://github.com/amosbastian/fpl/pull/135) | Reproduce the proposed initial authentication flow |
| Refresh grant | [fantasy-pl-mcp](https://github.com/rishijatia/fantasy-pl-mcp/tree/fdaef005143347455fc500cb1f934d451f95251a) | Explore token exchange, expiration and rotation |

## Codespaces quickstart

Python 3.12 and requests are configured by the devcontainer. Start a new Codespace on main and run:

```bash
python auth_lab/lab.py prepare
python auth_lab/lab.py audit
python auth_lab/lab.py mock
python auth_lab/refresh_probe.py mock
```

The prepare command downloads pinned upstream source. Audit and mock use no account data. Mock results are not evidence of live compatibility.

Optional read-only live probes are described in [auth_lab/README.md](auth_lab/README.md). Use only your own authorized account. Prefer a local or trusted private environment for secrets; never commit them or paste them into chat. The refresh experiment may rotate a token and discard its replacement, requiring login again.

## Roadmap

- [x] Verify interactive browser sign-in and read-only squad access.
- [x] Verify live refresh and rotation.
- [x] Verify persistent session recovery (user-reported).
- [ ] Validate direct login against the current FPL service.
- [ ] Verify approved third-party authorization options and relevant terms.
- [x] Validate live squad dashboard.
- [ ] Validate live history and transfer endpoints.
- [x] Verify React squad dashboard in Codespaces (user-reported).
- [x] Validate Pick Team draft and preview (user-reported).
- [x] Validate opt-in lineup save (user-reported).
- [x] Validate transfer planner and server-side preview (user-reported).
- [ ] Validate opt-in free-transfer submission live.
- [ ] Validate opt-in paid transfers and gameweek countdown.
- [ ] Validate opt-in chip activation (all four chips) live.
- [ ] Validate preserving and cancelling active TC/BB live.
- [ ] Validate experimental active WC/FH lineup and transfer writes live.
- [ ] Design fixture views.
- [ ] Investigate permitted team-management operations.

FPL is not officially affiliated with this project. See LICENSE for this project's code; referenced upstream projects retain their respective licenses.

## Session experiment

See [session lab](auth_lab/SESSION.md) for the in-memory and optional encrypted persistent session experiments.

## Read-only API client

Run `python auth_lab/fpl_client.py` for the synthetic test. Resume the saved session and enter `dashboard`, `history`, or `transfers`. See [API client notes](auth_lab/API_CLIENT.md). No team mutation.

## Web MVP

Private, single-user FastAPI + React dashboard. Follow [web setup](auth_lab/WEB.md). Preview by default; optional confirmed lineup save.

## Offline checks

Run `python auth_lab/run_checks.py` and `npm --prefix web run build`. The 0.1.0 release candidate remains experimental until regression checks and live validation are complete. See the Actions tab for results.

## Telegram Mini App prototype
Owner-only automatic Telegram login with the existing FPL vault. See [setup and limitations](auth_lab/TELEGRAM.md). Seamless first-time FPL linking requires an approved OAuth callback and remains unimplemented.

If the FPL vault is missing or refresh fails, Telegram mode can show a connection-recovery screen instead of crashing. Direct FPL linking is not implemented; provider permission and registered OAuth callback are prerequisites.

## Personal VPS deployment
Prepare an owner-only Telegram Mini App with `python3 deploy/setup_personal.py`. See [deployment and encrypted vault migration](deploy/README.md). No Codespace needed during routine use; provider-approved account access remains a prerequisite.

## Android authentication lab
Native browser-first prototype with a disabled-until-approved AppAuth connection flow. [Android build and limitations](android/README.md). Browser sign-in is not native account linking.
