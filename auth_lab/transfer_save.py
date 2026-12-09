"""Explicitly confirmed one-shot transfer submission; never retries writes."""
from copy import deepcopy
from time import monotonic
import secrets
from lineup import LineupError
from lineup_save import SaveUnknown, event_guard, active_code
from active_transfer_chip import confirmed_transfer_chip, TRANSFER_CHIPS
from transfer_plan import plan, fingerprint

def transfer_policy(data, expected_active, enable_active_transfer):
    guard = event_guard(data, allow_active=enable_active_transfer)
    active = active_code(guard)
    if active != expected_active:
        raise LineupError("Chip state changed. Refresh Transfers.")
    if active:
        if active not in TRANSFER_CHIPS or confirmed_transfer_chip(data)!=active:
            raise LineupError("Confirmed unlimited transfer chip required.")
    elif data["transfers"].get("status") not in ("cost", "limited"):
        raise LineupError("Ordinary transfer status not confirmed; use the official site.")
    return guard

class TransferSaver:
    def __init__(self, client, enabled=False, clock=monotonic, allow_paid=False, enable_active_transfer=False):
        self.client = client
        self.enabled = enabled
        self.clock = clock
        self.allow_paid = allow_paid
        self.enable_active_transfer = enable_active_transfer
        self.pending = None

    def review(self, baseline, moves, expected_active=None):
        self.pending = None
        if not self.enabled:
            return plan(self.client.transfer_market(), baseline, moves)
        entry, data = self.client.fresh_transfer_context()
        result = plan(data, baseline, moves)
        try:
            guard = transfer_policy(data, expected_active, self.enable_active_transfer)
            if result["additional_hit_estimate"] is None:
                raise LineupError("Transfer cost unavailable; use the official site.")
            if result["additional_hit_estimate"] != 0 and not self.allow_paid:
                raise LineupError("Paid transfers require the separate paid-transfer startup flag.")

        except LineupError as exc:
            return {**result, "save_blocked": str(exc)}
        ticket = secrets.token_urlsafe(24)
        self.pending = (ticket, self.clock()+120, entry, guard, baseline,
                        deepcopy(moves), deepcopy(result), expected_active)
        return {**result, "ticket": ticket}

    def save(self, ticket, confirmed, expected_hit=0, expected_active=None):
        if not self.enabled or confirmed is not True:
            raise LineupError("Explicit confirmation and transfer write mode are required.")
        pending = self.pending
        if pending is None or not secrets.compare_digest(ticket.encode(), pending[0].encode()):
            raise LineupError("Review expired or missing. Review again.")
        self.pending = None
        _, expires, entry, guard, baseline, moves, reviewed, active = pending
        if expected_active != active:
            raise LineupError('Confirmed active chip does not match review.')
        if type(expected_hit) is not int or expected_hit != reviewed["additional_hit_estimate"]:
            raise LineupError("Confirmed points cost does not match the reviewed quote.")
        if self.clock() >= expires:
            raise LineupError("Review expired. Review again.")
        current_entry, data = self.client.fresh_transfer_context()
        if current_entry != entry or transfer_policy(data, active, self.enable_active_transfer) != guard:
            raise LineupError("Account, gameweek or chip state changed.")
        fresh = plan(data, baseline, moves)
        if fresh != reviewed or (fresh["additional_hit_estimate"] != 0 and not self.allow_paid):
            raise LineupError("Transfer quote changed. Review again.")
        old_ids = {p["element"] for p in data["picks"]}
        expected = (old_ids - {m["out_id"] for m in moves}) | {m["in_id"] for m in moves}
        payload = [{"element_out": m["out_id"], "element_in": m["in_id"],
                    "purchase_price": m["purchase_price"], "selling_price": m["selling_price"]}
                   for m in fresh["moves"]]
        try:
            self.client.submit_transfers_once(entry, guard[0], payload)
            check_entry, check = self.client.fresh_transfer_context()
            if (check_entry != entry or transfer_policy(check, active, self.enable_active_transfer) != guard
                or {p["element"] for p in check["picks"]} != expected
                or check["transfers"]["bank"] != fresh["bank_after"]
                or (not active and (
                    check["transfers"]["made"] != data["transfers"]["made"] + len(moves)
                    or check["transfers"].get("limit") != data["transfers"]["limit"]
                    or check["transfers"].get("cost_per_extra_transfer") != data["transfers"]["cost_per_extra_transfer"]
                    or check["transfers"].get("status") != data["transfers"].get("status")))):
                raise SaveUnknown()
        except Exception:
            raise SaveUnknown("Transfer outcome not verified. Check the official team before doing anything else; do not retry blindly.") from None
        return {"status":"transfers_verified","gameweek":guard[0],
                "count":len(moves),"bank_after":fresh["bank_after"],
                "additional_hit_estimate":fresh["additional_hit_estimate"],
                "total_hit_estimate":fresh["total_hit_estimate"],"active_transfer_chip":active}

def mock():
    from lineup import fixture
    class Fake:
        writes = 0
        def __init__(self):
            self.data = {"picks":[{**p,"club_id":(p["element"]-1)//3+1,
                                  "selling_price":50} for p in fixture()],
                         "players":[{"element":99,"name":"New","role":"MID","club_id":6,
                                     "current_price":65,"availability":"a"}],
                         "transfers":{"bank":20,"limit":2,"made":0,"cost_per_extra_transfer":4,
                                      "status":"cost"},
                         "chips":[{"name":"wildcard","status_for_entry":"available"}],
                         "lineup_event":{"id":15,"deadline_time":"2099-01-01T00:00:00Z"}}
        def fresh_transfer_context(self):
            return 42, deepcopy(self.data)
        def transfer_market(self):
            return deepcopy(self.data)
        def submit_transfers_once(self,entry,event,payload):
            assert entry == 42 and event == 15
            assert payload == [{"element_out":5,"element_in":99,"purchase_price":65,"selling_price":50}]
            self.writes += 1
            self.data["picks"] = [p for p in self.data["picks"] if p["element"]!=5] + [
                {**self.data["players"][0],"selling_price":65}]
            self.data["transfers"]["bank"] = 5
            self.data["transfers"]["made"] += 1

    c=Fake()
    moves=[{"out_id":5,"in_id":99,"expected_price":65}]
    base=fingerprint(c.data)
    assert "ticket" not in TransferSaver(c).review(base,moves)
    s=TransferSaver(c,True)
    ticket=s.review(base,moves)["ticket"]
    try:
        s.save(ticket,False)
    except LineupError:
        pass
    else:
        raise AssertionError("Unconfirmed transfer accepted")
    assert c.writes == 0
    c.data["players"][0]["current_price"]=66
    try:
        s.save(ticket,True)
    except LineupError:
        pass
    else:
        raise AssertionError("Changed price accepted")
    assert c.writes == 0
    c.data["players"][0]["current_price"]=65
    ticket=s.review(base,moves)["ticket"]
    assert s.save(ticket,True)["status"]=="transfers_verified"
    try:
        s.save(ticket,True)
    except LineupError:
        pass
    else:
        raise AssertionError("Replay accepted")
    assert c.writes==1
    c=Fake()
    c.data["transfers"]["made"]=2
    assert "save_blocked" in TransferSaver(c,True).review(fingerprint(c.data),moves)
    assert c.writes==0
    c=Fake()
    c.data["transfers"]["made"]=2
    s=TransferSaver(c,True,allow_paid=True)
    result=s.review(fingerprint(c.data),moves)
    assert result["additional_hit_estimate"] == 4 and result["total_hit_estimate"] == 4
    try:
        s.save(result["ticket"],True,expected_hit=0)
    except LineupError:
        pass
    else:
        raise AssertionError("Wrong points acknowledgement accepted")
    assert c.writes==0
    result=s.review(fingerprint(c.data),moves)
    saved=s.save(result["ticket"],True,expected_hit=4)
    assert saved["status"]=="transfers_verified" and saved["additional_hit_estimate"]==4
    assert c.writes==1
    c=Fake()
    s=TransferSaver(c,True)
    ticket=s.review(fingerprint(c.data),moves)["ticket"]
    def ambiguous(*args):
        c.writes+=1
        raise TimeoutError()
    c.submit_transfers_once=ambiguous
    try:
        s.save(ticket,True)
    except SaveUnknown:
        pass
    else:
        raise AssertionError("Ambiguous write accepted")
    assert c.writes==1 and s.pending is None
    for code in TRANSFER_CHIPS:
        c=Fake()
        c.data["chips"]=[{"name":code,"number":1,"status_for_entry":"active","start_event":1,"stop_event":19,"chip_type":"transfer","is_pending":False}]
        c.data["transfers"].update(status="unlimited",limit=None,cost_per_extra_transfer=None)
        base=fingerprint(c.data)
        assert "save_blocked" in TransferSaver(c,True).review(base,moves,code)
        s=TransferSaver(c,True,enable_active_transfer=True)
        q=s.review(base,moves,code)
        assert q["additional_hit_estimate"]==0
        try:
            s.save(q["ticket"],True,0)
        except LineupError:
            pass
        else:
            raise AssertionError("Missing chip acknowledgement accepted")
        assert c.writes==0
        q=s.review(base,moves,code)
        assert s.save(q["ticket"],True,0,code)["active_transfer_chip"]==code
        assert c.writes==1
    print("PASS: ordinary, paid and confirmed active transfer-chip cases, explicit confirmation, replay and read-back")

if __name__ == "__main__":
    mock()
