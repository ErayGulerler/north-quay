import base64
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import documents as docs
import domain
import store
from delivery import deliver
from review import analyze,authorized_tools,validate
from webapi import handle,session
from worker import process
from storage_fixture import isolated_storage

class Desk(unittest.TestCase):
    def setUp(self):
        isolated_storage(self)
        domain.seed_all()
    def view(self):
        return domain.view("harbour","NQ")
    def cmd(self,op,role="senior",**params):
        return domain.command("harbour","NQ",role+".demo",op,params)
    def answer(self):
        self.cmd("answer","engineer",reason="IST-17 witnessed on July 13 by Mira for NQ-01. Cause unassessed.")
    def decide(self,rev=None):
        self.cmd("decide",reason="Refer coverage pending damage and reserve lender confirmation",revision=rev if rev is not None else self.view()["buildings"]["A"]["rev"])
    def http(self,url,actor="senior.demo",data=None):
        headers={"cookie":"quay="+session(actor),"content-type":"application/json","host":"test"}
        return handle("GET" if data is None else "POST",url,headers,json.dumps(data).encode())
    def test_scoped_schedule_and_lender(self):
        c=self.view()
        a,b=c["buildings"].values()
        self.assertEqual((a["status"],b["status"]),("Review required","Provisionally approved"))
        self.assertEqual([c["evidence"][d["ref"]]["location"] for d in a["dates"]],["Milestones!C2"]*2)
        self.assertEqual(a["tasks"]["lender"]["evidence"],domain.refs(c,"lender","A"))
        self.assertIn("service.A",a["decisions"][0]["dependencies"])
    def test_formatting_does_not_invalidate(self):
        before=self.view()
        self.cmd("ingest",type="format")
        for b in "AB":
            for k in ("rev","tasks","status"):
                self.assertEqual(before["buildings"][b][k],self.view()["buildings"][b][k])
    def test_shared_condition_reopens_both(self):
        before=self.view()
        self.cmd("ingest",type="shared")
        for b in "AB":
            self.assertEqual(self.view()["buildings"][b]["rev"],before["buildings"][b]["rev"]+1)
            self.assertEqual(self.view()["buildings"][b]["status"],"Review required")
    def test_stale_rejected_and_pending_enforced(self):
        self.answer()
        rev=self.view()["buildings"]["A"]["rev"]
        self.cmd("ingest",type="amend")
        with self.assertRaisesRegex(store.Problem,"stale"):self.decide(rev)
        with self.assertRaisesRegex(store.Problem,"index"):self.decide()
        doc=next(d for d in self.view()["docs"].values() if d["name"]=="E02.pdf")
        self.cmd("index",doc=doc["id"])
        self.decide()
        c=self.view()
        self.assertEqual(c["buildings"]["A"]["decisions"][-1]["actor"],"senior.demo")
        self.assertIn(doc["evidence"][0],c["buildings"]["A"]["decisions"][-1]["evidence"])
        self.assertNotIn(doc["evidence"][0],c["buildings"]["B"]["snapshot"])
    def test_referral_not_coverage_confirmation(self):
        c=self.view()
        result=analyze(c,"A")
        f=result["finding"]
        self.assertEqual(f["next_action"],"Refer to underwriter")
        self.assertIn("causation",f["missing_condition"])
        self.assertEqual(len(result["trace"]),4)
        self.assertIn(c["buildings"]["A"]["wording"]["applicable_dsu"][0],f["evidence_ids"])
        with self.assertRaisesRegex(store.Problem,"commission"):self.decide()
    def test_correction_survives_worker_and_disputes_source(self):
        self.cmd("correct",value="2028-07-14",reason="Reconciled the broker telephone note.")
        process("harbour","NQ")
        self.cmd("ingest",type="format")
        c=self.view()
        self.assertEqual(c["corrections"]["A"]["value"],"2028-07-14")
        self.assertEqual(c["buildings"]["A"]["dates"][-1]["state"],"Disputed")
        self.answer()
        with self.assertRaisesRegex(store.Problem,"disputed"):self.decide()
    def test_stale_and_concurrent_signatures(self):
        self.answer()
        r=self.view()["buildings"]["A"]["rev"]
        def attempt(_):
            try:self.decide(r);return 200
            except store.Problem as e:return e.status
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt,range(2))),[200,409])
        self.assertEqual(len(self.view()["effects"]),1)
    def test_replay_queue_and_message(self):
        c=self.view()
        for _ in range(2):
            self.cmd("ingest",type="revision")
            process("harbour","NQ")
        after=self.view()
        self.assertEqual(len(c["messages"]),len(after["messages"]))
        self.assertEqual(len(after["runs"]),1)
        self.assertEqual(sum(t["owner"]=="Risk engineer" for t in after["buildings"]["A"]["tasks"].values()),1)
        self.assertEqual(after["buildings"]["B"]["rev"],1)
    def test_worker_replacement_resumes(self):
        self.answer()
        env={**os.environ,"QUAY_DATA":str(store.ROOT),"DATABASE_URL":store.DSN,"QUAY_MODE":"offline"}
        subprocess.run([sys.executable,"worker.py","--once"],check=True,env=env)
        self.assertEqual(list(self.view()["runs"].values())[0]["status"],"Waiting for reviewer")
        self.decide()
        subprocess.run([sys.executable,"worker.py","--once"],check=True,env=env)
        self.assertEqual(list(self.view()["runs"].values())[0]["status"],"Completed")
    def test_mail_crash_and_duplicate_delivery(self):
        self.cmd("draft","liaison",reason="Please supply the damage report.")
        for _ in range(2):self.cmd("send",reason="Please supply the damage report.")
        eid=self.view()["effects"][0]["id"]
        with self.assertRaises(SystemExit):deliver("harbour",eid,crash=True)
        self.assertEqual(self.view()["effects"][0]["status"],"Might have been sent")
        for _ in range(2):deliver("harbour",eid)
        self.assertEqual(self.view()["effects"][0]["status"],"Sent")
        with store.tx() as db:self.assertEqual(store.sql(db,"SELECT count(*) FROM mailbox").fetchone()[0],1)
    def test_case_write_replay(self):
        self.answer();self.decide()
        eid=self.view()["effects"][0]["id"]
        for _ in range(2):deliver("harbour",eid)
        with store.tx() as db:
            rows=list(store.sql(db,"SELECT payload FROM mailbox WHERE id=?",(eid,)))
            self.assertEqual(len(rows),1)
            self.assertEqual(json.loads(rows[0][0])["id"],eid)
    def test_negative_reconciliation_no_resend(self):
        class Lost:
            calls=0
            def exists(self,*a):return False
            def send(self,*a):
                self.calls+=1
                raise TimeoutError()
        self.cmd("draft","liaison",reason="Clarify cause");self.cmd("send",reason="Clarify cause")
        eid=self.view()["effects"][0]["id"]
        provider=Lost()
        for _ in range(3):deliver("harbour",eid,provider)
        self.assertEqual(provider.calls,1)
        self.assertEqual(self.view()["effects"][0]["status"],"Might have been sent")
    def test_cross_tenant_links_queries_and_writes(self):
        c=self.view()
        for suffix in ("","/search?q=Hall","/export","/source/"+next(iter(c["docs"])),"/trace"):
            status,_,body=self.http("/api/case/NQ"+suffix,"senior.estuary")
            self.assertEqual(status,404,suffix)
            self.assertNotIn(b"NQ-01",body)
        self.assertEqual(self.http("/api/case/NQ/decide","senior.estuary",{"revision":0})[0],404)
        self.assertNotIn(b"North Quay",self.http("/api/desk","senior.estuary")[2])
    def test_authority_and_unauthenticated_access(self):
        self.assertEqual(handle("GET","/api/case/NQ",{},b"")[0],401)
        self.assertEqual(self.http("/api/case/NQ/decide","engineer.demo",{"role":"senior","reason":"x"})[0],403)
        self.assertEqual(self.http("/api/case/NQ/export","engineer.demo")[0],403)
        self.assertNotIn("trace",json.loads(self.http("/api/case/NQ","engineer.demo")[2]))
        self.assertEqual(self.http("/api/case/NQ/send","liaison.demo",{"reason":"x"})[0],403)
    def test_historical_and_current_wording(self):
        c=self.view()
        old=c["buildings"]["A"]["decisions"][0]
        self.cmd("ingest",type="amend")
        d=next(d for d in self.view()["docs"].values() if d["name"]=="E02.pdf")
        self.cmd("index",doc=d["id"])
        c=self.view()
        self.assertEqual(domain.wording(c,"A","2028-06-01")["applicable_dsu"],domain.wording(c,"B","2028-07-13")["applicable_dsu"])
        self.assertEqual(domain.wording(c,"A","2028-07-13")["applicable_dsu"],d["evidence"])
        history=json.loads(self.http("/api/case/NQ/search?building=A&decision="+old["id"])[2])
        self.assertEqual({e["id"] for e in history},set(old["evidence"]))
        self.assertEqual(domain.wording(c,"A","2028-07-13")["inception"],domain.wording(c,"A","2028-06-01")["inception"])
    def test_wrong_version_wrong_building_and_unknown_citations(self):
        c=self.view();f=analyze(c,"A")["finding"]
        for wrong in ("unavailable",c["buildings"]["B"]["dates"][-1]["ref"]):
            with self.assertRaises(store.Problem):validate(c,"A",{**f,"evidence_ids":f["evidence_ids"]+[wrong]})
        self.cmd("ingest",type="amend")
        d=next(d for d in self.view()["docs"].values() if d["name"]=="E02.pdf");self.cmd("index",doc=d["id"])
        with self.assertRaises(store.Problem):validate(self.view(),"A",f)
    def test_unreadable_scan_and_asset_aliases(self):
        self.cmd("ingest",type="scan")
        c=self.view()
        d=next(d for d in c["docs"].values() if d["name"]=="scan.pdf")
        self.assertEqual(d["status"],"Replacement required")
        self.assertEqual(c["evidence"][d["evidence"][0]]["location"],"Page 1")
        note=c["evidence"][domain.refs(c,"engineer","A")[0]]["text"]
        for s in ("Phase 1","NQ-01","Hall A","Mechanical completion"):self.assertIn(s,note)
    def test_original_bytes_immutable(self):
        c=self.view();d=next(d for d in c["docs"].values() if d["name"]=="schedule-v3.xlsx")
        self.cmd("ingest",type="format")
        raw=self.http("/api/case/NQ/source/"+d["id"])[2]
        self.assertEqual(store.digest(raw),d["sha"]);self.assertEqual(docs.parse(d["name"],raw)[0][1],"2028-06-01")
    def test_uploaded_amendment_and_unordered_schedule(self):
        c=self.view();rev=c["buildings"]["A"]["rev"]
        self.cmd("upload","intake",filename="late.xlsx",raw=base64.b64encode(docs.schedule(docs.ROWS)).decode(),scope="campus",version=2,effective="2028-01-01",kind="schedule")
        self.assertEqual(self.view()["buildings"]["A"]["rev"],rev)
        self.cmd("upload","intake",filename="endorsed.pdf",raw=base64.b64encode(docs.amendment()).decode(),scope="A",version=2,effective="2028-06-15",kind="rider")
        self.assertEqual(self.view()["buildings"]["A"]["rev"],rev+1)
    def test_match_reason_and_broker_reply(self):
        self.cmd("match","intake",target="NQE",reason="Sender confirmed East expansion, NQE-1.")
        east=domain.view("harbour","NQE")
        self.assertIn("NQE-1",east["history"][-1]["detail"])
        self.cmd("reply","liaison",reason="Broker will send signed damage chronology.")
        self.assertEqual(self.view()["messages"][-1]["subject"],"Broker reply")
    def test_converse_contract_and_limits(self):
        c=self.view();good=analyze(c,"A")["finding"]
        class Fake:
            def __init__(self):self.n=0
            def converse(self,**params):
                self.n+=1
                if self.n==1:
                    blocks=[{"toolUse":{"toolUseId":str(i),"name":n,"input":{"building":"A"}}} for i,n in enumerate(("compare_schedule","find_wording","approval_dependencies"))]
                else:
                    assert len(params["messages"][-1]["content"])==3
                    blocks=[{"text":json.dumps(good)}]
                return {"stopReason":"tool_use" if self.n==1 else "end_turn","output":{"message":{"role":"assistant","content":blocks}},"usage":{"totalTokens":100}}
        self.assertEqual(analyze(c,"A",Fake())["finding"],good)
        class Overspend:
            def converse(self,**kwargs):return {"stopReason":"end_turn","usage":{"totalTokens":20000}}
        self.assertEqual(analyze(c,"A",Overspend())["status"],"Needs attention")
        with self.assertRaises(store.Problem):authorized_tools(c,"A")("find_wording",{"building":"B"})

if __name__=="__main__":unittest.main(verbosity=2)

