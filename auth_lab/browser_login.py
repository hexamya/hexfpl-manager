"""Single-account browser login experiment; no stealth or challenge bypass.

Uses the official FPL web login and a normal Playwright browser.
Credentials and the resulting access token remain in memory only.
"""
import argparse
import asyncio
import getpass
import sys
from urllib.parse import urlsplit

from lab import guarded_session, read_only_probe

FPL = "https://fantasy.premierleague.com/"
ACCOUNT = "account.premierleague.com"

def official(url, host, path=None):
    u = urlsplit(url)
    return (u.scheme == "https" and u.netloc == host
            and (path is None or u.path == path))

async def visible(page, selectors):
    for selector in selectors:
        locator = page.locator(selector).first
        if await locator.is_visible():
            return locator
    return None

async def wait_visible(page, selectors, seconds=45):
    for _ in range(seconds * 2):
        match = await visible(page, selectors)
        if match is not None:
            return match
        await asyncio.sleep(0.5)
    return None

async def security_prompt(page):
    return await visible(page, (
        'input[autocomplete="one-time-code"]',
        'input[name="otp"]', 'input[name="captcha"]',
        'iframe[title*="captcha" i]',
        'text=/too many attempts|account has been locked|verify your identity/i',
    ))

async def login(headed=False):
    from playwright.async_api import async_playwright
    if not sys.stdin.isatty():
        raise RuntimeError("Interactive terminal required")
    token_ready = asyncio.Event()
    result = {}

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=not headed)
        try:
            context = await browser.new_context()
            page = await context.new_page()

            async def observe(response):
                if (not official(response.url, ACCOUNT, "/as/token")
                        or response.request.method != "POST"
                        or response.status != 200):
                    return
                try:
                    payload = await response.json()
                    token = payload.get("access_token")
                    if isinstance(token, str) and token:
                        result["access_token"] = token
                        token_ready.set()
                except Exception:
                    pass

            page.on("response", observe)
            print("1. Loading official game sign-in entry point", flush=True)
            await page.goto(FPL, wait_until="domcontentloaded", timeout=45000)
            button = await wait_visible(page, (
                'button:has-text("Log in")', 'a:has-text("Log in")',
                'button:has-text("Sign in")', 'a:has-text("Sign in")',
                '[data-cy="login"]',
            ), 30)
            if button is None:
                print("STOP: game login link was not available.")
                return False
            print("2. Opening official account sign-in", flush=True)
            await button.click(timeout=10000)
            for _ in range(90):
                if official(page.url, ACCOUNT):
                    break
                await asyncio.sleep(0.5)
            else:
                print("STOP: account sign-in host not reached.")
                return False

            user = None
            password_field = None
            for _ in range(90):
                if not official(page.url, ACCOUNT):
                    print("STOP: unexpected sign-in host.")
                    return False
                if await security_prompt(page):
                    print("STOP: additional security prompt. Complete it in the official browser.")
                    return False
                user = await visible(page, (
                    'input[name="username"]', 'input[name="email"]', 'input[type="email"]',
                ))
                password_field = await visible(page, ('input[type="password"]',))
                if user is not None and password_field is not None:
                    break
                await asyncio.sleep(0.5)
            else:
                print("STOP: standard email/password form not available.")
                return False

            print("3. Official login form reached", flush=True)
            email = getpass.getpass("Your FPL email (hidden): ")
            password = getpass.getpass("Your FPL password (hidden): ")
            if not email or not password:
                return False
            if not official(page.url, ACCOUNT) or await security_prompt(page):
                print("STOP: login screen changed.")
                return False
            await user.fill(email)
            await password_field.fill(password)
            del email, password
            submit = await visible(page, (
                '#btnSignIn', 'button[data-skbuttonvalue="SIGNON"]',
                'button:has-text("Sign in")', 'button:has-text("Log in")',
                'input[type="submit"]',
            ))
            if submit is None or not official(page.url, ACCOUNT):
                print("STOP: recognized sign-in button not available.")
                return False
            if await security_prompt(page):
                print("STOP: additional security prompt.")
                return False
            print("4. Submitting once through official form", flush=True)
            await submit.click(timeout=15000)
            for _ in range(120):
                if token_ready.is_set():
                    break
                if await security_prompt(page):
                    print("STOP: additional security prompt; no retry.")
                    return False
                if await visible(page, ('text=/invalid username|invalid password|incorrect password/i',)):
                    print("STOP: login rejected; no retry.")
                    return False
                await asyncio.sleep(0.5)
            else:
                print("STOP: official session did not return a token.")
                return False
            print("5. Official token response observed", flush=True)
            with guarded_session() as session:
                read_only_probe(session, result.pop("access_token"))
            return True
        finally:
            result.clear()
            await browser.close()

def mock():
    assert official("https://account.premierleague.com/as/token", ACCOUNT, "/as/token")
    assert not official("https://account.premierleague.com.evil.invalid/as/token", ACCOUNT, "/as/token")
    assert not official("http://account.premierleague.com/as/token", ACCOUNT, "/as/token")
    assert not official("https://account.premierleague.com/as/authorize", ACCOUNT, "/as/token")
    print("PASS: strict official origin and token endpoint checks")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["mock", "login"])
    parser.add_argument("--headed", action="store_true", help="Visible browser on a local graphical desktop")
    args = parser.parse_args()
    try:
        if args.command == "mock":
            mock()
        elif not asyncio.run(login(args.headed)):
            sys.exit(1)
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
