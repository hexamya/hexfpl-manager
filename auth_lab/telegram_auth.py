"""Owner-only Telegram authentication; no FPL credentials handled here."""
import hmac
import json
import secrets
from time import time
from urllib.parse import parse_qsl, urlencode

class TelegramAuthError(ValueError):
    pass

def verify_init_data(raw, bot_token, owner_id, now):
    try:
        if not isinstance(raw,str) or not 1<=len(raw)<=16384:
            raise ValueError()
        pairs=parse_qsl(raw,keep_blank_values=True,strict_parsing=True,max_num_fields=32)
        data=dict(pairs)
        if len(data)!=len(pairs):
            raise ValueError()
        signature=data.pop("hash")
        check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
        secret=hmac.digest(b"WebAppData",bot_token.encode(),"sha256")
        expected=hmac.digest(secret,check.encode(),"sha256").hex()
        if not hmac.compare_digest(signature,expected):
            raise ValueError()
        stamp=int(data["auth_date"])
        user=json.loads(data["user"])
        if not -30<=now-stamp<=300 or type(user.get("id")) is not int or user["id"]!=owner_id:
            raise ValueError()
        return signature,stamp
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
        raise TelegramAuthError("Open from the authorized Telegram account.") from None

class TelegramSessions:
    def __init__(self,bot_token,owner_id,clock=time):
        if not bot_token or type(owner_id) is not int or owner_id<=0:
            raise ValueError("Bot token and owner ID required")
        self.bot_token=bot_token
        self.owner_id=owner_id
        self.clock=clock
        self.used={}
        self.sessions={}
    def prune(self):
        now=self.clock()
        self.used={k:v for k,v in self.used.items() if v>=now}
        self.sessions={k:v for k,v in self.sessions.items() if v>now}
    def open(self,raw):
        self.prune()
        signature,stamp=verify_init_data(raw,self.bot_token,self.owner_id,self.clock())
        if signature in self.used:
            raise TelegramAuthError("Close and reopen the Mini App from Telegram.")
        if len(self.used)>=512:
            raise TelegramAuthError("Too many launches.")
        self.used[signature]=stamp+300
        if len(self.sessions)>=16:
            self.sessions.pop(min(self.sessions,key=self.sessions.get))
        token=secrets.token_urlsafe(32)
        self.sessions[token]=self.clock()+43200
        return token
    def valid(self,token):
        self.prune()
        return isinstance(token,str) and token in self.sessions
    def close(self,token):
        self.sessions.pop(token,None)

def synthetic_launch(uid,bot,stamp,query="test"):
    data={"auth_date":str(stamp),"user":json.dumps({"id":uid}),"query_id":query}
    check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    data["hash"]=hmac.digest(hmac.digest(b"WebAppData",bot.encode(),"sha256"),check.encode(),"sha256").hex()
    return urlencode(data)

def mock():
    now=[1000]
    sessions=TelegramSessions("123:synthetic",42,lambda:now[0])
    raw=synthetic_launch(42,"123:synthetic",1000)
    token=sessions.open(raw)
    assert sessions.valid(token)
    for bad in (raw,synthetic_launch(43,"123:synthetic",1000),synthetic_launch(42,"123:synthetic",600),raw.replace("test","tampered"),raw+"&auth_date=1000"):
        try:
            sessions.open(bad)
        except TelegramAuthError:
            pass
        else:
            raise AssertionError("Invalid launch accepted")
    now[0]+=43201
    assert not sessions.valid(token)
    print("PASS: Telegram HMAC, owner allowlist, freshness, replay and expiry")

if __name__=="__main__":
    mock()
