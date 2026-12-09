# FPL Auth PR #135 – isolated Codespaces experiment

Upstream: https://github.com/amosbastian/fpl/pull/135
Pinned head: `b1a4d17573f480841b50e6b35169bf6008aee114`

This standalone repository does not integrate authentication into the MCP server. The lab downloads only five pinned source files into the user's cache. It extracts the three authentication methods and URL constants from the PR to avoid importing or installing the legacy package. Tests are not a production implementation.

## Start

Create a Codespace on the main branch (Python 3.12; requests installed by devcontainer). In its terminal:

```sh
python auth_lab/lab.py prepare
python auth_lab/lab.py audit
python auth_lab/lab.py mock
```

Prepare needs access to raw.githubusercontent.com; audit and mock then require no network or credentials. The audit lists missing token arguments, mismatched HTTP clients and the broken warning decorator. The mock executes the actual pinned login method with fake responses, verifies PKCE and header propagation; it cannot prove current live compatibility.

## Optional live read-only test

Only use your own authorized account, in your private Codespace terminal, after reading the source. Premier League warns against sharing credentials with third-party apps (https://www.premierleague.com/en/about/faq/account-security). Do not paste secrets in chat, shell arguments, repository, or Codespaces secrets. The following prompts hide input and the program never saves or prints credentials, tokens, personal data or raw responses.

```sh
python auth_lab/lab.py live-login
# Or, if you already have an authorized access token:
python auth_lab/lab.py live-token
```

Live login executes the pinned PR methods, using a session restricted to HTTPS on Premier League account/FPL hosts and a 25-second request timeout. No retries, no MFA bypass. If a challenge or failure occurs, stop. The probe only reads /me/ and /my-team/{entry}/ and prints HTTP statuses and squad count. No transfers, substitutions or captain changes. A 200 must also contain the expected authenticated data.

Do not use this as customer authentication. The original PR hardcodes private flow identifiers, does not validate callback state adequately and does not implement refresh or MFA. Verify official authorization options and terms before production. Keep credentials out of the backend whenever possible.

No results from the live Premier League service are claimed until the interactive test is performed. Close/stop the Codespace when done to avoid consuming quota.

## Refresh-token experiment

Independently implemented using the refresh-grant behavior documented in [fantasy-pl-mcp auth_manager.py](https://github.com/rishijatia/fantasy-pl-mcp/blob/fdaef005143347455fc500cb1f934d451f95251a/src/fpl_mcp/fpl/auth_manager.py). Run `python auth_lab/refresh_probe.py mock` first. Optional `python auth_lab/refresh_probe.py live` asks for an authorized refresh token interactively and warns that the exchange may rotate it. No replacement is persisted. This is a deliberately ephemeral, single-account, read-only test; not a production token lifecycle manager. The two upstream approaches use different client IDs, so do not assume their tokens are interchangeable.
