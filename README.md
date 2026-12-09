# HexFPL Manager

Experimental foundation for an unofficial Fantasy Premier League companion app. Phase 1 investigates authentication and read-only access to a user's squad. No production login service or team mutation is implemented.

[Open in Codespaces](https://codespaces.new/hexamya/hexfpl-manager)

## Phase 1: authentication experiments

The initial direct login and refresh experiments remain unverified against the live service. Interactive browser login has succeeded in a user-reported Codespaces run.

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
- [ ] Verify live refresh and secure persistent session storage.
- [ ] Validate direct login against the current FPL service.
- [ ] Verify approved third-party authorization options and relevant terms.
- [ ] Build a secure, testable auth and API client.
- [ ] Design squad and fixture views.
- [ ] Investigate permitted team-management operations.

FPL is not officially affiliated with this project. See LICENSE for this project's code; referenced upstream projects retain their respective licenses.

## Session experiment

See [session lab](auth_lab/SESSION.md) for the in-memory session and refresh test. No account secrets are persisted.
