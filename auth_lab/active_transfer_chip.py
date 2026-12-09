"""Conservative recognition of confirmed transfer-chip state.

An active chip is not an activation request. Pending/ambiguous state cannot be
used to authorize any active-transfer-chip write.
"""
TRANSFER_CHIPS = ("wildcard", "freehit")
LABELS = {"wildcard": "Wildcard", "freehit": "Free Hit"}

def confirmed_transfer_chip(data):
    event = data.get("lineup_event") or {}
    gw = event.get("id")
    chips = data.get("chips")
    if type(gw) is not int or not isinstance(chips, list) or not chips:
        return None
    if any(not isinstance(c, dict) or c.get("is_pending") is True or
           c.get("status_for_entry") not in ("available", "played", "unavailable", "active")
           for c in chips):
        return None
    active = [c for c in chips if c.get("status_for_entry") == "active"]
    if len(active) != 1:
        return None
    c = active[0]
    if (c.get("name") not in TRANSFER_CHIPS or c.get("chip_type") != "transfer"
        or c.get("is_pending") is not False or type(c.get("number")) is not int
        or type(c.get("start_event")) is not int or type(c.get("stop_event")) is not int
        or not c["start_event"] <= gw <= c["stop_event"]
        or (data.get("transfers") or {}).get("status") != "unlimited"):
        return None
    return c["name"]
