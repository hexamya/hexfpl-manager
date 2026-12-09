"""Opt-in lineup submission, with a fresh preflight and read-back.

The unofficial API contract is based on a community implementation.
Preserve or explicitly cancel an active lineup chip; no retries on ambiguous writes.
"""
from datetime import datetime, timezone
from time import monotonic
import secrets

from lineup import current_selection, preview, LineupError
from active_transfer_chip import confirmed_transfer_chip, TRANSFER_CHIPS

class SaveUnknown(RuntimeError):
    pass

def event_guard(data, allow_active=False):
    event = data.get("lineup_event")
    if not isinstance(event, dict) or type(event.get("id")) is not int:
        raise LineupError("Next gameweek unavailable; save disabled.")
    try:
        deadline = datetime.fromisoformat(event["deadline_time"].replace("Z", "+00:00"))
        seconds = (deadline - datetime.now(timezone.utc)).total_seconds()
    except (KeyError, TypeError, ValueError, AttributeError):
        raise LineupError("Deadline unavailable; save disabled.") from None
    if seconds <= 60:
        raise LineupError("Deadline is too close or has passed; refresh after the update.")
    chips = data.get("chips")
    if not isinstance(chips, list) or not chips:
        raise LineupError("Chip state unavailable; save disabled.")
    if any(not isinstance(c,dict) or c.get("is_pending") is True for c in chips):
        raise LineupError("Pending or malformed chip state; use the official site.")
    allowed = ("available", "played", "unavailable", "active") if allow_active else ("available", "played", "unavailable")
    if any(c.get("status_for_entry") not in allowed for c in chips):
        raise LineupError("Active or unknown chip state; use the official site.")
    active = [c for c in chips if c.get("status_for_entry") == "active"]
    if len(active)>1 or any(c.get("name") not in ("3xc","bboost","wildcard","freehit") or type(c.get("number")) is not int or not isinstance(c.get("start_event"),int) or not isinstance(c.get("stop_event"),int) or not c["start_event"] <= event["id"] <= c["stop_event"] for c in active):
        raise LineupError("Active chip identity or event unavailable.")
    return (event["id"], event["deadline_time"],
            sorted((str(c.get("name")), str(c.get("number")), c["status_for_entry"]) for c in chips))

def active_code(guard):
    active = [name for name,number,status in guard[2] if status=="active"]
    return active[0] if active else None

def lineup_chip_policy(data, expected_active, cancel, enabled, enable_active_transfer=False):
    guard = event_guard(data, allow_active=enabled)
    active = active_code(guard)
    if active != expected_active:
        raise LineupError("Chip state changed. Refresh Pick Team.")
    if active in TRANSFER_CHIPS and (not enable_active_transfer or confirmed_transfer_chip(data)!=active):
        raise LineupError("Active transfer-chip state not confirmed or experimental mode disabled.")
    if cancel and (not enabled or active not in ("3xc","bboost")):
        raise LineupError("Only an active Triple Captain or Bench Boost can be cancelled here.")
    return guard, active

def equivalent(left, right):
    return (set(left["order"][:11]) == set(right["order"][:11])
            and left["order"][11:] == right["order"][11:]
            and left["captain"] == right["captain"] and left["vice"] == right["vice"])

class LineupSaver:
    def __init__(self, client, enabled=False, clock=monotonic, enable_chips=False, enable_active_transfer=False):
        self.client = client
        self.enabled = enabled
        self.clock = clock
        self.enable_chips = enable_chips
        self.enable_active_transfer = enable_active_transfer
        self.pending = None

    def review(self, original, draft, expected_active=None, cancel=False):
        self.pending = None
        if not self.enabled:
            return preview(self.client.dashboard()["picks"], original, draft)
        entry, data = self.client.fresh_lineup_context()
        result = preview(data["picks"], original, draft)
        try:
            guard, active = lineup_chip_policy(data, expected_active, cancel, self.enable_chips, self.enable_active_transfer)
        except LineupError as exc:
            return {**result, "save_blocked": str(exc)}
        if equivalent(original, draft) and not cancel:
            return {**result, "save_blocked": "No effective changes."}
        ticket = secrets.token_urlsafe(24)
        self.pending = (ticket, self.clock() + 120, entry, guard, original, draft, active, cancel)
        return {**result, "ticket": ticket, "gameweek": guard[0], "active_chip":active, "cancel_chip":cancel}

    def save(self, ticket, confirmed, expected_active=None, cancel=False):
        if not self.enabled or confirmed is not True:
            raise LineupError("Explicit confirmation and write mode are required.")
        pending = self.pending
        if pending is None or not secrets.compare_digest(ticket.encode(), pending[0].encode()):
            raise LineupError("Review expired or missing. Review again.")
        self.pending = None  # consume before any write; never replay
        _, expires, entry, guard, original, draft, active, reviewed_cancel = pending
        if expected_active != active or cancel != reviewed_cancel:
            raise LineupError('Confirmed chip action does not match review.')
        if self.clock() >= expires:
            raise LineupError("Review expired. Review again.")
        current_entry, data = self.client.fresh_lineup_context()
        if current_entry != entry or lineup_chip_policy(data, active, cancel, self.enable_chips, self.enable_active_transfer)[0] != guard:
            raise LineupError("Account, gameweek or chip state changed. Review again.")
        result = preview(data["picks"], original, draft)
        try:
            self.client.submit_lineup_once(entry, result["picks"], chip=None if cancel or active in TRANSFER_CHIPS else active)
            check_entry, check = self.client.fresh_lineup_context()
            if check_entry != entry or not equivalent(current_selection(check["picks"]), draft):
                raise SaveUnknown()
            after = event_guard(check, allow_active=self.enable_chips)
            if cancel:
                # Other chips may become available again. The exact cancelled
                # instance must return to available and no chip may be active.
                previous = next(row for row in guard[2] if row[2]=="active")
                if after[:2]!=guard[:2] or active_code(after) is not None or (previous[0],previous[1],"available") not in after[2]:
                    raise SaveUnknown()
            elif after != guard or (active in TRANSFER_CHIPS and confirmed_transfer_chip(check)!=active):
                raise SaveUnknown()
        except Exception:
            raise SaveUnknown("Save outcome not verified. Refresh or check the official site; do not retry blindly.") from None
        return {"status": "saved_verified", "gameweek": guard[0], "formation": result["formation"],
                "captain": result["captain"], "vice": result["vice"],
                "active_chip":None if cancel else active, "cancelled_chip":active if cancel else None}

def mock():
    from lineup import fixture
    from datetime import timedelta
    original = current_selection(fixture())
    draft = {**original, "captain": 10, "vice": 9}
    class Fake:
        writes = 0
        picks = fixture()
        def fresh_lineup_context(self):
            return 42, {"picks": self.picks,
                        "lineup_event": {"id": 15, "deadline_time": "2099-01-01T12:00:00Z"},
                        "chips": [{"name":"3xc","number":1,"status_for_entry":"available"}]}
        def submit_lineup_once(self, entry, picks, chip=None):
            assert entry == 42
            self.writes += 1
            self.picks = [{**next(p for p in self.picks if p["element"] == row["element"]), **row}
                          for row in picks]
    client = Fake()
    saver = LineupSaver(client, True)
    ticket = saver.review(original, draft)["ticket"]
    try:
        saver.save(ticket, False)
    except LineupError:
        pass
    else:
        raise AssertionError("Unconfirmed write accepted")
    assert client.writes == 0
    assert saver.save(ticket, True)["status"] == "saved_verified"
    try:
        saver.save(ticket, True)
    except LineupError:
        pass
    else:
        raise AssertionError("Replay accepted")
    assert client.writes == 1
    new = current_selection(client.picks)
    ticket = saver.review(new, original)["ticket"]
    client.picks = fixture()
    try:
        saver.save(ticket, True)
    except LineupError:
        pass
    else:
        raise AssertionError("Stale save accepted")
    assert client.writes == 1
    class ActiveFake(Fake):
        def __init__(self, code):
            self.picks=fixture()
            self.writes=0
            self.row={"name":code,"number":1,"status_for_entry":"active","start_event":1,"stop_event":19}
        def fresh_lineup_context(self):
            entry,data=super().fresh_lineup_context()
            data["chips"]=[dict(self.row)]
            return entry,data
        def submit_lineup_once(self,entry,picks,chip=None):
            assert chip in (None,self.row["name"])
            self.row["status_for_entry"]="active" if chip else "available"
            super().submit_lineup_once(entry,picks,chip)
    for code in ("3xc","bboost"):
        c=ActiveFake(code)
        s=LineupSaver(c,True,enable_chips=True)
        assert "save_blocked" in s.review(original,draft)
        result=s.review(original,draft,expected_active=code)
        assert s.save(result["ticket"],True,expected_active=code)["active_chip"]==code
        result=s.review(draft,draft,expected_active=code,cancel=True)
        assert s.save(result["ticket"],True,expected_active=code,cancel=True)["cancelled_chip"]==code
        assert c.writes==2 and c.row["status_for_entry"]=="available"
    class TransferChipFake(ActiveFake):
        def fresh_lineup_context(self):
            entry,data=super().fresh_lineup_context()
            data["chips"][0].update(chip_type="transfer",is_pending=False)
            data["transfers"]={"status":"unlimited"}
            return entry,data
        def submit_lineup_once(self,entry,picks,chip=None):
            assert chip is None
            Fake.submit_lineup_once(self,entry,picks,chip)
    for code in TRANSFER_CHIPS:
        c=TransferChipFake(code)
        assert "save_blocked" in LineupSaver(c,True,enable_chips=True).review(original,draft,expected_active=code)
        s=LineupSaver(c,True,enable_chips=True,enable_active_transfer=True)
        assert "save_blocked" in s.review(original,original,expected_active=code,cancel=True)
        q=s.review(original,draft,expected_active=code)
        assert s.save(q["ticket"],True,expected_active=code)["active_chip"]==code
        assert c.writes==1
    print("PASS: confirmation, one-use review, stale state, chip preservation and cancellation")

if __name__ == "__main__":
    mock()
