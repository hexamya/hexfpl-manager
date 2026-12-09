# Android authentication lab

Experimental native Android APK. No Codespaces, backend server, Telegram bot or password field.

## What works in the default build (subject to device testing)
- Open the official FPL site in Android Custom Tabs, with the installed browser handling credentials, MFA and any risk checks.
- Return to the app by closing the tab or pressing Back. The official site may remain signed in in the browser, depending on provider/browser policies.
- This browser-only mode does **not** link the account to native team management or copy browser credentials.

## Native connection
AppAuth handles the OAuth authorization-code flow with PKCE and redirect validation. The APK has a dedicated callback `io.github.hexamya.hexfpl.authlab:/oauth2redirect`. An approved native client registration for this app and this exact callback is required. The configuration in `app/src/main/assets/approved-oauth.properties` is disabled by default; do not reuse another app's client registration or intercept its callback. Once provider-approved details are available, rebuild with the approved client ID, official authorization/token endpoints and scopes. The prototype keeps renewable OAuth state in Android Keystore-encrypted no-backup storage and never displays tokens. Provider-specific API access, refresh lifetime, and authenticated team management are still unverified. Use provider permission before automated access.

## Test
Open the [Android auth lab APK workflow](https://github.com/hexamya/hexfpl-manager/actions/workflows/android-auth.yml), select a successful run and download the ZIP artifact. Extract app-debug.apk and install on a trusted Android test device. Debug builds are for development only, not distribution. If the APK is not yet built, run the workflow manually. No credentials should be shared with the project or pasted into chat.

Local build: JDK 17, Android SDK 35, Gradle 8.9; run `gradle -p android :app:assembleDebug`. Java was selected for a minimal authentication-only prototype; future UI can use Kotlin/Compose.

References: https://www.metafpl.app/support/ ; https://github.com/openid/AppAuth-Android ; https://www.rfc-editor.org/rfc/rfc8252.html ; https://www.premierleague.com/en/about/faq/account-security .
