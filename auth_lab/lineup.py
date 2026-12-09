"""Local lineup validation only; no upstream mutation."""
from collections import Counter

ROLES = ("GKP", "DEF", "MID", "FWD")

class LineupError(ValueError):
    pass

def current_selection(picks):
    ordered = sorted(picks, key=lambda p: p["position"])
    if len(ordered) != 15 or [p["position"] for p in ordered] != list(range(1,16)):
        raise LineupError("Current squad positions unavailable.")
    ids = [p["element"] for p in ordered]
    captains = [p["element"] for p in ordered if p["is_captain"]]
    deputies = [p["element"] for p in ordered if p["is_vice_captain"]]
    if len(set(ids)) != 15 or len(captains) != 1 or len(deputies) != 1:
        raise LineupError("Current squad or captaincy unavailable.")
    return {"order": ids, "captain": captains[0], "vice": deputies[0]}

def preview(picks, original, draft):
    if original != current_selection(picks):
        raise LineupError("Your live team changed. Refresh and start a new draft.")
    by_id = {p["element"]: p for p in picks}
    order = draft["order"]
    if len(order) != 15 or len(set(order)) != 15 or set(order) != set(by_id):
        raise LineupError("Draft must contain exactly the current 15 players.")
    if any(p["role"] not in ROLES for p in picks):
        raise LineupError("Unknown player position.")
    xi = order[:11]
    counts = Counter(by_id[i]["role"] for i in xi)
    if not (counts["GKP"] == 1 and counts["DEF"] >= 3 and counts["MID"] >= 2 and counts["FWD"] >= 1):
        raise LineupError("Invalid starting XI formation.")
    if by_id[order[11]]["role"] != "GKP" or any(by_id[i]["role"] == "GKP" for i in order[12:]):
        raise LineupError("Reserve goalkeeper must occupy the goalkeeper bench slot.")
    captain, vice = draft["captain"], draft["vice"]
    if captain == vice or captain not in xi or vice not in xi:
        raise LineupError("Choose two different starters as captain and vice-captain.")
    xi = sorted(xi, key=lambda i: ROLES.index(by_id[i]["role"]))
    normalized = xi + order[11:]
    return {"status": "preview_only",
            "formation": f'{counts["DEF"]}-{counts["MID"]}-{counts["FWD"]}',
            "captain": by_id[captain].get("name"), "vice": by_id[vice].get("name"),
            "bench": [by_id[i].get("name") for i in normalized[11:]],
            "picks": [{"element": i, "position": n, "is_captain": i == captain,
                       "is_vice_captain": i == vice} for n,i in enumerate(normalized,1)]}

def fixture():
    roles = ["GKP"]+["DEF"]*3+["MID"]*4+["FWD"]*3+["GKP","MID","DEF","DEF"]
    return [{"element": i, "position": i, "role": role, "name": f"Player {i}",
             "is_captain": i==9, "is_vice_captain": i==10} for i,role in enumerate(roles,1)]

def mock():
    picks=fixture()
    original=current_selection(picks)
    order=original["order"][:]
    order[4],order[12]=order[12],order[4]
    draft={"order":order,"captain":10,"vice":9}
    assert preview(picks,original,draft)["formation"]=="3-4-3"
    def reject(bad, baseline=original):
        try:
            preview(picks,baseline,bad)
        except LineupError:
            return
        raise AssertionError("Invalid draft accepted")
    reject({**draft,"captain":12})
    reject({**draft,"vice":10})
    reject({**draft,"order":order[:-1]+[99]})
    reject({**draft,"order":order[:-1]+[1]})
    bad=order[:]
    bad[1],bad[12]=bad[12],bad[1]
    reject({**draft,"order":bad})
    bad=order[:]
    bad[11],bad[12]=bad[12],bad[11]
    reject({**draft,"order":bad})
    reject(draft,{**original,"captain":8})
    print("PASS: formation, squad membership, captaincy, bench and stale draft validation")

if __name__ == "__main__":
    mock()
