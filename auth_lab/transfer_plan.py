"""Transfer planning only: never submit an FPL transfer."""
from collections import Counter
import hashlib
import json
from datetime import datetime, timezone

from lineup import LineupError
from active_transfer_chip import confirmed_transfer_chip

QUOTAS = {"GKP": 2, "DEF": 5, "MID": 5, "FWD": 3}

def valid_int(x):
    return type(x) is int and x >= 0

def fingerprint(data):
    baseline = {
        "event": data.get("lineup_event"), "transfers": data.get("transfers"),
        "chips": data.get("chips"),
        "picks": sorted([[p["element"], p.get("selling_price"), p.get("role"),
                          p.get("club_id")] for p in data["picks"]]),
    }
    return hashlib.sha256(json.dumps(baseline, sort_keys=True).encode()).hexdigest()

def plan(data, baseline, moves):
    if baseline != fingerprint(data):
        raise LineupError("Live squad, prices, gameweek or transfer state changed. Refresh the planner.")
    if not 1 <= len(moves) <= 15:
        raise LineupError("Select between 1 and 15 transfers.")
    owned = {p["element"]: p for p in data["picks"]}
    market = {p["element"]: p for p in data["players"]}
    if len(owned) != 15:
        raise LineupError("Current squad unavailable.")
    outgoing = [m["out_id"] for m in moves]
    incoming = [m["in_id"] for m in moves]
    if len(set(outgoing)) != len(moves) or len(set(incoming)) != len(moves):
        raise LineupError("Each player may only appear once.")
    if not set(outgoing) <= owned.keys() or set(incoming) & owned.keys() or not set(incoming) <= market.keys():
        raise LineupError("Invalid outgoing or incoming player.")
    state = data["transfers"]
    bank, limit, made, cost = (state.get(k) for k in ("bank", "limit", "made", "cost_per_extra_transfer"))
    if not valid_int(bank):
        raise LineupError("Current bank is unavailable.")
    sold = bought = 0
    rows = []
    for m in moves:
        old, new = owned[m["out_id"]], market[m["in_id"]]
        sell, buy = old.get("selling_price"), new.get("current_price")
        if old.get("role") not in QUOTAS or old["role"] != new.get("role"):
            raise LineupError("Replacement must have the same position.")
        if not valid_int(sell) or not valid_int(buy) or buy == 0:
            raise LineupError("A player price is unavailable.")
        if buy != m["expected_price"]:
            raise LineupError("An incoming price changed. Refresh the planner.")
        if new.get("availability") in ("u", "n"):
            raise LineupError("Incoming player is unavailable for selection.")
        sold += sell
        bought += buy
        rows.append({"out_id": old["element"], "in_id": new["element"],
                     "out_name": old.get("name"), "in_name": new.get("name"),
                     "selling_price": sell, "purchase_price": buy})
    final = [p for i,p in owned.items() if i not in outgoing] + [market[i] for i in incoming]
    if Counter(p.get("role") for p in final) != Counter(QUOTAS):
        raise LineupError("Final squad position quotas are invalid.")
    if any(not valid_int(p.get("club_id")) or p["club_id"] == 0 for p in final):
        raise LineupError("Club information unavailable.")
    if max(Counter(p["club_id"] for p in final).values()) > 3:
        raise LineupError("Final squad exceeds three players from a club.")
    remaining = bank + sold - bought
    if remaining < 0:
        raise LineupError("Insufficient budget.")
    chips = data.get("chips")
    ordinary = isinstance(chips,list) and bool(chips) and all(
        isinstance(c,dict) and c.get("is_pending") is not True and c.get("status_for_entry") in ("available","played","unavailable") for c in chips)
    hit = free = total_hit = prior_hit = None
    if ordinary and all(valid_int(x) for x in (limit,made,cost)) and cost == 4:
        free = max(0, limit-made)
        hit = max(0,len(moves)-free)*cost
        prior_hit = max(0,made-limit)*cost
        total_hit = prior_hit + hit
    active_transfer = confirmed_transfer_chip(data)
    if active_transfer is not None:
        hit = total_hit = prior_hit = 0
    event = data.get("lineup_event") or {}
    deadline_open = False
    try:
        deadline_open = (datetime.fromisoformat(event["deadline_time"].replace("Z","+00:00")) -
                         datetime.now(timezone.utc)).total_seconds() > 60
    except (KeyError,TypeError,ValueError,AttributeError):
        pass
    return {"status":"preview_only","moves":rows,"gameweek":event.get("id"),
            "bank_before":bank,"bank_after":remaining,"sold":sold,"bought":bought,
            "free_before":free,"additional_hit_estimate":hit,"prior_hit_estimate":prior_hit,
            "total_hit_estimate":total_hit,"deadline_open":deadline_open,
            "ordinary_chip_state":ordinary,"active_transfer_chip":active_transfer}

def mock():
    from lineup import fixture
    picks = [{**p,"club_id": (p["element"]-1)//3+1,"selling_price":50} for p in fixture()]
    data = {"picks":picks,"players":[{"element":99,"name":"New","role":"MID",
            "club_id":6,"current_price":65,"availability":"a"}],
            "transfers":{"bank":20,"limit":1,"made":1,"cost_per_extra_transfer":4},
            "chips":[{"name":"wildcard","status_for_entry":"available"}],
            "lineup_event":{"id":15,"deadline_time":"2099-01-01T00:00:00Z"}}
    baseline = fingerprint(data)
    move = {"out_id":5,"in_id":99,"expected_price":65}
    result = plan(data,baseline,[move])
    assert result["bank_after"] == 5 and result["additional_hit_estimate"] == 4
    def reject(moves, signature=baseline):
        try:
            plan(data,signature,moves)
        except LineupError:
            return
        raise AssertionError("Invalid plan accepted")
    reject([{**move,"out_id":1}])
    reject([{**move,"expected_price":64}])
    reject([move,move])
    reject([move],"stale")
    data["players"][0]["current_price"]=75
    reject([{**move,"expected_price":75}])
    data["players"][0]["current_price"]=65
    data["players"][0]["club_id"]=1
    reject([move])
    data["players"][0]["club_id"]=6
    data["chips"][0]["status_for_entry"]="active"
    assert plan(data,fingerprint(data),[move])["additional_hit_estimate"] is None
    data["chips"][0].update(number=1,start_event=1,stop_event=19,chip_type="transfer",is_pending=False)
    data["transfers"]["status"]="unlimited"
    assert plan(data,fingerprint(data),[move])["additional_hit_estimate"] == 0
    data["chips"][0]["is_pending"]=True
    assert plan(data,fingerprint(data),[move])["additional_hit_estimate"] is None
    print("PASS: transfer budget, position, club cap, duplicate, stale quote and chip-state checks")

if __name__ == "__main__":
    mock()
