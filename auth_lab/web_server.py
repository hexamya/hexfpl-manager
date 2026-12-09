"""Single-user web dashboard; optional lineup write. Run on a trusted private desktop."""
import argparse
import secrets
import sys
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field, StrictInt, StrictBool
from lineup import preview, LineupError
from lineup_save import LineupSaver, SaveUnknown
from transfer_save import TransferSaver
from chip_save import ChipSaver
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from fpl_client import FPLClient, APIError
from session_manager import SessionManager, LoginRequired

DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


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

def create_app(client, key, dist=DIST, enable_save=False, enable_transfers=False, allow_paid=False, enable_chips=False, enable_active_transfer=False):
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
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        )
        return response

    def read(method, supplied, review=False, write=False):
        nonlocal write_blocked
        if not supplied or not secrets.compare_digest(supplied.encode(), key.encode()):
            raise HTTPException(401, "Dashboard key required")
        # A single lock protects the requests session and refresh-token rotation.
        with lock:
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
                raise HTTPException(503, "Session expired; stop and sign in again") from None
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
            return FileResponse(dist / "index.html")

        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    return app


def run(port, enable_save=False, enable_transfers=False, allow_paid=False, enable_chips=False, enable_active_transfer=False):
    from lab import guarded_session
    from persistent_session import ask_vault
    if not (DIST / "index.html").is_file():
        raise RuntimeError("Build the React frontend first")
    vault = ask_vault()
    with vault.locked(), guarded_session() as http:
        manager = SessionManager(http, vault.load(), vault=vault)
        try:
            manager.refresh()
            key = secrets.token_urlsafe(24)
            app = create_app(FPLClient(manager), key, enable_save=enable_save, enable_transfers=enable_transfers, allow_paid=allow_paid, enable_chips=enable_chips, enable_active_transfer=enable_active_transfer)
            print('Paid-transfer saving enabled.' if enable_transfers and allow_paid else 'Free-transfer saving enabled.' if enable_transfers else 'Transfer preview only.')
            print("Lineup saving enabled." if enable_save else "Preview-only mode.")
            print("Private dashboard: http://127.0.0.1:" + str(port), flush=True)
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
    args = parser.parse_args()
    if args.enable_active_transfer_chips and not args.enable_chip_save:
        parser.error("--enable-active-transfer-chips requires --enable-chip-save")
    if args.enable_paid_transfers and not args.enable_transfer_save:
        parser.error("--enable-paid-transfers requires --enable-transfer-save")
    try:
        mock() if args.mock else run(args.port, args.enable_lineup_save, args.enable_transfer_save, args.enable_paid_transfers, args.enable_chip_save, args.enable_active_transfer_chips)
    except Exception as exc:
        print("FAIL:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
