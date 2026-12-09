"""Explicit opt-in chip activation with single-use quotes and read-back.

The community API contract is not a verified official write API. No cancellation.
Transfer-chip activation is restricted to a fresh gameweek with no earlier moves.
"""
from copy import deepcopy
from time import monotonic
import secrets
from lineup import current_selection, preview, LineupError
from lineup_save import event_guard, equivalent, SaveUnknown
from transfer_plan import plan, valid_int

LINEUP = {"3xc", "bboost"}
TRANSFER = {"wildcard", "freehit"}
LABELS = {"3xc":"Triple Captain","bboost":"Bench Boost","wildcard":"Wildcard","freehit":"Free Hit"}

def selected_chip(data, chip, gameweek):
    rows = [c for c in data["chips"] if c.get("name") == chip
            and c.get("status_for_entry") == "available"
            and type(c.get("start_event")) is int and type(c.get("stop_event")) is int
            and c["start_event"] <= gameweek <= c["stop_event"]]
    if len(rows) != 1:
        raise LineupError("This chip is not uniquely available for the next gameweek.")
    return rows[0]

def confirmed_chip(data, chip, number, gameweek):
    event = data.get("lineup_event") or {}
    if event.get("id") != gameweek:
        return False
    rows = data.get("chips") or []
    matched = [c for c in rows if c.get("name")==chip and c.get("number")==number]
    if len(matched)!=1:
        return False
    row=matched[0]
    if row.get("is_pending") is True:
        return False
    return row.get("status_for_entry")=="active" or (
        row.get("status_for_entry")=="played" and isinstance(row.get("played_by_entry"),list)
        and gameweek in row["played_by_entry"])

class ChipSaver:
    def __init__(self,client,enabled=False,clock=monotonic):
        self.client=client
        self.enabled=enabled
        self.clock=clock
        self.pending=None

    def context(self,kind):
        return self.client.fresh_lineup_context() if kind=="lineup" else self.client.fresh_transfer_context()

    def quote(self,kind,data,chip,inputs):
        if kind=="lineup" and chip in LINEUP:
            result=preview(data["picks"],inputs["original"],inputs["draft"])
        elif kind=="transfer" and chip in TRANSFER:
            # Previous transfers complicate Free Hit budgets and Wildcard state.
            if data["transfers"].get("made")!=0:
                raise LineupError("Earlier transfers this GW: use the official site for chip activation.")
            result=plan(data,inputs["baseline"],inputs["moves"])
            if result["additional_hit_estimate"] is None:
                raise LineupError("Transfer state unavailable.")
            result.update(additional_hit_estimate=0,total_hit_estimate=0,prior_hit_estimate=0)
        else:
            raise LineupError("Chip cannot be activated here.")
        guard=event_guard(data)
        row=selected_chip(data,chip,guard[0])
        if type(row.get("number")) is not int:
            raise LineupError("Chip identifier unavailable.")
        return guard,row["number"],{**result,"chip":chip,"chip_label":LABELS[chip],"gameweek":guard[0]}

    def review(self,kind,chip,inputs):
        self.pending=None
        entry,data=self.context(kind)
        guard,number,result=self.quote(kind,data,chip,inputs)
        if not self.enabled:
            return {**result,"save_blocked":"Chip activation requires --enable-chip-save."}
        ticket=secrets.token_urlsafe(24)
        self.pending=(ticket,self.clock()+120,entry,kind,chip,number,guard,deepcopy(inputs),deepcopy(result))
        return {**result,"ticket":ticket}

    def save(self,ticket,confirmed,expected_chip):
        if not self.enabled or confirmed is not True:
            raise LineupError("Explicit chip confirmation required.")
        p=self.pending
        if not p or not secrets.compare_digest(ticket.encode(),p[0].encode()):
            raise LineupError("Chip review expired or missing.")
        self.pending=None
        _,expires,entry,kind,chip,number,guard,inputs,reviewed=p
        if expected_chip!=chip or self.clock()>=expires:
            raise LineupError("Chip confirmation or review invalid.")
        check_entry,data=self.context(kind)
        new_guard,new_number,result=self.quote(kind,data,chip,inputs)
        if check_entry!=entry or new_guard!=guard or new_number!=number or result!=reviewed:
            raise LineupError("Chip quote changed. Review again.")
        if kind=="transfer":
            old={p["element"] for p in data["picks"]}
            expected=(old-{m["out_id"] for m in result["moves"]})|{m["in_id"] for m in result["moves"]}
            payload=[{"element_out":m["out_id"],"element_in":m["in_id"],
                      "purchase_price":m["purchase_price"],"selling_price":m["selling_price"]} for m in result["moves"]]
        try:
            if kind=="lineup":
                self.client.submit_lineup_once(entry,result["picks"],chip=chip)
            else:
                self.client.submit_transfers_once(entry,guard[0],payload,chip=chip)
            check_entry,check=self.context(kind)
            if check_entry!=entry or not confirmed_chip(check,chip,number,guard[0]):
                raise SaveUnknown()
            if kind=="lineup":
                if not equivalent(current_selection(check["picks"]),inputs["draft"]):
                    raise SaveUnknown()
            elif {p["element"] for p in check["picks"]}!=expected or check["transfers"]["bank"]!=result["bank_after"]:
                raise SaveUnknown()
        except Exception:
            raise SaveUnknown("Chip outcome not verified. Check the official site; do not retry blindly.") from None
        return {"status":"chip_verified","chip":chip,"chip_label":LABELS[chip],"gameweek":guard[0]}

def mock():
    from lineup import fixture
    from transfer_plan import fingerprint
    class Fake:
        writes=0
        def __init__(self,chip):
            self.data={"picks":[{**p,"club_id":(p["element"]-1)//3+1,"selling_price":50} for p in fixture()],
                       "chips":[{"name":chip,"number":1,"status_for_entry":"available","start_event":1,"stop_event":19}],
                       "lineup_event":{"id":15,"deadline_time":"2099-01-01T00:00:00Z"},
                       "transfers":{"bank":20,"limit":1,"made":0,"cost_per_extra_transfer":4},
                       "players":[{"element":99,"name":"New","role":"MID","club_id":6,"current_price":65,"availability":"a"}]}
        def fresh_lineup_context(self):
            return 42,deepcopy(self.data)
        fresh_transfer_context=fresh_lineup_context
        def submit_lineup_once(self,entry,picks,chip=None):
            self.writes+=1
            self.data["chips"][0]["status_for_entry"]="active"
            self.data["picks"]=[{**next(x for x in self.data["picks"] if x["element"]==p["element"]),**p} for p in picks]
        def submit_transfers_once(self,entry,event,moves,chip=None):
            self.writes+=1
            self.data["chips"][0]["status_for_entry"]="active"
            self.data["picks"]=[p for p in self.data["picks"] if p["element"]!=5]+[{**self.data["players"][0],"selling_price":65}]
            self.data["transfers"]["bank"]=5
    for code in sorted(LINEUP|TRANSFER):
        c=Fake(code)
        s=ChipSaver(c,True)
        kind="lineup" if code in LINEUP else "transfer"
        initial=current_selection(c.data["picks"])
        inputs={"original":initial,"draft":initial} if kind=="lineup" else {
            "baseline":fingerprint(c.data),"moves":[{"out_id":5,"in_id":99,"expected_price":65}]}
        assert "ticket" not in ChipSaver(c).review(kind,code,inputs)
        result=s.review(kind,code,inputs)
        try:
            s.save(result["ticket"],True,"wrong")
        except LineupError:
            pass
        else:
            raise AssertionError("Wrong chip accepted")
        assert c.writes==0
        result=s.review(kind,code,inputs)
        assert s.save(result["ticket"],True,code)["status"]=="chip_verified"
        assert c.writes==1
        try:
            s.save(result["ticket"],True,code)
        except LineupError:
            pass
        else:
            raise AssertionError("Replay accepted")
    print("PASS: four chip activation quotes, explicit chip identity, disabled default, read-back and replay protection")

if __name__=="__main__":
    mock()
