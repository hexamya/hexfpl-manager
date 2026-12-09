# Owner-only Telegram Mini App prototype

One Telegram owner, one existing encrypted FPL vault. This is not a multi-user service. Server verifies Telegram signed initData (HMAC-SHA256, five-minute freshness, exact owner ID, replay prevention), issues an in-memory 12-hour UI session and never requires a copied dashboard key. Closing and reopening from Telegram starts a fresh UI session.

## Setup (trusted Linux)
- Build the web app. Create a dedicated bot with BotFather; configure the menu button to your HTTPS deployment. Use an unprivileged service account.
- Store the bot token in a private mode 0600 service-owned file outside Git. Optionally store the existing vault passphrase in a separate private file for unattended startup. This weakens encryption-at-rest if the server is compromised; use trusted OS secret storage.
- Run `python auth_lab/web_server.py --telegram-owner-id YOUR_ID --telegram-bot-token-file /secure/bot-token --vault-passphrase-file /secure/vault-passphrase`. Omit the passphrase-file option for interactive unlock. Start read-only first. Use a single process.
- Reverse proxy HTTPS to loopback:8000; never expose backend directly. Rate-limit session requests and never log bodies or credentials. Test on Telegram before enabling writes.

## Initial FPL linking
No approved FPL OAuth client and external redirect URI have been established. Do not assume the existing FPL web client supports an arbitrary callback. The administrator must first establish the existing vault via the official browser-assisted flow; then refresh rotation is automatic. Revoked or expired grants require re-linking. Seamless initial login from Telegram is not implemented. Multi-user deployment requires independently isolated per-user authorization, vaults, session managers and write reviews.

References: https://core.telegram.org/bots/webapps ; https://github.com/rishijatia/fantasy-pl-mcp/issues/21
