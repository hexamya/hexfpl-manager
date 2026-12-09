"""Offline Telegram dashboard authentication integration."""
from time import time
from fastapi.testclient import TestClient
from telegram_auth import TelegramSessions, synthetic_launch
from web_server import create_app
class Fake:
    def dashboard(self):
        return {"profile":{"name":"Demo"}}
def mock():
    secret="123:synthetic"
    with TestClient(create_app(Fake(),"local-key",telegram=TelegramSessions(secret,42))) as http:
        assert http.get("/api/config").json()=={"telegram":True}
        assert http.get("/api/dashboard",headers={"X-HexFPL-UI-Key":"local-key"}).status_code==401
        assert http.post("/api/telegram/session",json={"init_data":synthetic_launch(43,secret,int(time()))}).status_code==401
        raw=synthetic_launch(42,secret,int(time()))
        result=http.post("/api/telegram/session",json={"init_data":raw})
        assert result.status_code==200,result.text
        headers={"X-HexFPL-UI-Key":result.json()["session"]}
        assert http.get("/api/dashboard",headers=headers).status_code==200
        assert http.post("/api/telegram/session",json={"init_data":raw}).status_code==401
        assert http.post("/api/telegram/logout",headers=headers).status_code==200
        assert http.get("/api/dashboard",headers=headers).status_code==401
    print("PASS: automatic Telegram dashboard authentication and logout")
if __name__=="__main__":
    mock()
