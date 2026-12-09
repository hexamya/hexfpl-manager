# Authentication research findings — 2026-12-09

## Observed in Codespaces
- PR #135 authorize: HTTP 200; DaVinci start: HTTP 200 without the expected interactionToken. No credentials submitted.
- pi.flow authorize: HTTP 200 JSON with id, interactionId and _links.next.
- Next capability: customHTMLTemplate; category CUSTOM_HTML; a single TEXT field named protectsdk. The standard-form probe stopped without credentials.
- The initial screen is consistent with PingOne Signals (Protect) SDK integration. The exact purpose of this particular field and the subsequent FPL policy are not verified.

## Decision
Do not submit fabricated SDK signals, skip the risk step or repeatedly attempt a guessed login. Keep the probes as research evidence. Use the official FPL sign-in in a supported browser for personal use. For an integrated browser-assisted OAuth client, first verify provider support for a registered client and callback URI; do not assume the FPL SPA client permits arbitrary redirects. The direct credential experiment remains unverified; browser-assisted session refresh has since succeeded.

## References
- https://github.com/amosbastian/fpl/pull/135
- https://github.com/rishijatia/fantasy-pl-mcp/issues/21
- https://docs.pingidentity.com/pingone/threat_protection_using_pingone_protect/p1_protect_signals_sdk.html
- https://docs.pingidentity.com/pingone/threat_protection_using_pingone_protect/p1_protect_best_practices.html
- https://developer.pingidentity.com/pingone-api/auth/davinci-flow-executions/pingone-initiated-flows/json-responses/index.html

## Milestone: successful interactive login (2026-12-09)
User-reported Codespaces run after the desktop build fix: official token response observed; GET /me/ HTTP 200; authenticated entry present; GET /my-team/ HTTP 200; 15 picks; PASS. This validates browser-assisted sign-in and read-only access for that run, not direct credential login. No account identifiers or tokens recorded.


## Milestone: live refresh (2026-12-09)
User-reported session run: initial access lifetime 3599 seconds; refresh token and original client ID present. Explicit live refresh returned HTTP 200 with rotation; /me/ and /my-team/ returned HTTP 200 and 15 picks after refresh. No token values recorded. Refresh lifetime remains unverified.

## Milestone: persistent session recovery (2026-12-09)
User confirmed the persistent session test succeeded. Detailed terminal output was not supplied; no independent audit or test across different Codespaces was performed.

## Milestone: live dashboard (2026-12-09)
User-reported dashboard displayed a complete 15-player squad, captaincy, prices, bank, squad value, rank, points, transfer state and chip statuses. History and transfers have not been validated live. No team identifiers or squad contents retained here.

## Milestone: web MVP (2026-12-09)
User confirmed dashboard access through the private graphical Codespace Chromium on loopback. Direct port 8000 forwarding failed; temporary dashboard key resolved UI access. No live mutation attempted.

## Milestone: Pick Team preview (2026-12-09)
User confirmed the draft editor worked. Optional confirmed write implemented from a community API contract; no live write test yet.

## Milestone: Save Team (2026-12-09)
User confirmed the opt-in lineup save worked; exact changes and detailed verification output were not supplied. No squad identifiers retained. Transfer planning added as preview-only; no live transfer submitted.

## Milestone: transfer planner (2026-12-09)
User confirmed the preview worked. Optional zero-estimated-hit transfer submission implemented, pending tests and live verification. No actual transfer attempted by the assistant.

## Release candidate stabilization
Added offline regression runner, API integration tests, single outstanding review across all mutations and process-wide write lockout on ambiguous write outcomes. Real transfers/chips are not used by these tests.
