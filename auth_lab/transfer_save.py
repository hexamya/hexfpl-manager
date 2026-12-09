"""Explicitly confirmed one-shot transfer submission; never retries writes."""
from copy import deepcopy
from time import monotonic
import secrets
from lineup import LineupError
from lineup_save import SaveUnknown, event_guard
from transfer_plan import plan, fingerprint

class TransferSaver:
    def __init__(self, client, enabled=False, clock=monotonic, allow_paid=False):
        self.client = client
        self.enabled = enabled
        self.clock = clock
        self.allow_paid = allow_paid
        self.pending = None

    def review(self, baseline, moves):
        self.pending = None
        if not self.enabled:
            return plan(self.client.transfer_market(), baseline, moves)
        entry, data = self.client.fresh_transfer_context()
        result = plan(data, baseline, moves)
        try:
            guard = event_guard(data)
            if result["additional_hit_estimate"] is None:
                raise LineupError("Transfer cost unavailable; use the official site.")
            if result["additional_hit_estimate"] != 0 and not self.allow_paid:
                raise LineupError("Paid transfers require the separate paid-transfer startup flag.")
            if data["transfers"].get("status") != "cost":
                raise LineupError("Ordinary transfer status not confirmed; use the official site.")
        except LineupError as exc:
            return {**result, "save_blocked": str(exc)}
        ticket = secrets.token_urlsafe(24)
        self.pending = (ticket, self.clock()+120, entry, guard, baseline,
                        deepcopy(moves), deepcopy(result))
        return {**result, "ticket": ticket}

    def save(self, ticket, confirmed, expected_hit=0):
        if not self.enabled or confirmed is not True:
            raise LineupError("Explicit confirmation and transfer write mode are required.")
        pending = self.pending
        if pending is None or not secrets.compare_digest(ticket.encode(), pending[0].encode()):
            raise LineupError("Review expired or missing. Review again.")
        self.pending = None
        _, expires, entry, guard, baseline, moves, reviewed = pending
        if type(expected_hit) is not int or expected_hit != reviewed["additional_hit_estimate"]:
            raise LineupError("Confirmed points cost does not match the reviewed quote.")
        if self.clock() >= expires:
            raise LineupError("Review expired. Review again.")
        current_entry, data = self.client.fresh_transfer_context()
        if current_entry != entry or event_guard(data) != guard:
            raise LineupError("Account, gameweek or chip state changed.")
        fresh = plan(data, baseline, moves)
        if fresh != reviewed or (fresh["additional_hit_estimate"] != 0 and not self.allow_paid) or data["transfers"].get("status") != "cost":
            raise LineupError("Transfer quote changed. Review again.")
        old_ids = {p["element"] for p in data["picks"]}
        expected = (old_ids - {m["out_id"] for m in moves}) | {m["in_id"] for m in moves}
        payload = [{"element_out": m["out_id"], "element_in": m["in_id"],
                    "purchase_price": m["purchase_price"], "selling_price": m["selling_price"]}
                   for m in fresh["moves"]]
        try:
            self.client.submit_transfers_once(entry, guard[0], payload)
            check_entry, check = self.client.fresh_transfer_context()
            if (check_entry != entry or event_guard(check) != guard
                or {p["element"] for p in check["picks"]} != expected
                or check["transfers"]["bank"] != fresh["bank_after"]
                or check["transfers"]["made"] != data["transfers"]["made"] + len(moves)
                or check["transfers"].get("limit") != data["transfers"]["limit"]
                or check["transfers"].get("cost_per_extra_transfer") != data["transfers"]["cost_per_extra_transfer"]
                or check["transfers"].get("status") != "cost"):
                raise SaveUnknown()
        except Exception:
            raise SaveUnknown("Transfer outcome not verified. Check the official team before doing anything else; do not retry blindly.") from None
        return {"status":"transfers_verified","gameweek":guard[0],
                "count":len(moves),"bank_after":fresh["bank_after"],
                "additional_hit_estimate":fresh["additional_hit_estimate"],
                "total_hit_estimate":fresh["total_hit_estimate"]}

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
    print("PASS: disabled default, explicit confirmation, changed price, paid opt-in and exact points acknowledgement, one-shot save, read-back, replay and ambiguous failure")

if __name__ == "__main__":
    mock()
