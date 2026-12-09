"""Encrypted, single-process refresh-token vault for the Linux auth lab.

Only refresh token and observed OAuth client ID persist; no password or access
token. The passphrase is entered locally and never stored. A crash during
rotation can require sign-in again, but never deliberately reuses an old grant.
"""
import argparse
from contextlib import contextmanager
import getpass
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import tempfile

from session_manager import LoginRequired, SessionManager, TokenSet, command_loop

MAGIC = b"HEXFPL1"
DEFAULT = Path.home() / ".local" / "share" / "hexfpl-manager"
AAD = MAGIC + b":refresh-vault"


class VaultError(RuntimeError):
    pass


class Vault:
    def __init__(self, directory, passphrase):
        self.directory = Path(directory)
        self.file = self.directory / "session.enc"
        self.salt = secrets.token_bytes(16)
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
        self.kdf_type = Scrypt
        self.passphrase = passphrase.encode("utf-8")

    def _key(self, salt):
        return self.kdf_type(salt=salt, length=32, n=2**15, r=8, p=1).derive(self.passphrase)

    def _sync(self):
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    @contextmanager
    def locked(self):
        import fcntl
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = self.directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise VaultError("Vault directory must be private")
        fd = os.open(self.directory / "session.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise VaultError("Unsafe lock file")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise VaultError("Another session is running") from None
            yield self
        finally:
            os.close(fd)

    def save(self, tokens):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if not tokens.refresh or not tokens.client_id:
            raise VaultError("No renewable session")
        nonce = secrets.token_bytes(12)
        data = json.dumps({"refresh_token": tokens.refresh, "client_id": tokens.client_id}).encode()
        encrypted = MAGIC + self.salt + nonce + AESGCM(self._key(self.salt)).encrypt(nonce, data, AAD)
        fd, name = tempfile.mkstemp(dir=self.directory, prefix=".pending-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(encrypted)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.file)
            self._sync()
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def load(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.exceptions import InvalidTag
        fd = os.open(self.file, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise VaultError("Unsafe session file")
            raw = handle.read(65537)
        if len(raw) > 65536 or len(raw) < len(MAGIC) + 44 or not raw.startswith(MAGIC):
            raise VaultError("Invalid vault format")
        offset = len(MAGIC)
        self.salt = raw[offset:offset+16]
        nonce = raw[offset+16:offset+28]
        try:
            data = json.loads(AESGCM(self._key(self.salt)).decrypt(nonce, raw[offset+28:], AAD))
        except (InvalidTag, ValueError):
            raise VaultError("Wrong passphrase or damaged session") from None
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k]
                                                for k in ("refresh_token", "client_id")):
            raise VaultError("Invalid stored session")
        return TokenSet("", data["refresh_token"], 0., data["client_id"])

    def invalidate(self):
        self.file.unlink(missing_ok=True)
        self._sync()


def ask_vault(confirm=False):
    if not sys.stdin.isatty():
        raise VaultError("Interactive terminal required")
    password = getpass.getpass("Session vault passphrase (hidden): ")
    if len(password) < 12:
        raise VaultError("Use a passphrase of at least 12 characters")
    if confirm and password != getpass.getpass("Confirm passphrase (hidden): "):
        raise VaultError("Passphrases do not match")
    return Vault(DEFAULT, password)


def resume():
    from lab import guarded_session, read_only_probe
    vault = ask_vault()
    with vault.locked(), guarded_session() as http:
        tokens = vault.load()
        manager = SessionManager(http, tokens, vault=vault)
        try:
            # Only the refresh grant is persisted. Renew once on every restart.
            manager.refresh()
            command_loop(manager, read_only_probe)
        finally:
            manager.clear()


def mock():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "vault"
        vault = Vault(path, "test-passphrase-not-real")
        old = TokenSet("fake-access", "fake-refresh", 100., "fake-client")
        with vault.locked():
            vault.save(old)
            assert b"fake-refresh" not in vault.file.read_bytes()
            assert b"fake-access" not in vault.file.read_bytes()
            assert stat.S_IMODE(vault.file.stat().st_mode) == 0o600
            other = Vault(path, "test-passphrase-not-real")
            loaded = other.load()
            assert loaded.refresh == old.refresh and loaded.client_id == old.client_id
            assert loaded.access == "" and loaded.expires_at == 0
            try:
                Vault(path, "wrong-passphrase").load()
            except VaultError:
                pass
            else:
                raise AssertionError("Incorrect passphrase accepted")

            class Response:
                status_code = 200
                def json(self):
                    return {"access_token":"next-access","refresh_token":"next-refresh","expires_in":3600}

            class HTTP:
                def post(self, *args, **kwargs):
                    assert not vault.file.exists()
                    assert kwargs["data"]["refresh_token"] == "fake-refresh"
                    return Response()

            manager = SessionManager(HTTP(), loaded, vault=vault)
            manager.refresh()
            assert other.load().refresh == "next-refresh"

            class Timeout:
                def post(self, *args, **kwargs):
                    assert not vault.file.exists()
                    raise TimeoutError()

            manager.http = Timeout()
            try:
                manager.refresh()
            except LoginRequired:
                assert manager.tokens is None and not vault.file.exists()
            else:
                raise AssertionError("Ambiguous refresh not invalidated")
    print("PASS: encryption, permissions, restart, rotation, wrong passphrase and fail-closed behavior")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["mock", "resume", "forget"])
    args = parser.parse_args()
    try:
        if args.command == "mock":
            mock()
        elif args.command == "resume":
            resume()
        else:
            if input("Delete local encrypted session? Type YES: ") == "YES":
                with Vault(DEFAULT, "").locked() as vault:
                    vault.invalidate()
                print("Local session removed; provider-side revocation is not performed.")
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        if isinstance(exc, VaultError):
            print(str(exc), file=sys.stderr)
        elif isinstance(exc, FileNotFoundError):
            print("No saved session; use browser_login.py persist.", file=sys.stderr)
        sys.exit(1)
