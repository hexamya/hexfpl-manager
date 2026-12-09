"""Opt-in lineup submission, with a fresh preflight and read-back.

The unofficial API contract is based on a community implementation.
No transfers or chip activation; no retries on ambiguous writes.
"""
from datetime import datetime, timezone
from time import monotonic
import secrets

from lineup import current_selection, preview, LineupError

class SaveUnknown(RuntimeError):
    pass

def event_guard(data):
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
    if any(c.get("status_for_entry") not in ("available", "played", "unavailable") for c in chips):
        raise LineupError("Active or unknown chip state; use the official site.")
    return (event["id"], event["deadline_time"],
            sorted((str(c.get("name")), str(c.get("number")), c["status_for_entry"]) for c in chips))

def equivalent(left, right):
    return (set(left["order"][:11]) == set(right["order"][:11])
            and left["order"][11:] == right["order"][11:]
            and left["captain"] == right["captain"] and left["vice"] == right["vice"])

class LineupSaver:
    def __init__(self, client, enabled=False, clock=monotonic):
        self.client = client
        self.enabled = enabled
        self.clock = clock
        self.pending = None

    def review(self, original, draft):
        self.pending = None
        if not self.enabled:
            return preview(self.client.dashboard()["picks"], original, draft)
        entry, data = self.client.fresh_lineup_context()
        result = preview(data["picks"], original, draft)
        try:
            guard = event_guard(data)
        except LineupError as exc:
            return {**result, "save_blocked": str(exc)}
        if equivalent(original, draft):
            return {**result, "save_blocked": "No effective changes."}
        ticket = secrets.token_urlsafe(24)
        self.pending = (ticket, self.clock() + 120, entry, guard, original, draft)
        return {**result, "ticket": ticket, "gameweek": guard[0]}

    def save(self, ticket, confirmed):
        if not self.enabled or confirmed is not True:
            raise LineupError("Explicit confirmation and write mode are required.")
        pending = self.pending
        if pending is None or not secrets.compare_digest(ticket.encode(), pending[0].encode()):
            raise LineupError("Review expired or missing. Review again.")
        self.pending = None  # consume before any write; never replay
        _, expires, entry, guard, original, draft = pending
        if self.clock() >= expires:
            raise LineupError("Review expired. Review again.")
        current_entry, data = self.client.fresh_lineup_context()
        if current_entry != entry or event_guard(data) != guard:
            raise LineupError("Account, gameweek or chip state changed. Review again.")
        result = preview(data["picks"], original, draft)
        try:
            self.client.submit_lineup_once(entry, result["picks"])
            check_entry, check = self.client.fresh_lineup_context()
            if check_entry != entry or not equivalent(current_selection(check["picks"]), draft):
                raise SaveUnknown()
            if event_guard(check) != guard:
                raise SaveUnknown()
        except Exception:
            raise SaveUnknown("Save outcome not verified. Refresh or check the official site; do not retry blindly.") from None
        return {"status": "saved_verified", "gameweek": guard[0], "formation": result["formation"],
                "captain": result["captain"], "vice": result["vice"]}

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
        def submit_lineup_once(self, entry, picks):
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
    print("PASS: confirmation, one-use review, stale state and verified read-back")

if __name__ == "__main__":
    mock()
