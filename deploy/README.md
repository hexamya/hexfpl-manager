# Personal VPS deployment

This is a single-owner deployment, not a public multi-user service. Obtain provider permission for automated FPL access before deployment. FPL terms: https://fantasy.premierleague.com/help/terms .

## Prerequisites
A trusted Linux VPS with systemd, an unprivileged service account, Python 3.11+ (venv support), Node/npm, Git, DNS hostname and HTTPS reverse proxy. Create a dedicated Telegram bot in BotFather. No browser or Codespaces is required during normal server operation.

Clone the repository under that unprivileged account:

```bash
git clone https://github.com/hexamya/hexfpl-manager.git
cd hexfpl-manager
python3 deploy/setup_personal.py
```

The setup prompts privately for your existing vault passphrase and bot token (no secrets in Git, command arguments or logs), builds the app, runs offline tests, and writes a user systemd unit. Existing private secret files are reused, not overwritten. It does not modify your system proxy or start the service automatically. By default it is read-only; `--lineup-save` opts into lineup saving. Test before opting into further experimental writes.

## Transfer the existing encrypted vault once
If moving the account from Codespaces: stop the existing server and any session CLI first. Make sure no refresh is in progress. Under the VPS service account create the private destination:

```bash
mkdir -p ~/.local/share/hexfpl-manager
chmod 700 ~/.local/share/hexfpl-manager
```

From the old Codespace, use authenticated SSH (verify the host key) to send **only the encrypted session.enc** directly to the new server. Do not send the vault passphrase together with the file or through chat. Do not overwrite an existing destination vault; inspect it first. Example for a new destination:

```bash
scp -p ~/.local/share/hexfpl-manager/session.enc USER@HOST:~/.local/share/hexfpl-manager/session.enc
```

On the new host verify ownership and `chmod 600 ~/.local/share/hexfpl-manager/session.enc`. The old process must remain stopped; never reuse its obsolete grant after the first refresh on the VPS. Once the new session works, securely remove the obsolete old local vault. Do not move a raw token or session cookie.

## Run permanently
Set up TLS and login rate limits in your existing reverse proxy. Keep 8000 bound only to loopback. The setup prints a minimal Caddy example, not a full hardened proxy configuration. Do not enable request-body logging. Then:

```bash
systemctl --user daemon-reload
systemctl --user enable --now hexfpl-manager.service
sudo loginctl enable-linger "$(whoami)"
systemctl --user status hexfpl-manager.service
```

Set your BotFather menu button to the HTTPS URL. Open the Mini App from your allowed Telegram account. No manual dashboard key, password, terminal or Codespace needed during routine use. Local vault passphrase storage on the same host trades some at-rest protection for automatic restart; use a trusted service account and OS secret storage.

If session is revoked or expires, the Mini App displays the recovery screen. A direct registered OAuth callback has not been established, so first-time FPL account linking from Telegram remains unavailable. Stop the service before restoring the vault; never collect user credentials in the Mini App.

```bash
systemctl --user stop hexfpl-manager.service
# Restore only an authorized existing vault through an approved provider flow.
systemctl --user start hexfpl-manager.service
```

This deployment installer has not been run on your actual VPS. Telegram webview and proxy compatibility require live testing.
