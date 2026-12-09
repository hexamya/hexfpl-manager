# Optional interactive browser experiment

The automated experiment detected a possible additional security prompt after reaching the account host. This could also be a broad text-selector false positive. Do not retry headless login repeatedly or try to bypass the provider's controls.

On a trusted graphical desktop, run the existing Playwright installation steps and then:

    python auth_lab/browser_login.py manual

Only the official browser handles user input, consent and any verification. The lab does not collect passwords or submit forms in this mode. It observes the successful official token response and makes the same read-only API probe. Close the browser if access is denied. No persistence or retries.

Optional Codespaces desktop: create a separate codespace using the "HexFPL Manager - Optional graphical desktop" devcontainer configuration. The official desktop-lite feature forwards port 6080. Verify that the port is Private in VS Code Ports before opening it; never expose VNC publicly. The feature's default desktop password is documented, not a secret; use a trusted private environment and prefer a local desktop for account credentials. Install Chromium with its dependencies as before, then run the manual command from the Codespace terminal and use the forwarded desktop to interact with the official page. This is optional; the original devcontainer is unchanged. New Codespaces may consume additional quota. Neither the new environment nor live interactive login is verified yet.
