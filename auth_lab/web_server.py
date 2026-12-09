"""Single-user web dashboard; optional lineup write. Run on a trusted private desktop."""
import argparse
import secrets
import os
import stat
import sys
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field, StrictInt, StrictBool
from lineup import preview, LineupError
from lineup_save import LineupSaver, SaveUnknown
from transfer_save import TransferSaver
from chip_save import ChipSaver
from fastapi.responses import FileResponse, HTMLResponse
from telegram_auth import TelegramSessions, TelegramAuthError
from fastapi.staticfiles import StaticFiles
import uvicorn

from fpl_client import FPLClient, APIError
from session_manager import SessionManager, LoginRequired

DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


class TelegramLaunch(BaseModel):
    init_data: str = Field(min_length=1,max_length=16384)

class Selection(BaseModel):
    order: list[StrictInt] = Field(min_length=15, max_length=15)
    captain: StrictInt
    vice: StrictInt

class PreviewRequest(BaseModel):
    original: Selection
    draft: Selection
    chip: str | None = None
    expected_active: str | None = None
    cancel_chip: StrictBool = False

class SaveRequest(BaseModel):
    ticket: str = Field(min_length=16, max_length=128)
    confirmed: StrictBool

class LineupSaveRequest(SaveRequest):
    expected_active: str | None = None
    cancel_chip: StrictBool = False

class TransferSaveRequest(SaveRequest):
    expected_hit: StrictInt = Field(ge=0)
    expected_active: str | None = None

class TransferMove(BaseModel):
    out_id: StrictInt
    in_id: StrictInt
    expected_price: StrictInt

class TransferPreview(BaseModel):
    baseline: str = Field(min_length=64, max_length=64)
    moves: list[TransferMove] = Field(min_length=1, max_length=15)
    chip: str | None = None
    expected_active: str | None = None

class ChipSaveRequest(SaveRequest):
    expected_chip: str

def create_app(client, key, dist=DIST, enable_save=False, enable_transfers=False, allow_paid=False, enable_chips=False, enable_active_transfer=False, telegram=None, fpl_session_present=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = Lock()
    saver = LineupSaver(client, enabled=enable_save, enable_chips=enable_chips, enable_active_transfer=enable_active_transfer and enable_chips)
    transfer_saver = TransferSaver(client, enabled=enable_transfers, allow_paid=allow_paid, enable_active_transfer=enable_active_transfer and enable_chips)
    chip_saver = ChipSaver(client, enabled=enable_chips)
    savers = (saver, transfer_saver, chip_saver)
    write_blocked = False

    def clear_reviews():
        for item in savers:
            item.pending = None

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if telegram is None:
            response.headers["X-Frame-Options"] = "DENY"
        script = "'self' https://telegram.org" if telegram else "'self'"
        frames = "https://web.telegram.org" if telegram else "'none'"
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; script-src {script}; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            f"base-uri 'none'; frame-ancestors {frames}; form-action 'none'"
        )
        return response

    def read(method, supplied, review=False, write=False, connection_check=False):
        nonlocal write_blocked
        with lock:
            if not (telegram.valid(supplied) if telegram else supplied and secrets.compare_digest(supplied.encode(),key.encode())):
                raise HTTPException(401,"Reopen Mini App from Telegram" if telegram else "Dashboard key required")
            if telegram and not connection_check and fpl_session_present is not None and not fpl_session_present():
                raise HTTPException(503, 'FPL_RELINK_REQUIRED')
            if write_blocked and (review or write):
                raise HTTPException(409, 'Writes blocked after an uncertain result. Check official FPL before restarting the server.')
            if review:
                clear_reviews()
            try:
                return method()
            except SaveUnknown as exc:
                write_blocked = True
                clear_reviews()
                raise HTTPException(409, str(exc)) from None
            except LineupError as exc:
                raise HTTPException(400, str(exc)) from None
            except LoginRequired:
                clear_reviews()
                raise HTTPException(503, "FPL_RELINK_REQUIRED" if telegram else "Session expired; stop and sign in again") from None
            except APIError:
                raise HTTPException(502, "FPL API response unavailable") from None
            except Exception:
                if write:
                    write_blocked = True
                    raise HTTPException(409, "Write outcome uncertain. Check official FPL before restarting.") from None
                raise HTTPException(502, "Unable to load FPL data") from None
            finally:
                if write:
                    clear_reviews()

    @app.get("/api/config")
    def config():
        return {"telegram":telegram is not None}

    @app.post("/api/telegram/session")
    def telegram_session(body: TelegramLaunch):
        if telegram is None:
            raise HTTPException(404,"Telegram mode disabled")
        with lock:
            try:
                return {"session":telegram.open(body.init_data)}
            except TelegramAuthError as exc:
                raise HTTPException(401,str(exc)) from None

    @app.post("/api/telegram/logout")
    def telegram_logout(x_hexfpl_ui_key: str = Header(default="")):
        if telegram is None:
            raise HTTPException(404,"Telegram mode disabled")
        with lock:
            if not telegram.valid(x_hexfpl_ui_key):
                raise HTTPException(401,"Invalid session")
            telegram.close(x_hexfpl_ui_key)
            clear_reviews()
        return {"status":"closed"}

    @app.get("/api/connection")
    def connection(x_hexfpl_ui_key: str = Header(default="")):
        def state():
            present = fpl_session_present() if fpl_session_present is not None else None
            return {"state": "session_present" if present is True else "relink_required" if present is False else "unknown",
                    "direct_link_supported": False,
                    "official_url": "https://fantasy.premierleague.com/"}
        return read(state, x_hexfpl_ui_key, connection_check=True)

    @app.get("/api/dashboard")
    def dashboard(x_hexfpl_ui_key: str = Header(default="")):
        return read(client.dashboard, x_hexfpl_ui_key)

    @app.get("/api/history")
    def history(x_hexfpl_ui_key: str = Header(default="")):
        return read(client.history, x_hexfpl_ui_key)

    @app.get("/api/transfers")
    def transfers(x_hexfpl_ui_key: str = Header(default="")):
        return read(client.transfers, x_hexfpl_ui_key)

    @app.get("/api/market")
    def market(x_hexfpl_ui_key: str = Header(default="")):
        return read(client.transfer_market, x_hexfpl_ui_key)

    @app.post("/api/market/preview")
    def transfer_preview(body: TransferPreview, x_hexfpl_ui_key: str = Header(default="")):
        if body.chip is not None and body.expected_active is not None:
            raise HTTPException(400, "Cannot combine chip actions")
        if body.chip is not None:
            return read(lambda: chip_saver.review("transfer", body.chip, {"baseline":body.baseline, "moves":[m.model_dump() for m in body.moves]}), x_hexfpl_ui_key, review=True)
        return read(lambda: transfer_saver.review(body.baseline,
                                 [m.model_dump() for m in body.moves], body.expected_active), x_hexfpl_ui_key, review=True)

    @app.post("/api/market/save")
    def transfer_save(body: TransferSaveRequest, x_hexfpl_ui_key: str = Header(default="")):
        if not enable_transfers:
            raise HTTPException(403, "Transfer saving disabled")
        return read(lambda: transfer_saver.save(body.ticket, body.confirmed, body.expected_hit, body.expected_active), x_hexfpl_ui_key, write=True)

    @app.post("/api/lineup/preview")
    def lineup_preview(body: PreviewRequest, x_hexfpl_ui_key: str = Header(default="")):
        if body.chip is not None and (body.cancel_chip or body.expected_active is not None):
            raise HTTPException(400, "Cannot combine chip actions")
        if body.chip is not None:
            return read(lambda: chip_saver.review("lineup", body.chip, {"original":body.original.model_dump(), "draft":body.draft.model_dump()}), x_hexfpl_ui_key, review=True)
        return read(lambda: saver.review(body.original.model_dump(), body.draft.model_dump(), body.expected_active, body.cancel_chip),
                    x_hexfpl_ui_key, review=True)

    @app.post("/api/lineup/save")
    def lineup_save(body: LineupSaveRequest, x_hexfpl_ui_key: str = Header(default="")):
        if not enable_save:
            raise HTTPException(403, "Lineup saving disabled")
        return read(lambda: saver.save(body.ticket, body.confirmed, body.expected_active, body.cancel_chip), x_hexfpl_ui_key, write=True)

    @app.post("/api/chip/save")
    def chip_save(body: ChipSaveRequest, x_hexfpl_ui_key: str = Header(default="")):
        if not enable_chips:
            raise HTTPException(403, "Chip activation disabled")
        return read(lambda: chip_saver.save(body.ticket, body.confirmed, body.expected_chip), x_hexfpl_ui_key, write=True)

    if (dist / "index.html").is_file():
        @app.get("/")
        def index():
            if telegram:
                html=(dist / "index.html").read_text(encoding="utf-8")
                return HTMLResponse(html.replace("</head>", '<script src="https://telegram.org/js/telegram-web-app.js"></script></head>'))
            return FileResponse(dist / "index.html")

        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    return app


def private_secret(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"r",encoding="utf-8") as handle:
        st=os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise RuntimeError("Secret file must be private and service-owned")
        value=handle.read(4097).rstrip("\r\n")
        if not value or len(value)>4096:
            raise RuntimeError("Invalid secret file")
        return value

def run(port, enable_save=False, enable_transfers=False, allow_paid=False, enable_chips=False, enable_active_transfer=False, telegram=None, vault_secret=None):
    from lab import guarded_session
    from persistent_session import ask_vault, Vault, DEFAULT
    if not (DIST / "index.html").is_file():
        raise RuntimeError("Build the React frontend first")
    if vault_secret:
        passphrase=private_secret(vault_secret)
        if len(passphrase)<12:
            raise RuntimeError('Vault passphrase too short')
        vault=Vault(DEFAULT,passphrase)
    else:
        vault=ask_vault()
    with vault.locked(), guarded_session() as http:
        try:
            tokens = vault.load()
        except FileNotFoundError:
            if not telegram:
                raise
            tokens = None
        manager = SessionManager(http, tokens, vault=vault)
        try:
            if tokens is not None:
                try:
                    manager.refresh()
                except LoginRequired:
                    if not telegram:
                        raise
                    print("FPL session requires administrator re-linking.", flush=True)
            elif telegram:
                print("No FPL session; starting connection-status UI.", flush=True)
            key = secrets.token_urlsafe(24)
            app = create_app(FPLClient(manager), key, enable_save=enable_save, enable_transfers=enable_transfers, allow_paid=allow_paid, enable_chips=enable_chips, enable_active_transfer=enable_active_transfer, telegram=telegram, fpl_session_present=lambda: manager.tokens is not None)
            print('Paid-transfer saving enabled.' if enable_transfers and allow_paid else 'Free-transfer saving enabled.' if enable_transfers else 'Transfer preview only.')
            print("Lineup saving enabled." if enable_save else "Preview-only mode.")
            print("Private dashboard: http://127.0.0.1:" + str(port), flush=True)
            if telegram:
                print("Owner-only Telegram authentication enabled.",flush=True)
            else:
                print("Temporary dashboard key (enter in browser, never share): " + key, flush=True)
            print("Keep the forwarded port PRIVATE. Ctrl+C stops the dashboard.", flush=True)
            uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)
        finally:
            manager.clear()


def mock():
    from fastapi.testclient import TestClient
    from lineup import fixture, current_selection
    class Fake:
        def dashboard(self):
            return {"profile": {"name": "Demo"}, "picks": fixture()}
        def history(self):
            return {"current": []}
        def transfers(self):
            return []
        def transfer_market(self):
            return {"players": [], "picks": []}
    app = create_app(Fake(), "test-key")
    with TestClient(app) as http:
        assert http.get("/api/dashboard").status_code == 401
        headers = {"X-HexFPL-UI-Key": "test-key"}
        result = http.get("/api/dashboard", headers=headers)
        assert result.status_code == 200 and result.json()["profile"]["name"] == "Demo"
        assert result.headers["cache-control"] == "no-store"
        assert http.get("/api/history", headers=headers).json() == {"current":[]}
        assert http.get("/api/transfers", headers=headers).json() == []
        assert http.get("/api/market").status_code == 401
        assert http.get("/api/market", headers=headers).json()["players"] == []
        assert http.post("/api/dashboard", headers=headers).status_code == 405
        selection = current_selection(fixture())
        body = {"original": selection, "draft": selection}
        assert http.post("/api/lineup/preview", json=body).status_code == 401
        result = http.post("/api/lineup/preview", json=body, headers=headers)
        assert result.status_code == 200 and result.json()["status"] == "preview_only"
        body["draft"] = {**selection, "captain": 12}
        assert http.post("/api/lineup/preview", json=body, headers=headers).status_code == 400
        assert http.post("/api/lineup/save", json={"ticket":"a"*32,"confirmed":True}, headers=headers).status_code == 403
        assert http.post("/api/market/save", json={"ticket":"a"*32,"confirmed":True,"expected_hit":0}, headers=headers).status_code == 403
        assert http.post("/api/chip/save", json={"ticket":"a"*32,"confirmed":True,"expected_chip":"3xc"}, headers=headers).status_code == 403
    print("PASS: dashboard access key, preview and disabled-by-default saves")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--enable-lineup-save", action="store_true")
    parser.add_argument("--enable-transfer-save", action="store_true")
    parser.add_argument("--enable-paid-transfers", action="store_true")
    parser.add_argument("--enable-chip-save", action="store_true")
    parser.add_argument("--enable-active-transfer-chips", action="store_true")
    parser.add_argument("--telegram-owner-id",type=int)
    parser.add_argument("--telegram-bot-token-file")
    parser.add_argument("--vault-passphrase-file")
    args = parser.parse_args()
    if (args.telegram_owner_id is None) != (args.telegram_bot_token_file is None):
        parser.error("Telegram owner ID and bot token file must be supplied together")
    if args.vault_passphrase_file and args.telegram_owner_id is None:
        parser.error("Unattended vault requires owner-only Telegram mode")
    if args.enable_active_transfer_chips and not args.enable_chip_save:
        parser.error("--enable-active-transfer-chips requires --enable-chip-save")
    if args.enable_paid_transfers and not args.enable_transfer_save:
        parser.error("--enable-paid-transfers requires --enable-transfer-save")
    try:
        telegram=TelegramSessions(private_secret(args.telegram_bot_token_file),args.telegram_owner_id) if args.telegram_owner_id is not None else None
        mock() if args.mock else run(args.port, args.enable_lineup_save, args.enable_transfer_save, args.enable_paid_transfers, args.enable_chip_save, args.enable_active_transfer_chips, telegram, args.vault_passphrase_file)
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
