"""Offline integration tests: actual FastAPI routes, synthetic FPL account.

No network, real credentials, or real FPL operations.
Run: python auth_lab/test_integration.py
"""
from copy import deepcopy
import unittest
from fastapi.testclient import TestClient
from lineup import fixture, current_selection
from transfer_plan import fingerprint
from web_server import create_app

HEADERS={"X-HexFPL-UI-Key":"integration-key"}
MOVE={"out_id":5,"in_id":99,"expected_price":65}

class Fake:
    def __init__(self):
        self.writes=[]
        self.fail=False
        self.data={
            "picks":[{**p,"club_id":(p["element"]-1)//3+1,"selling_price":50} for p in fixture()],
            "players":[{"element":99,"name":"Replacement","role":"MID","club_id":6,
                        "current_price":65,"availability":"a"}],
            "transfers":{"bank":20,"limit":2,"made":0,"cost_per_extra_transfer":4,"status":"cost"},
            "chips":[{"name":c,"number":1,"status_for_entry":"available",
                      "start_event":1,"stop_event":19,"is_pending":False,
                      "chip_type":"team" if c in ("3xc","bboost") else "transfer"}
                     for c in ("3xc","bboost","wildcard","freehit")],
            "lineup_event":{"id":15,"deadline_time":"2099-01-01T00:00:00Z"},
            "profile":{"name":"Offline demo"},
        }
    def dashboard(self):
        return deepcopy(self.data)
    def fresh_lineup_context(self):
        return 42,self.dashboard()
    fresh_transfer_context=fresh_lineup_context
    def transfer_market(self):
        data=self.dashboard()
        data["baseline"]=fingerprint(data)
        return data
    def submit_lineup_once(self,entry,picks,chip=None):
        assert entry==42
        self.writes.append(("lineup",chip))
        if self.fail:
            raise TimeoutError("Ambiguous synthetic response")
        self.data["picks"]=[{**next(p for p in self.data["picks"] if p["element"]==row["element"]),**row} for row in picks]
        for c in self.data["chips"]:
            if c["chip_type"]=="team":
                if c["name"]==chip:
                    c["status_for_entry"]="active"
                elif c["status_for_entry"]=="active":
                    c["status_for_entry"]="available"
    def submit_transfers_once(self,entry,event,payload,chip=None):
        assert entry==42 and event==15
        self.writes.append(("transfer",chip))
        assert payload==[{"element_out":5,"element_in":99,"purchase_price":65,"selling_price":50}]
        if self.fail:
            raise TimeoutError("Ambiguous synthetic response")
        self.data["picks"]=[p for p in self.data["picks"] if p["element"]!=5]+[
            {**self.data["players"][0],"selling_price":65}]
        self.data["transfers"]["bank"]=5
        self.data["transfers"]["made"]+=1
        if chip:
            next(c for c in self.data["chips"] if c["name"]==chip)["status_for_entry"]="active"
            self.data["transfers"].update(status="unlimited",limit=None,cost_per_extra_transfer=None)
    def history(self):
        return {"current":[],"chips":[]}
    def transfers(self):
        return []

class Integration(unittest.TestCase):
    def setUp(self):
        self.fake=Fake()
        self.http=TestClient(create_app(self.fake,"integration-key",enable_save=True,
                     enable_transfers=True,allow_paid=True,enable_chips=True,enable_active_transfer=True))
        self.addCleanup(self.http.close)
    def post(self,path,body):
        return self.http.post(path,json=body,headers=HEADERS)
    def lineup(self,**kwargs):
        original=current_selection(self.fake.data["picks"])
        draft={**original,"captain":original["vice"],"vice":original["captain"]}
        return self.post("/api/lineup/preview",{"original":original,"draft":draft,**kwargs})
    def market(self,**kwargs):
        return self.post("/api/market/preview",{"baseline":fingerprint(self.fake.data),"moves":[MOVE],**kwargs})
    def ticket(self,response):
        self.assertEqual(response.status_code,200,response.text)
        return response.json()["ticket"]
    def test_lineup_and_replay(self):
        ticket=self.ticket(self.lineup())
        payload={"ticket":ticket,"confirmed":True}
        self.assertEqual(self.post("/api/lineup/save",payload).json()["status"],"saved_verified")
        self.assertEqual(self.post("/api/lineup/save",payload).status_code,400)
        self.assertEqual(self.fake.writes,[("lineup",None)])
    def test_cross_feature_review_invalidates_old_ticket(self):
        old=self.ticket(self.lineup())
        self.ticket(self.market())
        self.assertEqual(self.post("/api/lineup/save",{"ticket":old,"confirmed":True}).status_code,400)
        self.assertEqual(self.fake.writes,[])
    def test_ambiguous_write_blocks_other_operations(self):
        ticket=self.ticket(self.lineup())
        self.fake.fail=True
        self.assertEqual(self.post("/api/lineup/save",{"ticket":ticket,"confirmed":True}).status_code,409)
        self.assertEqual(self.market().status_code,409)
        self.assertEqual(self.lineup(chip="3xc").status_code,409)
        self.assertEqual(self.http.get("/api/dashboard",headers=HEADERS).status_code,200)
        self.assertEqual(len(self.fake.writes),1)
    def test_paid_quote_requires_exact_hit(self):
        self.fake.data["transfers"]["made"]=2
        ticket=self.ticket(self.market())
        self.assertEqual(self.post("/api/market/save",{"ticket":ticket,"confirmed":True,"expected_hit":0}).status_code,400)
        self.assertEqual(self.fake.writes,[])
        ticket=self.ticket(self.market())
        result=self.post("/api/market/save",{"ticket":ticket,"confirmed":True,"expected_hit":4})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["bank_after"],5)
        self.assertEqual(result.json()["additional_hit_estimate"],4)
    def test_unconfirmed_and_wrong_key_never_write(self):
        ticket=self.ticket(self.market())
        payload={"ticket":ticket,"confirmed":True,"expected_hit":0}
        self.assertEqual(self.http.post("/api/market/save",json=payload).status_code,401)
        self.assertEqual(self.post("/api/market/save",{**payload,"confirmed":False}).status_code,400)
        self.assertEqual(self.fake.writes,[])
    def test_chip_activate_and_cancel(self):
        ticket=self.ticket(self.lineup(chip="3xc"))
        result=self.post("/api/chip/save",{"ticket":ticket,"confirmed":True,"expected_chip":"3xc"})
        self.assertEqual(result.status_code,200,result.text)
        ticket=self.ticket(self.lineup(expected_active="3xc",cancel_chip=True))
        result=self.post("/api/lineup/save",{"ticket":ticket,"confirmed":True,"expected_active":"3xc","cancel_chip":True})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["cancelled_chip"],"3xc")
        self.assertEqual(self.fake.writes,[("lineup","3xc"),("lineup",None)])
    def test_active_freehit_transfer_and_pending_block(self):
        c=next(c for c in self.fake.data["chips"] if c["name"]=="freehit")
        c["status_for_entry"]="active"
        self.fake.data["transfers"].update(status="unlimited",limit=None,cost_per_extra_transfer=None)
        c["is_pending"]=True
        self.assertNotIn("ticket",self.market(expected_active="freehit").json())
        c["is_pending"]=False
        ticket=self.ticket(self.market(expected_active="freehit"))
        result=self.post("/api/market/save",{"ticket":ticket,"confirmed":True,"expected_hit":0,"expected_active":"freehit"})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["active_transfer_chip"],"freehit")
        self.assertEqual(self.fake.writes,[("transfer",None)])

if __name__=="__main__":
    unittest.main(verbosity=2)
