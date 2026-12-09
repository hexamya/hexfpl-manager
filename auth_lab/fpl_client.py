"""FPL API facade. Session manager owns authentication and refresh.

All price fields use the API's integer tenths of a million pounds.
Unknown or unavailable fields stay None. The optional lineup write is one-shot.
"""
from time import monotonic

API = "https://fantasy.premierleague.com/api/"


class APIError(RuntimeError):
    pass


def require(value, kind, label):
    if not isinstance(value, kind):
        raise APIError("Unexpected schema: " + label)
    return value


def integer(value):
    return value if type(value) is int else None


def fields(obj, keys):
    return {key: obj.get(key) for key in keys}


class FPLClient:
    def __init__(self, manager, clock=monotonic, bootstrap_ttl=300):
        self.manager = manager
        self.clock = clock
        self.bootstrap_ttl = bootstrap_ttl
        self._bootstrap = None
        self._bootstrap_until = 0.

    def _get(self, path, private=False, kind=dict):
        headers = {}
        if private:
            headers["X-API-Authorization"] = "Bearer " + self.manager.access_token()
        response = self.manager.http.get(API + path, headers=headers, allow_redirects=False)
        if response.status_code != 200:
            raise APIError("FPL GET failed: HTTP " + str(response.status_code))
        try:
            data = response.json()
        except ValueError:
            raise APIError("FPL returned non-JSON data") from None
        return require(data, kind, "response")

    def bootstrap(self):
        if self._bootstrap is None or self.clock() >= self._bootstrap_until:
            self._bootstrap = self._get("bootstrap-static/")
            self._bootstrap_until = self.clock() + self.bootstrap_ttl
        return self._bootstrap

    def own_entry(self):
        me = self._get("me/", private=True)
        player = require(me.get("player"), dict, "player")
        entry = integer(player.get("entry"))
        if entry is None or entry <= 0:
            raise APIError("No authenticated FPL entry")
        return entry

    def _catalog(self):
        bootstrap = self.bootstrap()
        players = {row["id"]: row for row in require(bootstrap.get("elements"), list, "elements")}
        clubs = {row["id"]: row for row in require(bootstrap.get("teams"), list, "teams")}
        positions = {row["id"]: row for row in require(bootstrap.get("element_types"), list, "element_types")}
        return players, clubs, positions

    def dashboard(self):
        return self._dashboard_for_entry(self.own_entry())

    def _dashboard_for_entry(self, entry):
        team = self._get(f"my-team/{entry}/", private=True)
        profile = self._get(f"entry/{entry}/")
        players, clubs, positions = self._catalog()
        picks = []
        for pick in require(team.get("picks"), list, "picks"):
            require(pick, dict, "pick")
            player = players.get(pick.get("element"), {})
            club = clubs.get(player.get("team"), {})
            position = positions.get(player.get("element_type"), {})
            picks.append({
                **fields(pick, ("element", "position", "is_captain", "is_vice_captain",
                                "purchase_price", "selling_price")),
                "name": player.get("web_name"),
                "club": club.get("short_name"),
                "club_id": integer(player.get("team")),
                "role": position.get("singular_name_short"),
                "current_price": integer(player.get("now_cost")),
                "availability": player.get("status"),
            })
        picks.sort(key=lambda row: integer(row["position"]) or 999)
        transfer = require(team.get("transfers") or {}, dict, "transfers")
        limit, made = integer(transfer.get("limit")), integer(transfer.get("made"))
        chips = team.get("chips")
        if chips is not None:
            require(chips, list, "chips")
            chips = [fields(require(chip, dict, "chip"),
                            ("name", "status_for_entry", "number", "start_event",
                             "stop_event", "played_by_entry", "chip_type", "is_pending")) for chip in chips]
        events = self.bootstrap().get("events", [])
        next_events = [e for e in events if isinstance(e, dict) and e.get("is_next") is True] if isinstance(events, list) else []
        return {
            "lineup_event": fields(next_events[0], ("id", "deadline_time")) if len(next_events) == 1 else None,
            "profile": fields(profile, ("name", "summary_overall_points", "summary_overall_rank",
                                        "summary_event_points", "current_event")),
            "picks": picks,
            "transfers": {
                "bank": integer(transfer.get("bank")),
                "squad_value": integer(transfer.get("value")),
                "limit": limit,
                "made": made,
                "remaining_free_estimate": max(0, limit - made) if limit is not None and made is not None else None,
                "cost_per_extra_transfer": 4 if transfer.get("status") in ("cost", "limited") else None,
                "reported_transfer_cost": integer(transfer.get("cost")),
                "status": transfer.get("status"),
            },
            "chips": chips,
        }

    def fresh_lineup_context(self):
        # Do not reuse the five-minute bootstrap cache around a deadline.
        self._bootstrap = None
        entry = self.own_entry()
        return entry, self._dashboard_for_entry(entry)

    def submit_lineup_once(self, entry, picks, chip=None):
        if chip not in (None, "3xc", "bboost"):
            raise APIError("Invalid lineup chip")
        if type(entry) is not int or entry <= 0:
            raise APIError("Invalid entry")
        response = self.manager.http.post(
            API + f"my-team/{entry}/",
            headers={"X-API-Authorization": "Bearer " + self.manager.access_token()},
            json={"chip": chip, "picks": picks},
            allow_redirects=False,
        )
        if response.status_code not in (200, 204):
            raise APIError("Lineup POST failed: HTTP " + str(response.status_code))

    def transfer_market(self):
        return self.fresh_transfer_context()[1]

    def fresh_transfer_context(self):
        from transfer_plan import fingerprint
        entry, data = self.fresh_lineup_context()
        players, clubs, positions = self._catalog()
        data["players"] = [{
            "element": row["id"], "name": row.get("web_name"),
            "club_id": integer(row.get("team")),
            "club": clubs.get(row.get("team"), {}).get("short_name"),
            "role": positions.get(row.get("element_type"), {}).get("singular_name_short"),
            "current_price": integer(row.get("now_cost")),
            "availability": row.get("status"),
            "total_points": integer(row.get("total_points")),
            "selected_by_percent": row.get("selected_by_percent"),
            "form": row.get("form"),
        } for row in players.values()]
        data["baseline"] = fingerprint(data)
        return entry, data

    def submit_transfers_once(self, entry, event, transfers, chip=None):
        if chip not in (None, "wildcard", "freehit"):
            raise APIError("Invalid transfer chip")
        if type(entry) is not int or entry <= 0 or type(event) is not int or event <= 0:
            raise APIError("Invalid entry or event")
        response = self.manager.http.post(
            API + "transfers/",
            headers={"X-API-Authorization": "Bearer " + self.manager.access_token()},
            json={"confirmed": True, "entry": entry, "event": event,
                  "transfers": transfers, "chip": chip},
            allow_redirects=False,
        )
        if response.status_code not in (200, 201, 204):
            raise APIError("Transfer POST failed: HTTP " + str(response.status_code))

    def history(self):
        entry = self.own_entry()
        data = self._get(f"entry/{entry}/history/")
        return {
            "current": [fields(row, ("event", "points", "total_points", "rank", "overall_rank",
                                     "event_transfers", "event_transfers_cost", "points_on_bench",
                                     "bank", "value"))
                        for row in require(data.get("current"), list, "current history")],
            "chips": [fields(row, ("name", "event")) for row in require(data.get("chips", []), list, "history chips")],
        }

    def transfers(self):
        entry = self.own_entry()
        rows = self._get(f"entry/{entry}/transfers/", kind=list)
        players, _, _ = self._catalog()
        return [{
            **fields(row, ("event", "element_in", "element_out", "element_in_cost", "element_out_cost")),
            "player_in": players.get(row.get("element_in"), {}).get("web_name"),
            "player_out": players.get(row.get("element_out"), {}).get("web_name"),
        } for row in rows]


def price(value):
    return "?" if value is None else f"£{value / 10:.1f}m"


def show_dashboard(data):
    profile, transfers = data["profile"], data["transfers"]
    print("Team:", profile["name"] or "?")
    print("Overall points:", profile["summary_overall_points"], "| Rank:", profile["summary_overall_rank"])
    print("Bank:", price(transfers["bank"]), "| Squad value:", price(transfers["squad_value"]))
    print("Transfer limit:", transfers["limit"], "| Made:", transfers["made"],
          "| Estimated free remaining:", transfers["remaining_free_estimate"])
    print("Points per extra transfer:", transfers["cost_per_extra_transfer"])
    print("Squad:", len(data["picks"]))
    for pick in data["picks"]:
        flag = " (C)" if pick["is_captain"] else " (VC)" if pick["is_vice_captain"] else ""
        print(f'{pick["position"]:>2}  {pick["role"] or "?"}  {pick["name"] or "Unknown"}'
              f'{flag}  {pick["club"] or "?"}  Buy {price(pick["purchase_price"])}'
              f'  Sell {price(pick["selling_price"])}')
    if data["chips"] is None:
        print("Chip state unavailable")
    else:
        for chip in data["chips"]:
            print("Chip:", chip["name"], "| Status:", chip["status_for_entry"], "| Number:", chip["number"])


def mock():
    class Response:
        status_code = 200
        def __init__(self, body):
            self.body = body
        def json(self):
            return self.body

    class HTTP:
        def __init__(self):
            self.calls = []
        def get(self, url, **kwargs):
            assert kwargs["allow_redirects"] is False
            path = url.removeprefix(API)
            self.calls.append(path)
            assert kwargs["headers"] == ({"X-API-Authorization": "Bearer dummy"}
                                        if path in ("me/", "my-team/42/") else {})
            fixtures = {
                "me/": {"player": {"entry": 42, "email": "not-exported"}},
                "my-team/42/": {"picks": [{"element": 10, "position": 1, "is_captain": True,
                                           "purchase_price": 85, "selling_price": 86}],
                                "transfers": {"bank": 15, "value": 1005, "limit": 2, "made": 1, "cost": 0, "status": "cost"},
                                "chips": [{"name": "wildcard", "status_for_entry": "available"}]},
                "entry/42/": {"name": "Mock team", "summary_overall_points": 999, "summary_overall_rank": 100},
                "bootstrap-static/": {"elements": [{"id": 10, "web_name": "Mock player", "team": 1,
                                                   "element_type": 2, "now_cost": 87}],
                                      "teams": [{"id": 1, "short_name": "TST"}],
                                      "element_types": [{"id": 2, "singular_name_short": "DEF"}]},
                "entry/42/history/": {"current": [{"event": 1, "points": 60}], "chips": []},
                "entry/42/transfers/": [{"event": 2, "element_in": 10, "element_out": 11}],
            }
            return Response(fixtures[path])

    class Manager:
        http = HTTP()
        def access_token(self):
            return "dummy"

    manager = Manager()
    client = FPLClient(manager)
    data = client.dashboard()
    assert data["picks"][0]["name"] == "Mock player"
    assert data["picks"][0]["selling_price"] == 86
    assert data["transfers"]["remaining_free_estimate"] == 1
    assert data["transfers"]["cost_per_extra_transfer"] == 4
    assert data["transfers"]["reported_transfer_cost"] == 0
    assert "not-exported" not in str(data)
    assert client.history()["current"][0]["points"] == 60
    assert client.transfers()[0]["player_in"] == "Mock player"
    assert manager.http.calls.count("bootstrap-static/") == 1
    print("PASS: own entry, dashboard joins, transfer fields, history, private headers and bootstrap cache")


if __name__ == "__main__":
    mock()
